#!/usr/bin/env python3
"""
detect_techniques.py — Nhận diện kỹ thuật CP trong code C++ (heuristic tĩnh).

    python3 detect_techniques.py solution.cpp            # in JSON
    python3 detect_techniques.py solution.cpp --pretty   # in bảng dễ đọc

Mỗi luật gồm nhiều "tín hiệu" (regex) có trọng số; kỹ thuật được báo khi tổng
điểm đạt ngưỡng. Kết quả kèm dòng bằng chứng, mức độ khó L1–L5 (xem
references/cp-knowledge-base.md) và ước lượng độ phức tạp thô.

Đây là tầng 1 (nhanh, không cần mạng). Ở app thật nên kết hợp thêm LLM để
xác nhận/giải thích — nghiên cứu cho thấy static analysis + LLM chính xác hơn
và rẻ hơn LLM đơn thuần (Neumüller et al., arXiv 2604.03048).
"""
import argparse
import bisect
import json
import re
import sys

# ---------------------------------------------------------------- tiền xử lý


def strip_comments(code):
    """Xoá comment nhưng giữ nguyên số dòng; giữ nguyên chuỗi và ký tự."""
    out = []
    i, n = 0, len(code)
    while i < n:
        c = code[i]
        if code.startswith("//", i):
            j = code.find("\n", i)
            j = n if j == -1 else j
            i = j
        elif code.startswith("/*", i):
            j = code.find("*/", i + 2)
            j = n if j == -1 else j + 2
            out.append("\n" * code.count("\n", i, j))
            i = j
        elif c in "\"'":
            j = i + 1
            while j < n and code[j] != c:
                j += 2 if code[j] == "\\" else 1
            out.append(code[i:j + 1])
            i = j + 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


DEFINE_RE = re.compile(r"^[ \t]*#[ \t]*define[ \t]+(\w+)(\(([^)\n]*)\))?[ \t]*(.*)$", re.M)

# Code người dùng là dữ liệu không tin cậy (tới 64 KiB) và detect() chạy trên máy API, nên
# mọi bước phải có chi phí gần tuyến tính. Các giới hạn dưới đây không chạm tới code CP bình
# thường (vài chục macro, định danh ngắn) nhưng chặn được macro tự nhân bản và ReDoS.
MAX_OBJ_MACROS = 100
MAX_FN_MACROS = 50
MAX_EXPANDED_FACTOR = 4          # code sau khi mở macro không dài quá 4 lần (tối thiểu 64 KiB)
MAX_WORD_RUN = 48                # định danh/số dài hơn bị cắt khi so khớp
MAX_BLANK_RUN = 16               # chuỗi dấu cách/tab dài hơn bị rút gọn (giữ nguyên xuống dòng)
MAX_SPAN = 400                   # [^;]* trong luật chỉ quét tối đa 400 ký tự


def expand_macros(code):
    """Mở rộng #define đơn giản (CP hay dùng: rep, pb, fi, se, ll...).
    Giữ số dòng: dòng #define được thay bằng dòng trống, và thân macro chứa ký tự xuống dòng
    (vd. `#define endl '\\n'`) được chèn nguyên văn chứ không bị hiểu thành xuống dòng thật."""
    obj, fn = {}, {}
    for m in DEFINE_RE.finditer(code):
        name, has_args, args, body = m.group(1), m.group(2), m.group(3), m.group(4).strip()
        if has_args is not None:
            if len(fn) < MAX_FN_MACROS:
                fn[name] = ([a.strip() for a in args.split(",") if a.strip()], body)
        elif len(obj) < MAX_OBJ_MACROS:
            obj[name] = body
    code = DEFINE_RE.sub("", code)
    limit = max(64 * 1024, MAX_EXPANDED_FACTOR * len(code))
    for _ in range(3):  # vài vòng cho macro lồng nhau
        for name, body in obj.items():
            if name in ("int",) and body in ("long long", "int64_t"):
                continue  # #define int long long: không đổi ngữ nghĩa nhận diện
            # thay bằng hàm: thân macro là chuỗi thường, không phải mẫu thay thế của re
            new = re.sub(rf"\b{re.escape(name)}\b", lambda _m, b=body: b, code)
            if len(new) > limit:
                return code  # macro tự nhân bản: dừng mở rộng, giữ bản hiện có
            code = new
        for name, (params, body) in fn.items():
            new = _expand_fn_macro(code, name, params, body, limit)
            if new is None:
                return code
            code = new
    return code


def _expand_fn_macro(code, name, params, body, limit=None):
    """Mở rộng một macro có tham số; trả None nếu kết quả vượt `limit` ký tự."""
    out, i, size = [], 0, 0
    pat = re.compile(rf"\b{re.escape(name)}\s*\(")
    param_res = [(re.compile(rf"(?<!#)\b{re.escape(p)}\b"), k) for k, p in enumerate(params)]
    while True:
        m = pat.search(code, i)
        if not m:
            out.append(code[i:])
            return "".join(out)
        out.append(code[i:m.start()])
        size += m.start() - i
        j, depth, args, cur = m.end(), 1, [], []
        while j < len(code) and depth:
            ch = code[j]
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    break
            if ch == "," and depth == 1:
                args.append("".join(cur)); cur = []
            else:
                cur.append(ch)
            j += 1
        args.append("".join(cur))
        rep = body
        for rx, k in param_res:
            if k < len(args):
                rep = rx.sub(lambda _m, a=args[k].strip().replace("\n", " "): a, rep)
        # giữ số dòng: lời gọi macro trải nhiều dòng vẫn chiếm đúng ngần ấy dòng
        rep += "\n" * code.count("\n", m.start(), min(j + 1, len(code)))
        out.append(rep)
        size += len(rep)
        if limit is not None and size > limit:
            return None
        i = j + 1


_WORD_RUN = re.compile(r"\w{%d,}" % (MAX_WORD_RUN + 1))
_BLANK_RUN = re.compile(r"[ \t\f\v]{%d,}" % (MAX_BLANK_RUN + 1))


def clamp_runs(code):
    """Cắt định danh/số quá dài và rút gọn chuỗi khoảng trắng dài (không đụng xuống dòng).

    Nhiều luật bắt đầu bằng `(\\w+)\\s*...`: trên một định danh dài n ký tự, regex thử mọi điểm
    bắt đầu và mọi độ dài nên tốn O(n²). Code CP thật không có định danh 48+ ký tự."""
    code = _WORD_RUN.sub(lambda m: m.group()[:MAX_WORD_RUN], code)
    return _BLANK_RUN.sub(lambda m: m.group()[:MAX_BLANK_RUN], code)


_NEG_CLASS_REPEAT = re.compile(r"(\[\^(?:\\.|[^\]\\])*\])([*+])(\??)")
_WORDY_START = re.compile(r"^\(*(?:\?:)?(?:\\w|[A-Za-z0-9_])")


def harden_pattern(p):
    """Biến một luật thành dạng có chi phí gần tuyến tính, không đổi ý nghĩa với code thật.

    - `[^;]*` → `[^;]{0,400}`: một câu lệnh dài hơn 400 ký tự giữa hai mốc là không thực tế,
      còn bản không giới hạn quét tới cuối code ở mỗi điểm bắt đầu (O(n²)).
    - Luật bắt đầu bằng ký tự chữ/số (`(\\w+)`, `for\\s*`, `dp`...) chỉ được khớp ở đầu một từ
      (`(?<!\\w)`): khớp từ giữa định danh vừa tốn O(n²) vừa là khớp sai (`xa = a * a`).
    """
    p = _NEG_CLASS_REPEAT.sub(
        lambda m: m.group(1) + ("{0,%d}" if m.group(2) == "*" else "{1,%d}") % MAX_SPAN + m.group(3), p)
    if _WORDY_START.match(p):
        p = r"(?<!\w)(?:" + p + ")"
    return p


# ------------------------------------------------------------------- luật

# (id, tên tiếng Việt, nhóm, mức, ngưỡng, [(regex, điểm)], tài liệu, yêu cầu-kỹ-thuật-khác)
RULES = [
    # --- Nền tảng
    ("prefix_sum", "Prefix sum (mảng cộng dồn)", "A. Nền tảng", "L2", 2, [
        (r"\b(\w+)\s*\[\s*(\w+)\s*\]\s*=\s*\1\s*\[\s*\2\s*-\s*1\s*\]\s*\+", 2),
        (r"\b(\w+)\s*\[\s*(\w+)\s*\+\s*1\s*\]\s*=\s*\1\s*\[\s*\2\s*\]\s*\+", 2),
        (r"\b(\w+)\s*\[\s*\w+\s*\]\s*-\s*\1\s*\[\s*\w+\s*-\s*1\s*\]", 1),
        (r"\bpartial_sum\s*\(", 2),
    ], "USACO Silver: Introduction to Prefix Sums", None),
    ("prefix_sum_2d", "Prefix sum 2D", "A. Nền tảng", "L2", 4, [
        (r"(\w+)\s*\[\s*i\s*\]\s*\[\s*j\s*\]\s*=[^;]*\1\s*\[\s*i\s*-\s*1\s*\]\s*\[\s*j\s*\][^;]*\1\s*\[\s*i\s*\]\s*\[\s*j\s*-\s*1\s*\][^;]*-\s*\1\s*\[\s*i\s*-\s*1\s*\]\s*\[\s*j\s*-\s*1\s*\]", 4),
    ], "USACO Silver: More on Prefix Sums", None),
    ("difference_array", "Mảng hiệu (difference array)", "A. Nền tảng", "L2", 4, [
        (r"(\w+)\s*\[\s*\w+\s*\]\s*(\+\+|\+=)[^;]*;\s*\1\s*\[\s*\w+\s*\+\s*1\s*\]\s*(--|-=)", 4),
    ], "USACO Silver: More on Prefix Sums", None),
    ("binary_search", "Chặt nhị phân (tự cài)", "A. Nền tảng", "L2", 4, [
        (r"\bmid\w*\s*=\s*\(?\s*\w+\s*\+\s*\w+\s*\)?\s*(/\s*2|>>\s*1)", 2),
        (r"\bmid\w*\s*=\s*\w+\s*\+\s*\(\s*\w+\s*-\s*\w+\s*\)\s*(/\s*2|>>\s*1)", 2),
        (r"\b(lo|l|low|left|L|lb)\s*=\s*mid\w*\s*(\+\s*1)?\s*;", 2),
        (r"\b(hi|r|high|right|R|rb|ub)\s*=\s*mid\w*\s*(-\s*1)?\s*;", 2),
    ], "cp-algorithms: Binary Search", None),
    ("binary_search_answer", "Chặt nhị phân kết quả (check(mid))", "A. Nền tảng", "L2", 3, [
        (r"\bbool\s+(check|ok|can|good|feasible|valid|possible|f)\s*\(", 2),
        (r"\bif\s*\(\s*!?\s*(check|ok|can|good|feasible|valid|possible|f)\s*\(\s*mid\w*\s*\)", 3),
    ], "USACO Silver: Binary Search", "binary_search"),
    ("stl_binary_search", "Tìm kiếm nhị phân bằng STL", "A. Nền tảng", "L2", 3, [
        (r"\b(lower_bound|upper_bound|binary_search|equal_range)\s*\(", 3),
    ], "USACO Silver: Binary Search on a Sorted Array", None),
    ("two_pointers", "Hai con trỏ", "A. Nền tảng", "L2", 4, [
        (r"while\s*\(\s*(\w+)\s*<\s*(\w+)\s*\)[\s\S]{0,300}?\b\1\s*\+\+[\s\S]{0,200}?\b\2\s*--", 4),
        (r"while\s*\(\s*(\w+)\s*<\s*(\w+)\s*\)[\s\S]{0,300}?\b\2\s*--[\s\S]{0,200}?\b\1\s*\+\+", 4),
        (r"for\s*\([^)]*\)\s*\{?[^{}]{0,120}?while\s*\(\s*(\w+)\s*<[^)]*\)\s*\{?\s*[^{};]*;?\s*\1\s*\+\+", 4),
        (r"while\s*\(\s*(\w+)\s*<\s*\w+\s*&&[^)]*\)\s*\1\s*\+\+", 4),
        (r"for\s*\([^)]*\)\s*\{[^{}]{0,200}?while\s*\([^)]*\)\s*\{?[^{}]{0,120}?\w+\s*\[\s*(\w+)\s*\][^{};]{0,40};\s*\1\s*\+\+", 4),
        (r"for\s*\([^)]*\)\s*\{[^{}]{0,200}?while\s*\([^)]*\)\s*\{?[^{}]{0,80}?-=\s*\w+\s*\[\s*\w+\s*\+\+\s*\]", 4),
    ], "USACO Silver: Two Pointers", None),
    ("coord_compress", "Nén toạ độ", "A. Nền tảng", "L2", 3, [
        (r"\bunique\s*\(", 2),
        (r"\.erase\s*\(\s*unique", 1),
        (r"\blower_bound\s*\(", 1),
    ], "USACO Silver: Custom Comparators and Coordinate Compression", None),
    ("custom_sort", "Sắp xếp với comparator tuỳ biến", "A. Nền tảng", "L1", 2, [
        (r"\bsort\s*\([^;]*,\s*\[\s*[&=]?\s*\]\s*\(", 2),
        (r"\bbool\s+(cmp|comp|compare|cmpr)\s*\(", 2),
        (r"\bbool\s+operator\s*<\s*\(", 2),
    ], "USACO Silver: Custom Comparators", None),
    ("monotonic_stack", "Stack đơn điệu", "A. Nền tảng", "L3", 3, [
        (r"while\s*\(\s*!\s*(\w+)\.empty\(\)\s*&&[^)]*\1\.(top|back)\(\)", 3),
        (r"while\s*\(\s*(\w+)\.size\(\)\s*&&[^)]*\1\.(top|back)\(\)", 3),
    ], "USACO Gold: Stacks", None),
    ("sliding_window_deque", "Sliding window với deque đơn điệu", "A. Nền tảng", "L3", 4, [
        (r"\bdeque\s*<", 1),
        (r"\.pop_back\s*\(\)", 1),
        (r"\.pop_front\s*\(\)", 1),
        (r"while\s*\(\s*!\s*(\w+)\.empty\(\)\s*&&[^)]*\1\.back\(\)", 2),
    ], "USACO Gold: Sliding Window", None),
    ("bitmask_enum", "Duyệt tập con bằng bitmask", "A. Nền tảng", "L2", 3, [
        (r"for\s*\([^;]*;\s*\w+\s*<\s*\(?\s*1\s*<<\s*\w+", 2),
        (r"\b(mask|msk|sub|S)\s*&\s*\(\s*1\s*<<", 1),
        (r">>\s*\w+\s*\)?\s*&\s*1", 1),
        (r"__builtin_popcount", 1),
    ], "cp-algorithms: Bit manipulation", None),
    ("ternary_search", "Tìm kiếm tam phân", "A. Nền tảng", "L3", 3, [
        (r"\b(m1|mid1|ml|lm)\s*=\s*\w+\s*\+\s*\(\s*\w+\s*-\s*\w+\s*\)\s*/\s*3", 3),
        (r"\b(m2|mid2|mr|rm)\s*=\s*\w+\s*-\s*\(\s*\w+\s*-\s*\w+\s*\)\s*/\s*3", 2),
    ], "cp-algorithms: Ternary Search", None),
    ("meet_in_middle", "Meet in the middle", "A. Nền tảng", "L3", 3, [
        (r"1\s*<<\s*\(?\s*\w+\s*/\s*2", 2),
        (r"\b(half|mid)\b[^;]*=\s*\w+\s*/\s*2", 1),
        (r"\b(left|right|L|R|A|B)\w*\.push_back", 1),
    ], "USACO Gold: Meet In The Middle", "bitmask_enum"),
    ("backtracking", "Quay lui (backtracking)", "A. Nền tảng", "L1", 3, [
        (r"(\w+)\.push_back\([^;]*\)\s*;\s*\w+\s*\([^;]*\)\s*;\s*\1\.pop_back\(\)", 3),
        (r"(\w+)\s*\[\s*(\w+)\s*\]\s*=\s*(true|1)\s*;[^;]*\w+\s*\([^;]*\)\s*;\s*\1\s*\[\s*\2\s*\]\s*=\s*(false|0)", 3),
        (r"\bnext_permutation\s*\(", 3),
    ], "USACO Bronze: Complete Search with Recursion", None),
    ("interactive", "Bài tương tác", "A. Nền tảng", "L3", 4, [
        (r"<<\s*\"[?!]\s", 3),
        (r"printf\s*\(\s*\"[?!]\s", 3),
        (r"fflush\s*\(\s*stdout\s*\)|cout\.flush\s*\(\)|<<\s*endl", 1),
    ], "CSES: Interactive Problems", None),
    ("randomized", "Ngẫu nhiên hoá", "A. Nền tảng", "L4", 2, [
        (r"\bmt19937(_64)?\b", 2),
        (r"\bshuffle\s*\(", 1),
        (r"chrono::(steady|high_resolution)_clock", 1),
    ], "Codeforces blog: random", None),
    ("kadane", "Kadane — đoạn con tổng lớn nhất", "I. Khác", "L2", 3, [
        (r"(\w+)\s*=\s*max\s*\(\s*\w+(\s*\[\s*\w+\s*\])?\s*,\s*\1\s*\+\s*\w+", 3),
        (r"(\w+)\s*=\s*max\s*\(\s*\1\s*\+\s*\w+(\s*\[\s*\w+\s*\])?\s*,\s*\w+(\s*\[\s*\w+\s*\])?\s*\)", 3),
    ], "cp-algorithms: Search the subsegment with the maximum/minimum sum", None),
    ("cycle_tortoise_hare", "Floyd thỏ–rùa (tìm chu trình)", "D. Đồ thị", "L3", 4, [
        (r"\b(slow|tortoise)\b", 2), (r"\b(fast|hare)\b", 2),
    ], "cp-algorithms: Tortoise and Hare Algorithm", None),

    # --- Cấu trúc dữ liệu
    ("stl_set_map", "set / map (cây cân bằng STL)", "B. Cấu trúc dữ liệu", "L1", 2, [
        (r"\b(set|multiset|map|multimap)\s*<", 2),
    ], "USACO Bronze: Introduction to Sets & Maps", None),
    ("hash_map", "Bảng băm (unordered_map/set)", "B. Cấu trúc dữ liệu", "L1", 2, [
        (r"\bunordered_(map|set|multiset|multimap)\s*<", 2),
        (r"\bgp_hash_table\s*<", 2),
    ], "USACO Gold: Hashmaps", None),
    ("priority_queue", "Hàng đợi ưu tiên (heap)", "B. Cấu trúc dữ liệu", "L2", 2, [
        (r"\bpriority_queue\s*<", 2),
        (r"\b(push_heap|pop_heap|make_heap)\s*\(", 2),
    ], "USACO Silver: Priority Queues", None),
    ("dsu", "DSU (Disjoint Set Union)", "B. Cấu trúc dữ liệu", "L3", 3, [
        (r"return\s+(\w+)\s*\[\s*(\w+)\s*\]\s*==\s*\2\s*\?\s*\2\s*:\s*\1\s*\[\s*\2\s*\]\s*=\s*\w+\s*\(", 4),
        (r"(\w+)\s*\[\s*(\w+)\s*\]\s*=\s*\w+\s*\(\s*\1\s*\[\s*\2\s*\]\s*\)", 3),
        (r"return\s+(\w+)\s*\[\s*(\w+)\s*\]\s*(<\s*0|==\s*\2)\s*\?", 2),
        (r"\b(unite|union_sets|unionSet|Union|join|merge|uni|link)\s*\(", 1),
        (r"\b(find|find_set|findp|get|root|leader|getp|par_of)\s*\(\s*\w+\s*\)", 1),
    ], "cp-algorithms: Disjoint Set Union", None),
    ("fenwick", "Fenwick tree (BIT)", "B. Cấu trúc dữ liệu", "L3", 3, [
        (r"\+=\s*\(?\s*(\w+)\s*&\s*\(?\s*-\s*\1\b", 3),
        (r"-=\s*\(?\s*(\w+)\s*&\s*\(?\s*-\s*\1\b", 3),
        (r"\b(lowbit|lsb|LSOne)\s*\(", 2),
        (r"\b(\w+)\s*&\s*\(?\s*-\s*\1\b", 1),
    ], "cp-algorithms: Fenwick Tree", None),
    ("segment_tree", "Segment tree", "B. Cấu trúc dữ liệu", "L3", 4, [
        (r"\[\s*4\s*\*\s*\w+\s*(\+\s*\d+\s*)?\]", 2),
        (r"\[\s*\w+\s*\*\s*4\s*(\+\s*\d+\s*)?\]", 2),
        (r"\b\w+\s*\(\s*2\s*\*\s*\w+\s*,\s*\w+\s*,\s*\w+", 2),
        (r"\b\w+\s*\(\s*\w+\s*<<\s*1\s*,\s*\w+\s*,\s*\w+", 2),
        (r"(\w+)\s*\[\s*(\w+)\s*\]\s*=\s*\w*\s*\(?\s*\1\s*\[\s*(2\s*\*\s*\2|\2\s*\*\s*2|\2\s*<<\s*1)\s*\]", 3),
        (r"2\s*\*\s*\w+\s*\+\s*1|\w+\s*<<\s*1\s*\|\s*1", 1),
    ], "cp-algorithms: Segment Tree", None),
    ("lazy_propagation", "Segment tree lazy propagation", "B. Cấu trúc dữ liệu", "L4", 3, [
        (r"\b(lazy|lz|tag|upd|add|setv)\s*\[\s*\w+\s*\]", 2),
        (r"\b(push|push_?down|pushdown|down|propagate|apply|spread)\s*\(", 1),
    ], "USACO Platinum: Range Update Range Query", "segment_tree"),
    ("sparse_table", "Sparse table", "B. Cấu trúc dữ liệu", "L3", 3, [
        # Đối số thứ hai phải nhảy 2^(k-1) ô: không có thì là DP lưới/LCS (dp[i][j] = max(dp[i-1][j], …)).
        (r"(\w+)\s*\[\s*(\w+)\s*\]\s*\[\s*(\w+)\s*\]\s*=\s*(min|max|__gcd|gcd)\s*\(\s*\1\s*\[\s*\2\s*-\s*1\s*\]\s*\[\s*\3\s*\]\s*,\s*\1\s*\[\s*\2\s*-\s*1\s*\]\s*\[[^\]\n]*<<", 3),
        (r"(\w+)\s*\[\s*(\w+)\s*\]\s*\[\s*(\w+)\s*\]\s*=\s*(min|max|__gcd|gcd)\s*\(\s*\1\s*\[\s*\2\s*\]\s*\[\s*\3\s*-\s*1\s*\]\s*,\s*\1\s*\[[^\]\n]*<<[^\]\n]*\]\s*\[\s*\3\s*-\s*1\s*\]", 3),
        (r"\b__lg\s*\(|\blog2\s*\(|\blg\s*\[", 1),
        (r"1\s*<<\s*\(\s*\w+\s*-\s*1\s*\)", 1),
    ], "cp-algorithms: Sparse Table", None),
    ("sqrt_decomp", "Chia căn (sqrt decomposition)", "B. Cấu trúc dữ liệu", "L4", 3, [
        (r"\b(block|BLOCK|blk|SQ|bsz|B|S)\w*\s*=\s*\(?\s*int\s*\)?\s*sqrt\s*\(", 2),
        (r"/\s*(block|BLOCK|blk|SQ|bsz)\b", 2),
        (r"\bsqrt\s*\(", 1),
    ], "cp-algorithms: Sqrt Decomposition", None),
    ("mo_algorithm", "Thuật toán Mo", "B. Cấu trúc dữ liệu", "L4", 4, [
        (r"\.\s*l\s*/\s*(block|BLOCK|blk|S|B|SQ|bsz)", 3),
        (r"\b(add|remove|del|ins|erase_?)\s*\(\s*\w+\s*\)", 1),
        (r"\bcur_?[lL]\b|\bcur_?[rR]\b", 1),
    ], "cp-algorithms: Sqrt Decomposition (Mo's algorithm)", None),
    ("treap", "Treap", "B. Cấu trúc dữ liệu", "L5", 4, [
        (r"\b(prior|priority|pri|prio|rnd|heap_key)\b", 1),
        (r"\bsplit\s*\(", 2),
        (r"\bmerge\s*\(\s*\w+\s*,\s*\w+\s*\)", 1),
    ], "cp-algorithms: Treap", None),
    ("pbds", "Ordered set (PBDS)", "B. Cấu trúc dữ liệu", "L4", 4, [
        (r"tree_order_statistics_node_update", 4),
        (r"\b(find_by_order|order_of_key)\s*\(", 2),
    ], "USACO Gold: More Operations on Sorted Sets", None),
    ("trie", "Trie", "G. Chuỗi", "L3", 3, [
        (r"\b\w+\s*\[\s*\w+\s*\]\s*\[\s*\w+(\s*\[\s*\w+\s*\])?\s*-\s*'a'\s*\]", 3),
        (r"\b(int|long long)\s+\w+\s*\[\s*\w+\s*\]\s*\[\s*26\s*\]", 2),
        (r"\bstruct\s+(Trie|TrieNode|Node)\b[^{]*\{[^}]*\[\s*26\s*\]", 3),
        (r"\b(\w+)\s*\[\s*\w+\s*\]\s*\[\s*(c|ch|x|b|bit|d)\s*\]\s*=\s*(\+\+\s*\w+|\w+\s*\+\+)", 2),
    ], "USACO Gold: Tries", None),

    # --- DP
    ("dp", "Quy hoạch động", "C. Quy hoạch động", "L3", 2, [
        (r"\b(dp|f|memo|F|DP)\s*\[[^\]]*\]\s*(\[[^\]]*\]\s*)*=\s*[^=]", 1),
        (r"\b(dp|memo|DP)\s*\[", 2),
        (r"memset\s*\(\s*(dp|memo|f)\s*,\s*-1", 2),
        (r"\b(max|min)\s*\(\s*(dp|f)\s*\[", 1),
    ], "cp-algorithms: Introduction to Dynamic Programming", None),
    ("memoization", "Đệ quy có nhớ (memoization)", "C. Quy hoạch động", "L3", 3, [
        (r"if\s*\(\s*(\w+)\s*(\[[^\]]*\]\s*)+(!=\s*-1|>=\s*0|!=\s*INF)\s*\)\s*return\b", 3),
        (r"if\s*\(\s*(\w+)\s*(\[[^\]]*\]\s*)+(!=\s*0\s*)?\)\s*return\s+\1\s*\[", 3),
        (r"if\s*\(\s*(vis|done|calc|seen)\w*\s*(\[[^\]]*\]\s*)+\)\s*return\b", 3),
        (r"\b(auto|int|long\s+long|ll)\s*&\s*(res|ans|ret|r)\s*=\s*(dp|memo|f)\s*\[", 2),
        (r"memset\s*\(\s*\w+\s*,\s*-1", 1),
    ], "USACO Gold: Introduction to DP", None),
    ("knapsack", "Knapsack (cái túi)", "C. Quy hoạch động", "L3", 4, [
        (r"(\w+)\s*\[\s*(\w+)\s*\]\s*=\s*max\s*\(\s*\1\s*\[\s*\2\s*\]\s*,\s*\1\s*\[\s*\2\s*-\s*\w+(\s*\[\s*\w+\s*\])?\s*\]\s*\+", 4),
        (r"(\w+)\s*\[\s*(\w+)\s*\]\s*\[\s*(\w+)\s*\]\s*=\s*max\s*\(\s*\1\s*\[\s*\2\s*-\s*1\s*\]\s*\[\s*\3\s*\][^;]*\1\s*\[\s*\2\s*-\s*1\s*\]\s*\[\s*\3\s*-", 4),
        (r"(\w+)\s*\[\s*(\w+)\s*\]\s*(\|=|\+=)\s*\1\s*\[\s*\2\s*-\s*\w+(\s*\[\s*\w+\s*\])?\s*\]", 3),
        (r"for\s*\(\s*int\s+(\w+)\s*=\s*\w+\s*;\s*\1\s*>=\s*\w+(\s*\[\s*\w+\s*\])?\s*;\s*\1\s*--", 1),
    ], "cp-algorithms: Knapsack Problem", None),
    ("lis", "Dãy con tăng dài nhất (LIS)", "C. Quy hoạch động", "L3", 3, [
        (r"(lower_bound|upper_bound)\s*\(\s*(\w+)\.begin\(\)\s*,\s*\2\.end\(\)", 1),
        (r"\*\s*\w+\s*=\s*\w+\s*;|\[\s*\w+\s*-\s*\w+\.begin\(\)\s*\]\s*=", 2),
        (r"\b(tails|lis|LIS|d)\.push_back", 1),
        (r"(dp|f)\s*\[\s*i\s*\]\s*=\s*max\s*\(\s*\1\s*\[\s*i\s*\]\s*,\s*\1\s*\[\s*j\s*\]\s*\+\s*1\s*\)", 3),
    ], "cp-algorithms: Longest increasing subsequence", None),
    ("grid_dp", "DP trên lưới", "C. Quy hoạch động", "L3", 4, [
        (r"(\w+)\s*\[\s*i\s*\]\s*\[\s*j\s*\]\s*(=|\+=)[^;]*\1\s*\[\s*i\s*-\s*1\s*\]\s*\[\s*j\s*\][^;]*\1\s*\[\s*i\s*\]\s*\[\s*j\s*-\s*1\s*\]", 4),
        (r"(\w+)\s*\[\s*i\s*\]\s*\[\s*j\s*\]\s*(=|\+=)[^;]*\1\s*\[\s*i\s*\]\s*\[\s*j\s*-\s*1\s*\][^;]*\1\s*\[\s*i\s*-\s*1\s*\]\s*\[\s*j\s*\]", 4),
    ], "USACO Gold: Paths on Grids", None),
    ("lcs_edit", "DP hai chuỗi (LCS / edit distance)", "C. Quy hoạch động", "L3", 4, [
        (r"if\s*\(\s*(\w+)\s*\[\s*i\s*(-\s*1)?\s*\]\s*==\s*(\w+)\s*\[\s*j\s*(-\s*1)?\s*\]\s*\)[^;]*(\w+)\s*\[\s*i\s*\]\s*\[\s*j\s*\]\s*=\s*\5\s*\[\s*i\s*-\s*1\s*\]\s*\[\s*j\s*-\s*1\s*\]", 4),
    ], "CSES: Edit Distance", None),
    ("range_dp", "DP đoạn (interval DP)", "C. Quy hoạch động", "L3", 4, [
        (r"for\s*\(\s*int\s+(len|length|L|d|sz|k)\s*=\s*\d", 1),
        (r"(\w+)\s*\[\s*\w+\s*\]\s*\[\s*k\s*\]\s*\+\s*\1\s*\[\s*k\s*\+\s*1\s*\]\s*\[\s*\w+\s*\]", 3),
        (r"(\w+)\s*\[\s*(l|i)\s*\]\s*\[\s*(r|j)\s*\]\s*=\s*(min|max)\s*\(\s*\1\s*\[\s*\2\s*\]\s*\[\s*\3\s*\]", 1),
        (r"\b(r|j)\s*=\s*(l|i)\s*\+\s*(len|length|L|d|sz)\s*-\s*1", 2),
    ], "USACO Gold: Range DP", "dp"),
    ("digit_dp", "Digit DP", "C. Quy hoạch động", "L3", 4, [
        (r"\b(tight|limit|lim|smaller|isLess|is_tight|bound)\b", 2),
        (r"\b(dp|memo)\s*\[\s*(pos|idx|i|p)\s*\]", 1),
        (r"\bto_string\s*\(|\bdigits?\s*\[|\bnum\s*\[\s*pos|\b\w+\s*\[\s*(pos|idx)\s*\]\s*-\s*'0'", 1),
    ], "USACO Gold: Digit DP", "dp"),
    ("bitmask_dp", "DP bitmask", "C. Quy hoạch động", "L3", 3, [
        (r"\b\w+\s*\[\s*(1\s*<<\s*\w+|\(\s*1\s*<<\s*\w+\s*\))\s*\]", 3),
        (r"\b(dp|f|memo)\s*\[\s*(mask|msk|S|s|m)\s*(\||\^)", 2),
        (r"\b(dp|f|memo)\s*\[\s*(mask|msk)\s*\]", 2),
    ], "USACO Gold: Bitmask DP", "bitmask_enum"),
    ("sos_dp", "SOS DP (sum over subsets)", "C. Quy hoạch động", "L4", 4, [
        (r"if\s*\(\s*\w+\s*&\s*\(\s*1\s*<<\s*\w+\s*\)\s*\)\s*(\w+)\s*\[\s*\w+\s*\]\s*\+=\s*\1\s*\[\s*\w+\s*\^\s*\(\s*1\s*<<", 4),
        (r"if\s*\(\s*\w+\s*>>\s*\w+\s*&\s*1\s*\)\s*(\w+)\s*\[\s*\w+\s*\]\s*\+=\s*\1\s*\[\s*\w+\s*\^\s*\(\s*1\s*<<", 4),
    ], "USACO Platinum: Sum over Subsets DP", None),
    ("tree_dp", "DP trên cây", "E. Cây", "L3", 4, [
        (r"\b(dp|f)\s*\[\s*(u|v|node|cur|x)\s*\]\s*\[\s*[01]\s*\]", 2),
        (r"\b(dp|f)\s*\[\s*(u|node|cur|x)\s*\]\s*(\+=|=)[^;]*\b(dp|f)\s*\[\s*(v|to|child|c|y)\s*\]", 3),
    ], "USACO Gold: DP on Trees", "dfs"),
    ("cht", "Convex Hull Trick / Li Chao", "C. Quy hoạch động", "L4", 4, [
        (r"\b(lichao|LiChao|li_chao|LineContainer)\b", 4),
        (r"\bstruct\s+(Line|line)\b", 2),
        (r"\b(bad|is_bad|useless|irrelevant)\s*\(", 2),
        (r"\b(intersect|inter|isect)\s*\(", 1),
    ], "cp-algorithms: Convex hull trick and Li Chao tree", None),
    ("matrix_expo", "Luỹ thừa ma trận", "F. Toán", "L4", 3, [
        (r"\bstruct\s+(Matrix|Mat|matrix|mat|Mtx)\b", 2),
        (r"\b(Matrix|Mat|matrix|mat|Mtx)\s+operator\s*\*", 2),
        (r"\b(typedef\s+vector\s*<\s*vector\s*<[^;]*>\s*>\s*(Matrix|Mat|matrix|mat|Mtx)\b|using\s+(Matrix|Mat|matrix|mat|Mtx)\s*=\s*vector\s*<\s*vector)", 2),
        (r"\w+\s*\[\s*i\s*\]\s*\[\s*k\s*\]\s*\*\s*\w+\s*\[\s*k\s*\]\s*\[\s*j\s*\]", 1),
        (r"\b(mat_?mul|matmul|multiply|mul)\s*\(", 1),
        (r"\b(mat_?pow|matpow|mpow|power)\s*\(", 1),
    ], "USACO Platinum: Matrix Exponentiation", None),

    # --- Đồ thị
    ("adjacency_list", "Biểu diễn đồ thị (danh sách kề)", "D. Đồ thị", "L1", 3, [
        (r"\bvector\s*<\s*(int|pair\s*<[^>]*>|ll|long long|array\s*<[^>]*>|Edge|edge)\s*>\s*(adj|g|G|graph|e|E|edges|nei|tree|ch|children|con)\s*\[", 3),
        (r"\b(adj|g|G|graph|nei|tree|ch|children|con)\s*\[\s*\w+\s*\]\.(push_back|emplace_back)", 3),
    ], "USACO Bronze: Introduction to Graphs", None),
    ("bfs", "BFS", "D. Đồ thị", "L2", 3, [
        (r"\bqueue\s*<", 2),
        (r"\.front\s*\(\)\s*;", 1),
        (r"\b(dist|d|lvl|level|dis|step|steps)\s*\[\s*\w+\s*\](\s*\[\s*\w+\s*\])?\s*=\s*\1\s*\[\s*\w+\s*\](\s*\[\s*\w+\s*\])?\s*\+\s*1", 2),
        (r"\b(vis|visited|used|seen|was)\s*\[", 1),
    ], "cp-algorithms: Breadth First Search", None),
    ("zero_one_bfs", "0-1 BFS", "D. Đồ thị", "L4", 3, [
        # push_front một mình chưa đủ (deque làm stack/hàng đợi hai đầu): cần đẩy theo trọng
        # số 0/1 hoặc kèm phép nới khoảng cách.
        (r"\bdeque\s*<", 1),
        (r"\.push_front\s*\(", 1),
        (r"\bif\s*\(\s*(\w+\s*==\s*0|!\s*\w+)\s*\)\s*\w+\.push_front", 2),
        (r"\?\s*\w+\.push_back\s*\([^)]*\)\s*:\s*\w+\.push_front|\?\s*\w+\.push_front\s*\([^)]*\)\s*:\s*\w+\.push_back", 2),
        (r"\b(d|dist|dis|D)\s*\[\s*\w+\s*\]\s*\+\s*\w+\s*<\s*(d|dist|dis|D)\s*\[", 1),
    ], "cp-algorithms: 0-1 BFS", None),
    ("dfs", "DFS", "D. Đồ thị", "L2", 3, [
        (r"\bvoid\s+dfs\w*\s*\(", 2),
        (r"\b(vis|visited|used|seen|was)\s*\[\s*\w+\s*\]\s*=\s*(true|1)", 1),
        (r"for\s*\(\s*(auto|int|const auto)\s*&?\s*(\[[^\]]*\]|\w+)\s*:\s*(adj|g|G|graph|e|E|edges|nei|tree|ch|children|con)\s*\[", 1),
        (r"\bdfs\w*\s*\(\s*(v|to|u|nxt|child|c|x|y)\b", 1),
    ], "cp-algorithms: Depth First Search", None),
    ("grid_traversal", "Duyệt lưới / flood fill", "D. Đồ thị", "L2", 3, [
        (r"\b(dx|dy|dr|dc|dirx|diry)\s*\[\s*\d*\s*\]\s*=\s*\{", 2),
        (r"\b(dx|dy|dr|dc|dir)\s*\[\s*\w+\s*\]", 1),
        (r"\b(nx|ny|nr|nc|xx|yy)\s*=\s*\w+\s*\+\s*(dx|dy|dr|dc|dir)", 1),
    ], "USACO Silver: Flood Fill", None),
    ("dijkstra", "Dijkstra", "D. Đồ thị", "L3", 4, [
        (r"priority_queue\s*<[^;]*greater", 2),
        (r"if\s*\(\s*\w+\s*(>|!=)\s*(dist|d|dis)\s*\[\s*\w+\s*\]\s*\)\s*continue", 2),
        (r"(dist|d|dis)\s*\[\s*\w+\s*\]\s*\+\s*\w+(\.\w+)?\s*<\s*(dist|d|dis)\s*\[", 2),
        (r"\bpriority_queue\s*<", 1),
        (r"\bpush\s*\(\s*\{?\s*-\s*(dist|d|dis)", 1),
    ], "cp-algorithms: Dijkstra on sparse graphs", None),
    ("bellman_ford", "Bellman-Ford", "D. Đồ thị", "L3", 4, [
        (r"for\s*\([^;]*;\s*\w+\s*<\s*(n|N|V)\s*-\s*1\s*;", 2),
        (r"for\s*\([^;]*;\s*\w+\s*<=?\s*(n|N|V)\s*;[^)]*\)\s*\{?\s*for\s*\(\s*(auto|int)[^)]*:\s*(edges|e|E|edge)", 2),
        (r"(dist|d|dis)\s*\[\s*\w+\s*\]\s*\+\s*\w+\s*<\s*(dist|d|dis)\s*\[", 2),
    ], "cp-algorithms: Bellman-Ford", None),
    ("floyd_warshall", "Floyd-Warshall", "D. Đồ thị", "L3", 3, [
        (r"(\w+)\s*\[\s*i\s*\]\s*\[\s*k\s*\]\s*\+\s*\1\s*\[\s*k\s*\]\s*\[\s*j\s*\]", 3),
        (r"for\s*\(\s*int\s+k\b", 1),
    ], "cp-algorithms: Floyd-Warshall", None),
    ("topo_sort", "Sắp xếp topo", "D. Đồ thị", "L3", 3, [
        (r"\b(indeg|in_deg|indegree|inDeg|deg|in|cnt_in)\s*\[\s*\w+(\.\w+)?\s*\]\s*(\+\+|--)", 2),
        (r"(--\s*)?\b(indeg|in_deg|indegree|inDeg|deg|in|cnt_in)\s*\[\s*\w+(\.\w+)?\s*\]\s*==\s*0", 2),
        (r"\b(topo|toposort|topo_order)\b", 2),
        (r"\breverse\s*\(\s*(order|topo|ord)\.begin", 2),
    ], "cp-algorithms: Topological Sorting", None),
    ("kruskal", "Cây khung nhỏ nhất — Kruskal", "D. Đồ thị", "L3", 2, [
        (r"\bsort\s*\(\s*(edges|e|E|edge|ed|eds)\w*\s*(\.begin|,|\+)", 2),
        (r"\b(mst|MST|total_?weight|cost)\s*\+=", 1),
    ], "cp-algorithms: Minimum Spanning Tree - Kruskal with DSU", "dsu"),
    ("prim", "Cây khung nhỏ nhất — Prim", "D. Đồ thị", "L3", 4, [
        (r"\b(in_mst|inMST|inTree|in_tree|inmst)\s*\[", 4),
        (r"\btaken\s*\[", 3),
        (r"\b(key|min_e|minw|mn)\s*\[", 1),
    ], "cp-algorithms: Minimum Spanning Tree - Prim's Algorithm", "priority_queue"),
    ("tarjan_lowlink", "Tarjan low-link (DFS tree)", "D. Đồ thị", "L4", 3, [
        (r"\b(low|lw|lo)\s*\[\s*\w+\s*\]\s*=\s*min\s*\(\s*(low|lw|lo)\s*\[", 3),
        (r"\b(tin|disc|num|dfn|tim|ord)\s*\[\s*\w+\s*\]\s*=\s*(\b(low|lw|lo)\s*\[\s*\w+\s*\]\s*=\s*)?(\+\+)?\s*\w*(timer|cnt|t|tme|tim|time|dfs_?time|stamp)\b", 2),
    ], "cp-algorithms: Finding Bridges / Articulation Points", None),
    ("bridges", "Tìm cầu", "D. Đồ thị", "L4", 2, [
        (r"(low|lw|lo)\s*\[\s*\w+\s*\]\s*>\s*(tin|disc|num|dfn|tim|ord)\s*\[", 2),
    ], "cp-algorithms: Finding Bridges in O(N+M)", "tarjan_lowlink"),
    ("articulation", "Tìm khớp", "D. Đồ thị", "L4", 2, [
        (r"(low|lw|lo)\s*\[\s*\w+\s*\]\s*>=\s*(tin|disc|num|dfn|tim|ord)\s*\[", 2),
    ], "cp-algorithms: Finding Articulation Points", "tarjan_lowlink"),
    ("scc", "Thành phần liên thông mạnh (SCC)", "D. Đồ thị", "L4", 2, [
        (r"(low|lw|lo)\s*\[\s*\w+\s*\]\s*==\s*(tin|disc|num|dfn|tim|ord)\s*\[", 2),
        (r"\b(scc|comp|SCC|component)\s*\[", 1),
        (r"\b(kosaraju|tarjan)\b", 2),
        (r"\b(radj|rg|gr|adj_rev|rev_adj|transpose)\s*\[", 2),
    ], "cp-algorithms: Strongly Connected Components", None),
    ("two_sat", "2-SAT", "D. Đồ thị", "L5", 4, [
        (r"(comp|scc|cmp|id|who)\s*\[\s*(\w+)\s*\]\s*==\s*\1\s*\[\s*\2\s*\^\s*1\s*\]", 4),
        (r"\b(two_sat|2sat|TwoSat|twosat)\b", 4),
    ], "cp-algorithms: 2-SAT", None),
    ("bipartite_check", "Kiểm tra đồ thị hai phía", "D. Đồ thị", "L3", 4, [
        (r"(color|col|side|c|clr)\s*\[\s*\w+\s*\]\s*==\s*(color|col|side|c|clr)\s*\[\s*\w+\s*\]", 2),
        (r"(color|col|side|clr)\s*\[\s*\w+\s*\]\s*=\s*(1\s*-|!|\w+\s*\^)\s*(color|col|side|clr)", 2),
        (r"(color|col|side|clr)\s*\[\s*\w+\s*\]\s*\^\s*1", 2),
    ], "cp-algorithms: Bipartite Graph Check", None),
    ("kuhn_matching", "Cặp ghép hai phía (Kuhn)", "D. Đồ thị", "L5", 3, [
        (r"\b(try_kuhn|kuhn|dfs_match|bpm|augment|tryKuhn)\b", 3),
        (r"\b(mt|match|matchR|matchL|ml|mr|pairU|pairV|matched)\s*\[\s*\w+\s*\]\s*==\s*-1", 2),
    ], "cp-algorithms: Kuhn's Algorithm", None),
    ("max_flow", "Luồng cực đại", "D. Đồ thị", "L5", 4, [
        (r"\b(dinic|Dinic|maxflow|max_flow|MaxFlow|edmonds|EdmondsKarp|push_relabel)\b", 3),
        (r"\b(cap|capacity|flow|residual|f)\b[^;]*-=", 1),
        (r"\[\s*\w+\s*\^\s*1\s*\]", 2),
        (r"\b(level|lvl)\s*\[", 1),
        (r"\b(ptr|iter|cur|it)\s*\[\s*\w+\s*\]\s*(\+\+|<)", 1),
    ], "cp-algorithms: Maximum flow - Dinic's algorithm", None),

    # --- Cây
    ("subtree_size", "Kích thước cây con", "E. Cây", "L2", 3, [
        (r"\b(sz|size|siz|sub|cnt)\s*\[\s*(u|v|node|cur|x)\s*\]\s*\+=\s*(sz|size|siz|sub|cnt)\s*\[\s*(v|to|child|c|y|u)\s*\]", 3),
    ], "USACO Silver: Introduction to Tree Algorithms", None),
    ("euler_tour", "Euler tour (tin/tout)", "E. Cây", "L4", 4, [
        (r"\b(tin|in|st|L|tim|start|beg)\s*\[\s*\w+\s*\]\s*=\s*(\+\+\s*)?(timer|cnt|t|tme|tim|time|T|clk)\b", 2),
        (r"\b(tout|out|en|R|ed|fin|finish|end_?t)\s*\[\s*\w+\s*\]\s*=\s*(\+\+\s*)?(timer|cnt|t|tme|tim|time|T|clk)\b", 2),
    ], "USACO Gold: Euler Tour Technique", None),
    ("binary_lifting", "Binary lifting / LCA", "E. Cây", "L4", 4, [
        (r"(\w+)\s*\[\s*(\w+)\s*\]\s*\[\s*(\w+)\s*\]\s*=\s*\1\s*\[\s*\1\s*\[\s*\2\s*\]\s*\[\s*\3\s*-\s*1\s*\]\s*\]\s*\[\s*\3\s*-\s*1\s*\]", 4),
        (r"(\w+)\s*\[\s*(\w+)\s*\]\s*\[\s*(\w+)\s*\]\s*=\s*\1\s*\[\s*\2\s*-\s*1\s*\]\s*\[\s*\1\s*\[\s*\2\s*-\s*1\s*\]\s*\[\s*\3\s*\]\s*\]", 4),
        (r"\b(lca|LCA)\s*\(", 2),
        (r"\b(LOG|LG|LOGN|K|MAXLOG)\b", 1),
        (r"\b(depth|dep|lvl|level|h|d)\s*\[\s*\w+\s*\]\s*=\s*(depth|dep|lvl|level|h|d)\s*\[\s*\w+\s*\]\s*\+\s*1", 1),
    ], "cp-algorithms: Lowest Common Ancestor - Binary Lifting", None),
    ("small_to_large", "Gộp nhỏ vào lớn (small-to-large)", "E. Cây", "L4", 4, [
        (r"if\s*\(\s*(\w+)\s*\[\s*\w+\s*\]\.size\(\)\s*<\s*\1\s*\[\s*\w+\s*\]\.size\(\)\s*\)\s*swap", 4),
        (r"if\s*\(\s*(\w+)\.size\(\)\s*<\s*(\w+)\.size\(\)\s*\)\s*swap\s*\(\s*\1\s*,\s*\2\s*\)", 3),
    ], "USACO Platinum: Small-To-Large Merging", None),
    ("hld", "Heavy-Light Decomposition", "E. Cây", "L5", 4, [
        (r"\b(heavy|hv|son|big|heavy_child)\s*\[", 2),
        (r"\b(head|top|chain_head|hd)\s*\[\s*\w+\s*\]\s*=", 2),
        (r"\b(pos|tin|id|idx|dfn)\s*\[\s*\w+\s*\]\s*=\s*(\w+)\s*\+\+", 1),
    ], "cp-algorithms: Heavy-light decomposition", None),
    ("centroid", "Centroid decomposition", "E. Cây", "L5", 3, [
        (r"\b(centroid|find_centroid|get_centroid|findCentroid|getCentroid)\b", 3),
        (r"\b(removed|del|dead|is_removed|blocked|used|vis)\s*\[\s*\w+\s*\]\s*=\s*(true|1)", 1),
    ], "cp-algorithms: Centroid decomposition", None),

    # --- Toán
    ("gcd", "GCD / thuật toán Euclid", "F. Toán", "L2", 2, [
        (r"\b(__gcd|std::gcd|gcd)\s*\(", 2),
        (r"return\s+\w+\s*==\s*0\s*\?\s*\w+\s*:\s*gcd", 2),
    ], "cp-algorithms: Euclidean algorithm", None),
    ("ext_gcd", "Euclid mở rộng", "F. Toán", "L3", 3, [
        (r"\b(ext_?gcd|extgcd|exgcd|extended_?gcd|egcd|xgcd)\s*\(", 3),
    ], "cp-algorithms: Extended Euclidean Algorithm", None),
    ("sieve", "Sàng nguyên tố", "F. Toán", "L2", 3, [
        (r"for\s*\([^;]*=\s*(\w+)\s*\*\s*\1\s*;[^;]*;\s*\w+\s*\+=\s*\1\s*\)", 3),
        (r"for\s*\([^;]*=\s*2\s*\*\s*(\w+)\s*;[^;]*;\s*\w+\s*\+=\s*\1\s*\)", 2),
        (r"\b(is_?prime|isPrime|composite|sieve|lp|spf|prime|notprime|np|mark)\s*\[", 1),
    ], "cp-algorithms: Sieve of Eratosthenes", None),
    ("linear_sieve", "Sàng tuyến tính", "F. Toán", "L3", 4, [
        (r"\b(lp|spf)\s*\[\s*\w+\s*\*\s*\w+(\[\s*\w+\s*\])?\s*\]\s*=", 2),
        (r"\bprimes\.push_back|\bpr\.push_back", 1),
        (r"(\w+)\s*\[\s*j\s*\]\s*<=\s*(lp|spf)\s*\[\s*i\s*\]", 2),
    ], "cp-algorithms: Linear Sieve", "sieve"),
    ("trial_division", "Phân tích thừa số (chia thử)", "F. Toán", "L2", 3, [
        (r"for\s*\([^;]*;\s*(\w+)\s*\*\s*\1\s*<=\s*\w+\s*;", 2),
        (r"while\s*\(\s*\w+\s*%\s*\w+\s*==\s*0\s*\)", 2),
    ], "cp-algorithms: Integer factorization", None),
    ("binpow", "Luỹ thừa nhị phân", "F. Toán", "L2", 3, [
        (r"\b(binpow|power|pw|modpow|fpow|qpow|mpow|bpow|qp|powmod|pow_mod|expmod|mod_pow)\s*\(", 1),
        (r"if\s*\(\s*\w+\s*&\s*1\s*\)", 1),
        (r"\w+\s*>>=\s*1|\w+\s*/=\s*2", 1),
        (r"(\w+)\s*=\s*\(?\s*\1\s*\*\s*\1\s*\)?\s*%", 2),
    ], "cp-algorithms: Binary Exponentiation", None),
    ("mod_inverse", "Nghịch đảo modulo", "F. Toán", "L3", 2, [
        (r"\b(MOD|mod|M|P|md|p)\s*-\s*2\s*\)", 2),
        (r"\b(inv|inverse|modinv|mod_inv)\s*\(", 1),
    ], "cp-algorithms: Modular Inverse", None),
    ("ncr", "Tổ hợp C(n,k) mod p", "F. Toán", "L3", 3, [
        (r"\b(fact|fac|f|fct|fat)\s*\[\s*\w+\s*\]\s*=\s*(\(\s*)?\1\s*\[\s*\w+\s*-\s*1\s*\]\s*\*", 2),
        (r"\b(inv_?fact|ifac|finv|invfact|inv_fac|ifact|rfact)\s*\[", 2),
        (r"\b(nCr|ncr|C|comb|binom|choose|Comb)\s*\(", 1),
        (r"(\w+)\s*\[\s*i\s*\]\s*\[\s*j\s*\]\s*=\s*\1\s*\[\s*i\s*-\s*1\s*\]\s*\[\s*j\s*-\s*1\s*\]\s*\+\s*\1\s*\[\s*i\s*-\s*1\s*\]\s*\[\s*j\s*\]", 3),
    ], "cp-algorithms: Binomial Coefficients", None),
    ("game_theory", "Lý thuyết trò chơi (Nim / Grundy)", "F. Toán", "L4", 3, [
        (r"\b(grundy|sg|SG|nim|Grundy|sprague)\b", 3),
        (r"\bmex\s*\(", 2),
    ], "cp-algorithms: Sprague-Grundy theorem. Nim", None),
    ("fft", "FFT / NTT", "F. Toán", "L5", 3, [
        (r"\bcomplex\s*<\s*(double|long double)\s*>", 2),
        (r"\b(fft|ntt|FFT|NTT)\s*\(", 3),
    ], "cp-algorithms: Fast Fourier transform", None),
    ("gauss", "Khử Gauss", "F. Toán", "L5", 3, [
        (r"\b(gauss|Gauss|gaussian|gauss_elim)\b", 3),
    ], "cp-algorithms: Gauss & System of Linear Equations", None),

    # --- Chuỗi
    ("kmp", "KMP / hàm tiền tố", "G. Chuỗi", "L4", 3, [
        (r"=\s*(pi|lps|fail|nxt|ne|f|p|kmp|border|b)\s*\[\s*\w+\s*-\s*1\s*\]", 3),
        (r"while\s*\(\s*\w+\s*>\s*0\s*&&\s*\w+\s*\[\s*\w+\s*\]\s*!=\s*\w+\s*\[\s*\w+\s*\]\s*\)", 2),
        (r"\b(prefix_function|kmp|KMP|lps)\b", 1),
    ], "cp-algorithms: Prefix function - Knuth-Morris-Pratt", None),
    ("z_function", "Z-function", "G. Chuỗi", "L4", 3, [
        (r"\bz\s*\[\s*\w+\s*\]\s*=\s*min\s*\(\s*\w+\s*-\s*\w+\s*(\+\s*1\s*)?,\s*z\s*\[\s*\w+\s*-\s*\w+\s*\]\s*\)", 4),
        (r"\b(z_function|zfunc|z_func|Z)\s*\(", 2),
    ], "cp-algorithms: Z-function", None),
    ("string_hash", "Hash chuỗi", "G. Chuỗi", "L3", 4, [
        (r"\b(h|hs|hsh|hash_?|pref|H|ha)\s*\[\s*\w+\s*(\+\s*1)?\s*\]\s*=\s*\(?\s*\1\s*\[\s*\w+\s*(-\s*1)?\s*\]\s*\*\s*\w+", 3),
        (r"\b(pw|pows|p|power|pwr|P|pb)\s*\[\s*\w+\s*\]\s*=\s*\(?\s*\1\s*\[\s*\w+\s*-\s*1\s*\]\s*\*", 2),
        (r"\b(BASE|base|B|BS)\b", 1),
    ], "cp-algorithms: String Hashing", None),
    ("manacher", "Manacher", "G. Chuỗi", "L4", 3, [
        (r"\b(d1|d2)\s*\[", 2),
        (r"min\s*\(\s*(d1|d2|p|P|rad)\s*\[\s*\w+\s*\+\s*\w+\s*-\s*\w+\s*(\+\s*1\s*)?\]", 2),
        (r"\bmanacher\b", 3),
    ], "cp-algorithms: Manacher's Algorithm", None),
    ("suffix_array", "Suffix array / LCP", "G. Chuỗi", "L5", 3, [
        (r"\b(sa|SA|suffix_array|suf)\s*\[", 1),
        (r"\b\w+\s*<<=\s*1\b|\bk\s*\*=\s*2", 1),
        (r"\blcp\s*\[", 2),
        (r"\b(suffix_array|build_sa|kasai)\b", 2),
    ], "cp-algorithms: Suffix Array", None),
    ("aho_corasick", "Aho-Corasick", "G. Chuỗi", "L5", 3, [
        (r"\b(fail|link|suf|slink|fail_link)\s*\[\s*\w+\s*\]\s*=", 2),
        (r"\b(aho|AhoCorasick|aho_corasick)\b", 3),
    ], "cp-algorithms: Aho-Corasick algorithm", "trie"),
    ("suffix_automaton", "Suffix automaton", "G. Chuỗi", "L5", 4, [
        (r"\b(sam|SAM|suffix_automaton)\b", 2),
        (r"\b(len|length)\s*\[\s*\w+\s*\]\s*=\s*(len|length)\s*\[\s*\w+\s*\]\s*\+\s*1", 1),
        (r"\b(link|lnk)\s*\[\s*(clone|cl)\s*\]", 3),
    ], "cp-algorithms: Suffix Automaton", None),

    # --- Hình học
    ("cross_product", "Tích có hướng (hình học)", "H. Hình học", "L4", 2, [
        (r"\b(cross|crs|ccw|orient|area2|det)\s*\(", 2),
        (r"\.x\s*\*\s*\w+\.y\s*-\s*\w+\.y\s*\*\s*\w+\.x", 2),
    ], "cp-algorithms: Basic Geometry", None),
    ("convex_hull", "Bao lồi", "H. Hình học", "L4", 4, [
        (r"while\s*\([^;{]{0,40}?(size\(\)|\w+)\s*(>=\s*(\w+\s*\+\s*)?2|>\s*(\w+\s*\+\s*)?1)\s*&&[^;{]{0,80}?(cross|ccw|orient|crs|area2)\s*\(", 3),
        (r"\b(convex_hull|convexHull|hull|ConvexHull)\b", 2),
        (r"\bsort\s*\(\s*\w+\.begin", 1),
    ], "cp-algorithms: Convex hull construction", "cross_product"),
    ("shoelace", "Diện tích đa giác (shoelace)", "H. Hình học", "L4", 3, [
        (r"\w+\s*\[\s*i\s*\]\.x\s*\*\s*\w+\s*\[\s*(i\s*\+\s*1|j)[^\]]*\]\.y", 3),
        (r"\bx\s*\[\s*i\s*\]\s*\*\s*y\s*\[\s*(i\s*\+\s*1|j)", 3),
    ], "cp-algorithms: Area of simple polygon", None),
]

LEVEL_ORDER = {"L1": 1, "L2": 2, "L3": 3, "L4": 4, "L5": 5}

COMPILED = [(rid, name, group, level, th, [(re.compile(harden_pattern(p)), w) for p, w in sig], ref, req)
            for rid, name, group, level, th, sig, ref, req in RULES]

# Kỹ thuật "chung chung" bị ẩn khi đã có kỹ thuật cụ thể hơn
SUPPRESS = {
    "priority_queue": ["dijkstra", "prim"],
    "stl_binary_search": ["lis", "coord_compress"],
    "dp": ["knapsack", "lis", "grid_dp", "range_dp", "digit_dp", "bitmask_dp", "tree_dp", "sos_dp", "lcs_edit", "memoization"],
    "bitmask_enum": ["bitmask_dp", "sos_dp"],
    "tarjan_lowlink": ["bridges", "articulation", "scc"],
    "cross_product": ["convex_hull"],
    "binary_search": ["binary_search_answer"],
    "trie": ["aho_corasick"],
    "dfs": ["tree_dp", "tarjan_lowlink", "bridges", "articulation", "scc", "euler_tour", "hld", "centroid", "binary_lifting"],
    "sieve": ["linear_sieve"],
    "gcd": ["ext_gcd"],
    "segment_tree": ["lazy_propagation"],
}


def line_of(starts, pos):
    return bisect.bisect_right(starts, pos)


# ---------------------------------------------------------- độ phức tạp

LOOP_KW = re.compile(r"\b(for|while)\b")


def loop_nesting(code):
    """Độ lồng vòng lặp lớn nhất (xử lý cả vòng không có ngoặc nhọn)."""
    i, n = 0, len(code)
    stack = []      # mỗi phần tử: số vòng lặp mở khối này
    pending = 0     # số header vòng lặp chưa gắn với khối { }
    best = 0
    paren = 0
    last_close_brace = False
    while i < n:
        m = LOOP_KW.match(code, i) if (code[i].isalpha() and (i == 0 or not (code[i - 1].isalnum() or code[i - 1] == "_"))) else None
        if m and paren == 0:
            kw = m.group(1)
            j = m.end()
            while j < n and code[j].isspace():
                j += 1
            if j < n and code[j] == "(":
                depth, k = 0, j
                while k < n:
                    if code[k] == "(":
                        depth += 1
                    elif code[k] == ")":
                        depth -= 1
                        if depth == 0:
                            break
                    k += 1
                after = k + 1
                while after < n and code[after].isspace():
                    after += 1
                if kw == "while" and last_close_brace and after < n and code[after] == ";":
                    i = after + 1  # đuôi do-while
                    continue
                pending += 1
                best = max(best, sum(stack) + pending)
                i = k + 1
                last_close_brace = False
                continue
        c = code[i]
        if c == "(":
            paren += 1
        elif c == ")":
            paren -= 1
        elif c == "{":
            stack.append(pending)
            pending = 0
        elif c == "}":
            if stack:
                stack.pop()
            last_close_brace = True
            i += 1
            continue
        elif c == ";" and paren == 0:
            pending = 0
        if not c.isspace():
            last_close_brace = False
        i += 1
    return best


# Định nghĩa hàm: `<kiểu trả về> tên(tham số) [const] {`, phần kiểu bắt đầu từ đầu một dòng
# (có thể trải nhiều dòng, có thể có `template<...>` phía trước). Trước đây là một regex duy
# nhất có hai lượng từ chồng lấn (`[\w\s...]+?` rồi `\b(\w+)`): O(n²) trên một định danh hay
# một dòng dấu cách dài (64 KiB dấu cách mất ~1 phút). Giờ tách thành các bước tuyến tính.
_FUNC_NAME = re.compile(r"\b([A-Za-z_]\w*)\s*(?=\()")
_PARAMS_THEN_BODY = re.compile(r"\((?:[^;{}()]|\([^;{}()]{0,400}\)){0,400}\)\s*(?:const\s*)?\{")
_TEMPLATE_HEADER = re.compile(r"\btemplate\s*<[^>]{0,400}>")
_TYPE_RUN = re.compile(r"[\w:<>,*&\s]+")
_NOT_FUNCTIONS = {"if", "for", "while", "switch", "main", "operator", "return", "catch", "sizeof"}
MAX_FUNCTION_DEFS = 2000


def _function_bodies(code):
    """[(tên, vị trí '{', vị trí '}' khớp hoặc len(code))] của các định nghĩa hàm."""
    shadow = _TEMPLATE_HEADER.sub(lambda m: " " * len(m.group()), code)  # cùng độ dài với code
    run_starts, run_ends = [], []
    for m in _TYPE_RUN.finditer(shadow):
        run_starts.append(m.start())
        run_ends.append(m.end())
    newlines = [m.start() for m in re.finditer("\n", shadow)]
    close_of, stack = {}, []
    for m in re.finditer(r"[{}]", code):
        if m.group() == "{":
            stack.append(m.start())
        elif stack:
            close_of[stack.pop()] = m.start()
    out = []
    for m in _FUNC_NAME.finditer(code):
        name, start = m.group(1), m.start()
        if name in _NOT_FUNCTIONS:
            continue
        # phần trước tên (tới đầu dòng) phải toàn ký tự của kiểu: `int `, `vector<int> `,
        # `long long\n`, `static inline T& `... Tên là ký tự của kiểu nên nằm trong một run.
        k = bisect.bisect_right(run_starts, start) - 1
        if k < 0 or run_ends[k] <= start:
            continue
        rs = run_starts[k]
        if rs == 0:
            line_start = 0
        else:
            j = bisect.bisect_left(newlines, rs)
            if j >= len(newlines) or newlines[j] >= start:
                continue  # không có đầu dòng nào giữa phần kiểu và tên (vd. `x = f(a)`)
            line_start = newlines[j] + 1
        if start - line_start < 1:
            continue
        p = _PARAMS_THEN_BODY.match(code, m.end())
        if not p:
            continue
        open_pos = p.end() - 1
        out.append((name, open_pos, close_of.get(open_pos, len(code))))
        if len(out) >= MAX_FUNCTION_DEFS:
            break
    return out


def recursive_functions(code):
    found = set()
    for name, open_pos, close_pos in _function_bodies(code):
        if name not in found and re.search(rf"\b{re.escape(name)}\s*\(", code[open_pos + 1:close_pos]):
            found.add(name)
    return sorted(found)


LOG_SOURCES = {
    "segment_tree": "segment tree", "fenwick": "Fenwick", "priority_queue": "heap",
    "dijkstra": "heap (Dijkstra)", "stl_set_map": "set/map", "stl_binary_search": "lower_bound",
    "binary_search": "chặt nhị phân", "binary_search_answer": "chặt nhị phân kết quả",
    "custom_sort": "sort", "binary_lifting": "binary lifting", "sparse_table": "sparse table",
    "dsu": "DSU (gần O(1))", "pbds": "ordered set", "lis": "lower_bound", "binpow": "luỹ thừa nhị phân",
}


# Độ phức tạp chuẩn của từng kỹ thuật (n đỉnh/phần tử, m cạnh, q truy vấn)
KNOWN_COMPLEXITY = {
    "dijkstra": "O((n + m) log n)", "bfs": "O(n + m)", "zero_one_bfs": "O(n + m)",
    "dfs": "O(n + m)", "grid_traversal": "O(R · C)", "topo_sort": "O(n + m)",
    "bellman_ford": "O(n · m)", "floyd_warshall": "O(n³)", "kruskal": "O(m log m)",
    "prim": "O(m log n)", "tarjan_lowlink": "O(n + m)", "bridges": "O(n + m)",
    "articulation": "O(n + m)", "scc": "O(n + m)", "two_sat": "O(n + m)",
    "kuhn_matching": "O(n · m)", "max_flow": "O(n² · m) (Dinic, thực tế nhanh hơn)",
    "segment_tree": "O(n + q log n)", "lazy_propagation": "O(n + q log n)",
    "fenwick": "O((n + q) log n)", "dsu": "O((n + q) · α(n))", "sparse_table": "O(n log n + q)",
    "sqrt_decomp": "O((n + q) √n)", "mo_algorithm": "O((n + q) √n)", "treap": "O(q log n) kỳ vọng",
    "binary_lifting": "O((n + q) log n)", "euler_tour": "O(n)", "hld": "O(q log² n)",
    "centroid": "O(n log n)", "small_to_large": "O(n log² n)",
    "kmp": "O(n + m)", "z_function": "O(n)", "string_hash": "O(n) dựng, O(1) mỗi truy vấn",
    "manacher": "O(n)", "suffix_array": "O(n log n)", "aho_corasick": "O(tổng độ dài + số lần khớp)",
    "trie": "O(tổng độ dài chuỗi)", "sieve": "O(n log log n)", "linear_sieve": "O(n)",
    "binpow": "O(log b) mỗi lần", "knapsack": "O(n · W)", "lis": "O(n log n)",
    "grid_dp": "O(R · C)", "lcs_edit": "O(n · m)", "range_dp": "O(n³) (thường)",
    "bitmask_dp": "O(2^n · n) hoặc O(2^n · n²)", "sos_dp": "O(2^n · n)", "digit_dp": "O(số chữ số · trạng thái · 10)",
    "prefix_sum": "O(n + q)", "prefix_sum_2d": "O(R · C + q)", "two_pointers": "O(n)",
    "sliding_window_deque": "O(n)", "monotonic_stack": "O(n)", "convex_hull": "O(n log n)",
    "matrix_expo": "O(k³ log n)", "fft": "O(n log n)", "gauss": "O(n³)",
    "binary_search_answer": "O(log(khoảng) × chi phí check)", "meet_in_middle": "O(2^(n/2) · n)",
}


def estimate_complexity(code, found_ids, primary_ids=None):
    primary_ids = primary_ids if primary_ids is not None else found_ids
    nest = loop_nesting(code)
    rec = recursive_functions(code)
    has_sort = bool(re.search(r"\bsort\s*\(", code))
    logs = sorted({LOG_SOURCES[t] for t in found_ids if t in LOG_SOURCES and t != "dsu"}
                  | ({"sort"} if has_sort else set()))
    notes = []
    if "bitmask_dp" in found_ids or "bitmask_enum" in found_ids:
        base = "O(2^n · n)" if nest >= 2 else "O(2^n)"
    elif nest == 0:
        base = "O(1)"
    elif nest == 1:
        base = "O(n)"
    elif nest == 2:
        base = "O(n²)"
    else:
        base = f"O(n^{nest})"
    est = base
    if logs and not base.startswith("O(2^"):
        est = base[:-1] + " log n)" if base != "O(1)" else "O(log n)"
    if rec:
        if any(t in found_ids for t in ("memoization", "dp")):
            notes.append("Có đệ quy + nhớ: độ phức tạp ≈ số trạng thái × chi phí mỗi trạng thái.")
        elif any(t in found_ids for t in ("segment_tree", "dfs", "bfs", "dsu", "binary_lifting", "euler_tour")):
            notes.append("Đệ quy thuộc cấu trúc/duyệt đồ thị: thường O((n+m)) hoặc O(log n) mỗi truy vấn.")
        else:
            notes.append("Có đệ quy không nhớ: có thể tăng theo hàm mũ — cần kiểm tra số lời gọi.")
    if "dsu" in found_ids:
        notes.append("DSU có nén đường: mỗi thao tác gần O(1) (α(n)).")
    by_tech = [{"id": t, "complexity": KNOWN_COMPLEXITY[t]} for t in primary_ids if t in KNOWN_COMPLEXITY]
    if by_tech:
        notes.append("Độ phức tạp lấy theo kỹ thuật chính được nhận diện; 'loop_estimate' chỉ dựa trên độ lồng vòng lặp.")
    else:
        notes.append("Ước lượng thô từ độ lồng vòng lặp; n là kích thước đầu vào chính.")
    return {"estimate": " + ".join(dict.fromkeys(b["complexity"] for b in by_tech)) if by_tech else est,
            "loop_estimate": est, "by_technique": by_tech,
            "max_loop_nesting": nest, "recursive_functions": rec,
            "log_factors": logs, "notes": notes}


# ------------------------------------------------------------------ chính


def detect(code):
    clean = clamp_runs(expand_macros(strip_comments(code)))
    starts = [m.end() for m in re.finditer("\n", clean)]
    raw_lines = code.split("\n")
    results = {}
    for rid, name, group, level, th, sigs, ref, req in COMPILED:
        score, evidence = 0, []
        for rx, w in sigs:
            hits = list(rx.finditer(clean))
            if hits:
                score += w
                for h in hits[:3]:
                    ln = line_of(starts, h.start()) + 1
                    if ln not in [e["line"] for e in evidence]:
                        evidence.append({"line": ln, "code": raw_lines[ln - 1].strip()[:120] if ln - 1 < len(raw_lines) else ""})
        if score >= th:
            results[rid] = {"id": rid, "name": name, "group": group, "level": level,
                            "score": score, "threshold": th, "evidence": sorted(evidence, key=lambda e: e["line"])[:6],
                            "reference": ref, "requires": req}
    # luật phụ thuộc
    for rid in list(results):
        req = results[rid]["requires"]
        if req and req not in results:
            del results[rid]
    # DFS: cần hàm đệ quy thật sự
    rec = recursive_functions(clean)
    if "dfs" in results and not rec:
        del results["dfs"]
    found = set(results)
    hidden = set()
    for general, specifics in SUPPRESS.items():
        if general in found and any(s in found for s in specifics):
            hidden.add(general)
    techniques = sorted(results.values(), key=lambda r: (-LEVEL_ORDER[r["level"]], -r["score"]))
    for t in techniques:
        t["primary"] = t["id"] not in hidden
        t.pop("requires", None)
    primary = [t["id"] for t in techniques if t["primary"]]
    return {
        "techniques": techniques,
        "complexity": estimate_complexity(clean, found, primary),
        "max_level": max((t["level"] for t in techniques if t["primary"]), key=lambda l: LEVEL_ORDER[l], default=None),
    }


def main():
    ap = argparse.ArgumentParser(description="Nhận diện kỹ thuật CP trong code C++")
    ap.add_argument("source")
    ap.add_argument("--pretty", action="store_true")
    ap.add_argument("--all", action="store_true", help="hiện cả kỹ thuật chung bị ẩn")
    args = ap.parse_args()
    res = detect(open(args.source).read())
    if not args.pretty:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return
    print(f"Độ phức tạp ước lượng: {res['complexity']['estimate']}  (lồng vòng lặp: {res['complexity']['max_loop_nesting']}, đệ quy: {', '.join(res['complexity']['recursive_functions']) or 'không'})")
    for t in res["techniques"]:
        if not t["primary"] and not args.all:
            continue
        lines = ", ".join(str(e["line"]) for e in t["evidence"])
        print(f"  [{t['level']}] {t['name']:<45} điểm {t['score']}/{t['threshold']}  dòng {lines}   ({t['reference']})")
    for note in res["complexity"]["notes"]:
        print("  •", note)


if __name__ == "__main__":
    main()
