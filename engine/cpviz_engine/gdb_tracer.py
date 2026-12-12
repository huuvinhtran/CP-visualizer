"""
Chạy BÊN TRONG gdb (gdb -batch -x gdb_tracer.py). Không import trực tiếp.

Ghi lại trạng thái chương trình C++ của người dùng (dòng, call stack, biến cục bộ, biến
toàn cục, stdout) tại mỗi bước và ghi ra file JSON. Cấu hình đọc từ biến môi trường
CPVIZ_CONFIG (do trace_cpp.py tạo).

Cách bước: đặt breakpoint ở mọi địa chỉ trong line table của file người dùng rồi
`continue`, thay vì `step`. Lệnh `step` của gdb chạy từng lệnh máy (single-step) trong
một dòng, nên vòng lặp viết trên một dòng chạy chậm hàng trăm lần và vòng lặp vô hạn
làm `step` không bao giờ trả về. Với breakpoint, code chạy tốc độ thật giữa hai lần
dừng; thư viện chuẩn không có breakpoint nên chạy thẳng.

Một bước được ghi khi: đổi frame, đổi dòng, hoặc nhảy lùi trong cùng dòng (vòng lặp
viết trên một dòng: mỗi vòng là một bước). Dừng tiến lên trong cùng dòng (nhiều câu
lệnh trên một dòng) được gộp vào một bước.

Hết MAX_STEPS bước: xoá breakpoint, cho chương trình chạy nốt để có đủ stdout. Một luồng
canh giờ gửi SIGINT cho chương trình sau TIME_LIMIT_S giây; gdb dừng lại và trace một
phần vẫn được ghi kèm dòng đang chạy (thường là vòng lặp không dừng).
"""
import json
import os
import re
import signal
import struct
import threading
import time

import gdb  # type: ignore  # chỉ có khi chạy trong gdb

FORMAT_VERSION = 1

CFG = json.load(open(os.environ["CPVIZ_CONFIG"]))
SRC = os.path.realpath(CFG["source"])
MAX_STEPS = CFG.get("max_steps", 3000)
MAX_ELEMS = CFG.get("max_elems", 64)          # phần tử tối đa của một mảng/container cấp ngoài
SCAN_ELEMS = CFG.get("scan_elems", 4096)      # phần tử đọc để tìm phần "đã dùng" của mảng lớn
MAX_DEPTH = CFG.get("max_value_depth", 3)
MAX_FRAMES = CFG.get("max_frames", 40)        # frame được ghi vào stack (trong cùng trước)
LOCALS_FRAMES = CFG.get("locals_frames", 8)   # chỉ đọc biến cục bộ của chừng này frame trong
                                              # cùng + frame ngoài cùng (main); đệ quy sâu
                                              # không làm mỗi bước chậm theo độ sâu
FRAME_WALK = CFG.get("frame_walk_limit", 2000)  # frame tối đa duyệt khi tìm frame người dùng
MAX_CHARS = CFG.get("max_value_chars", 200)
MAX_STDOUT = CFG.get("max_stdout_bytes", 64 * 1024)
MAX_TRACE_BYTES = CFG.get("max_trace_bytes", 12 * 1024 * 1024)
TIME_LIMIT_S = CFG.get("time_limit_s", 10.0)
STDOUT_FILE = CFG["stdout_file"]
PROGRESS_FILE = CFG.get("progress_out")       # JSON lines: các bước đã ghi, phòng khi gdb bị giết

SCALAR_CODES = {gdb.TYPE_CODE_INT, gdb.TYPE_CODE_FLT, gdb.TYPE_CODE_BOOL,
                gdb.TYPE_CODE_CHAR, gdb.TYPE_CODE_ENUM}
SIZE_RE = re.compile(r"(?:length|with|of size|size)\s+(\d+)")
_STRUCT_FMT = {(1, True): "b", (1, False): "B", (2, True): "h", (2, False): "H",
               (4, True): "i", (4, False): "I", (8, True): "q", (8, False): "Q"}


# JavaScript (JSON.parse ở trình duyệt) làm tròn số nguyên vượt 2^53 - 1: long long kiểu
# 10^18, giá trị hash, mod 2^64... sẽ hiện sai. Ghi các số đó dạng chuỗi thập phân.
MAX_SAFE_INT = 2 ** 53 - 1


def safe_int(x):
    return x if -MAX_SAFE_INT <= x <= MAX_SAFE_INT else str(x)


def safe_ints(items, elem_size):
    if elem_size < 8:
        return items  # int 32-bit trở xuống luôn an toàn
    return [safe_int(x) if type(x) is int else x for x in items]


def clip(s):
    s = str(s)
    return s if len(s) <= MAX_CHARS else s[:MAX_CHARS] + "…"


_USER_FILE_CACHE = {}


def is_user_file(symtab):
    if symtab is None:
        return False
    key = symtab.filename
    hit = _USER_FILE_CACHE.get(key)
    if hit is None:
        try:
            hit = os.path.realpath(symtab.fullname()) == SRC
        except Exception:
            hit = False
        _USER_FILE_CACHE[key] = hit
    return hit


# ------------------------------------------------------------------ đọc giá trị


def scalar(val):
    t = val.type.strip_typedefs()
    code = t.code
    if code == gdb.TYPE_CODE_BOOL:
        return bool(int(val))
    if code == gdb.TYPE_CODE_FLT:
        f = float(val)
        return f if f == f and abs(f) != float("inf") else str(f)
    if code == gdb.TYPE_CODE_CHAR or (code == gdb.TYPE_CODE_INT and t.sizeof == 1
                                      and "char" in str(t)):
        c = int(val) & 0xFF
        return chr(c) if 32 <= c < 127 else c
    if code == gdb.TYPE_CODE_ENUM:
        return clip(val)
    if t.sizeof > 8:
        return safe_int(wide_int(val, t))
    return safe_int(int(val))


def wide_int(val, t):
    """__int128 (hay dùng trong CP): int(val) của gdb báo lỗi với số nguyên quá 8 byte."""
    raw = bytes(val.bytes) if hasattr(val, "bytes") else bytes(
        gdb.selected_inferior().read_memory(int(val.address), t.sizeof))
    signed = "unsigned" not in str(t)
    return int.from_bytes(raw, "little", signed=signed)


def fast_scalar_array(val, elem_t, n, cap, zero_trim):
    """Đọc mảng số bằng một lần read_memory, chỉ đọc tối đa SCAN_ELEMS phần tử đầu.

    Mảng toàn cục kiểu CP (`int a[1000005]`) thường chỉ dùng phần đầu: phần "đã dùng" là
    tới phần tử khác 0 cuối cùng trong vùng đã đọc. Không đọc cả mảng ở mỗi bước (8 MB
    cho `long long a[1e6]`), nếu không trace sẽ chậm hàng nghìn lần."""
    code = elem_t.code
    size = elem_t.sizeof
    if code == gdb.TYPE_CODE_FLT:
        fmt = {4: "f", 8: "d"}.get(size)
    elif code in (gdb.TYPE_CODE_INT, gdb.TYPE_CODE_BOOL, gdb.TYPE_CODE_ENUM):
        signed = code != gdb.TYPE_CODE_BOOL and not str(elem_t).startswith("unsigned")
        try:
            signed = signed and elem_t.is_signed  # gdb >= 12
        except Exception:
            pass
        fmt = _STRUCT_FMT.get((size, signed))
    else:
        return None
    if fmt is None or size == 0:
        return None
    scan = min(n, max(SCAN_ELEMS, cap))
    try:
        raw = bytes(gdb.selected_inferior().read_memory(int(val.address), scan * size))
    except Exception:
        return None
    used = scan
    if zero_trim:
        used = (len(raw.rstrip(b"\x00")) + size - 1) // size
    k = min(used, cap)
    items = list(struct.unpack_from("<" + fmt * k, raw, 0))
    if code == gdb.TYPE_CODE_BOOL:
        items = [bool(x) for x in items]
    elif code == gdb.TYPE_CODE_FLT:
        items = [x if x == x and abs(x) != float("inf") else str(x) for x in items]
    else:
        items = safe_ints(items, size)
    meta = {"kind": "array", "size": n}
    if zero_trim and scan == n:
        meta["used"] = used
        meta["truncated"] = len(items) < used
    else:
        meta["truncated"] = len(items) < n
    return items, meta


VECTOR_RE = re.compile(r"^std::(?:__debug::)?vector<(.+), std::allocator<.+> >$")
_VECTOR_INFO = {}


def _num_fmt(elem_t):
    """Định dạng struct cho một kiểu số, hoặc None."""
    size = elem_t.sizeof
    if elem_t.code == gdb.TYPE_CODE_FLT:
        return {4: "f", 8: "d"}.get(size)
    if elem_t.code not in (gdb.TYPE_CODE_INT, gdb.TYPE_CODE_CHAR, gdb.TYPE_CODE_ENUM):
        return None
    signed = not str(elem_t).startswith("unsigned")
    try:
        signed = signed and elem_t.is_signed
    except Exception:
        pass
    return _STRUCT_FMT.get((size, signed))


def vector_info(st, sample):
    """Với std::vector<số> (trừ vector<bool>): (fmt, cỡ phần tử, kiểu phần tử, offset của
    _M_start và _M_finish trong object). Tính một lần cho mỗi kiểu; None nếu không áp dụng."""
    key = str(st)
    if key in _VECTOR_INFO:
        return _VECTOR_INFO[key]
    info = None
    if VECTOR_RE.match(key):
        try:
            elem_t = st.template_argument(0).strip_typedefs()
            fmt = _num_fmt(elem_t)
            if fmt is not None:
                impl = sample["_M_impl"]
                base = int(sample.address)
                info = (fmt, elem_t.sizeof, elem_t,
                        int(impl["_M_start"].address) - base, int(impl["_M_finish"].address) - base)
        except Exception:
            info = None
    _VECTOR_INFO[key] = info
    return info


def _convert(items, elem_t):
    if elem_t.code == gdb.TYPE_CODE_FLT:
        return [x if x == x and abs(x) != float("inf") else str(x) for x in items]
    if elem_t.code == gdb.TYPE_CODE_CHAR or (elem_t.sizeof == 1 and "char" in str(elem_t)):
        return [chr(c & 0xFF) if 32 <= (c & 0xFF) < 127 else c for c in items]
    return safe_ints(items, elem_t.sizeof)


def _read_vector_at(inf, info, header, off, cap):
    fmt, esize, elem_t, o_start, o_finish = info
    start = struct.unpack_from("<Q", header, off + o_start)[0]
    finish = struct.unpack_from("<Q", header, off + o_finish)[0]
    n = (finish - start) // esize
    if n < 0 or n > 50_000_000:
        return "?", {"kind": "uninitialized"}
    k = min(n, cap)
    raw = bytes(inf.read_memory(start, k * esize)) if k else b""
    items = _convert(list(struct.unpack_from("<" + fmt * k, raw, 0)), elem_t)
    return items, {"kind": "vector", "size": n, "truncated": n > k,
                   "summary": f"std::vector of length {n}"}


def fast_vector(val, st, cap):
    """std::vector<số>: đọc thẳng vùng nhớ [_M_start, _M_finish) một lần.

    Pretty-printer của libstdc++ đọc từng phần tử qua Python, chậm khi có nhiều vector
    (danh sách kề `vector<int> g[N]` của bài đồ thị). Không áp dụng được thì trả None để
    dùng pretty-printer như cũ."""
    try:
        info = vector_info(st, val)
        if info is None:
            return None
        inf = gdb.selected_inferior()
        header = bytes(inf.read_memory(int(val.address), st.sizeof))
        return _read_vector_at(inf, info, header, 0, cap)
    except Exception:
        return None


def fast_vector_array(val, elem_t, n, cap, zero_trim):
    """Mảng C các std::vector<số> (`vector<int> adj[N]`): đọc header của cả đoạn mảng
    bằng một lần read_memory rồi đọc dữ liệu từng vector. Cắt các vector rỗng ở cuối."""
    try:
        info = vector_info(elem_t, val[0])
        if info is None:
            return None
        inf = gdb.selected_inferior()
        k = min(n, cap)
        es = elem_t.sizeof
        header = bytes(inf.read_memory(int(val.address), k * es))
        inner = max(8, MAX_ELEMS // 4)
        items = [_read_vector_at(inf, info, header, i * es, inner)[0] for i in range(k)]
        if zero_trim:
            while items and items[-1] == []:
                items.pop()
        return items, {"kind": "array", "size": n, "truncated": k < n}
    except Exception:
        return None


def trim_array(items, zero_trim):
    """Mảng toàn cục kích thước MAXN thường chỉ dùng phần đầu: cắt đuôi toàn 0."""
    if not zero_trim:
        return items
    last = -1
    for i, x in enumerate(items):
        if x not in (0, False, None, "", [], {}):
            last = i
    return items[: last + 1]


def to_json(val, depth=0, zero_trim=False):
    """Đổi gdb.Value sang JSON thuần. Trả về (value, meta) với meta mô tả kiểu/kích thước."""
    try:
        t = val.type
        if t.code == gdb.TYPE_CODE_REF or t.code == gdb.TYPE_CODE_RVALUE_REF:
            val = val.referenced_value()
            t = val.type
        st = t.strip_typedefs()

        if st.code == gdb.TYPE_CODE_STRUCT:
            fv = fast_vector(val, st, MAX_ELEMS if depth == 0 else max(8, MAX_ELEMS // 4))
            if fv is not None:
                return fv

        vis = gdb.default_visualizer(val)
        if vis is not None:
            hint = vis.display_hint() if hasattr(vis, "display_hint") else None
            if hint == "string":
                s = vis.to_string()
                s = s.string() if isinstance(s, gdb.Value) else str(s)
                return clip(s.strip('"')), {"kind": "string"}
            if not hasattr(vis, "children"):
                s = vis.to_string()
                return (clip(s) if s is not None else None), {"kind": "opaque"}
            if str(st).startswith("std::bitset<"):
                return bitset_bits(vis, st, depth)
            summary = vis.to_string()
            summary = str(summary) if summary is not None else ""
            m = SIZE_RE.search(summary)
            total = int(m.group(1)) if m else None
            if total is not None and total > 10_000_000:
                # container chưa được khởi tạo (đọc rác trong bộ nhớ)
                return "?", {"kind": "uninitialized", "summary": clip(summary)}
            cap = MAX_ELEMS * (2 if hint == "map" else 1)
            if depth >= 1:
                cap = max(8, cap // 4)
            kids = []
            count = 0
            for _, child in vis.children():
                count += 1
                if len(kids) >= cap:
                    break  # không duyệt hết container lớn
                if depth >= MAX_DEPTH:
                    kids.append("…")
                elif isinstance(child, gdb.Value):
                    kids.append(to_json(child, depth + 1)[0])
                else:
                    kids.append(child if isinstance(child, (int, float, bool)) else clip(child))
            if total is None:
                total = count if count <= len(kids) else None
            if hint == "map":
                pairs = [[kids[i], kids[i + 1]] for i in range(0, len(kids) - 1, 2)]
                size = total if total is not None else len(pairs)
                return pairs, {"kind": "map", "size": size,
                               "truncated": size > len(pairs), "summary": clip(summary)}
            kind = "list"
            low = summary.lower()
            for k in ("priority_queue", "queue", "stack", "deque", "set", "vector", "bitset", "list"):
                if k in low or k in str(st):
                    kind = k
                    break
            size = total if total is not None else len(kids)
            return kids, {"kind": kind, "size": size, "truncated": size > len(kids),
                          "summary": clip(summary)}

        code = st.code
        if code in SCALAR_CODES:
            return scalar(val), {"kind": "scalar"}
        if code == gdb.TYPE_CODE_ARRAY:
            lo, hi = st.range()
            n = hi - lo + 1
            elem_t = st.target().strip_typedefs()
            # chỉ `char`: mảng `unsigned char` / `uint8_t` trong CP thường là mảng số.
            # Byte sau NUL là rác (mảng chưa gán hết) nên chỉ giải mã tới NUL, và không để
            # một byte UTF-8 hỏng làm rơi xuống nhánh mảng số.
            if elem_t.sizeof == 1 and str(elem_t.unqualified()) in ("char", "signed char"):
                try:
                    raw = bytes(gdb.selected_inferior().read_memory(int(val.address), min(n, MAX_CHARS + 1)))
                    return clip(raw.split(b"\x00")[0].decode("utf-8", errors="replace")), {"kind": "string"}
                except Exception:
                    pass
            cap = MAX_ELEMS if depth == 0 else max(8, MAX_ELEMS // 4)
            fast = fast_scalar_array(val, elem_t, n, cap, zero_trim)
            if fast is None and depth == 0 and elem_t.code == gdb.TYPE_CODE_STRUCT:
                fast = fast_vector_array(val, elem_t, n, cap, zero_trim)
            if fast is not None:
                return fast
            items = []
            for i in range(min(n, cap)):
                if depth >= MAX_DEPTH:
                    items.append("…")
                    break
                items.append(to_json(val[lo + i], depth + 1, zero_trim)[0])
            if zero_trim:
                items = trim_array(items, True)
            return items, {"kind": "array", "size": n, "truncated": len(items) < n}
        if code == gdb.TYPE_CODE_PTR:
            addr = int(val)
            meta = {"kind": "pointer"}
            pointee = st.target().strip_typedefs()
            # Địa chỉ thô không giúp người học: biến con trỏ (không phải con trỏ nằm trong
            # mảng/struct) kèm giá trị nó trỏ tới, một tầng, để không lần theo cả danh sách liên kết.
            if addr and depth == 0 and (pointee.code in SCALAR_CODES or pointee.code == gdb.TYPE_CODE_STRUCT):
                if pointee.sizeof == 1 and str(pointee.unqualified()) in ("char", "signed char"):
                    try:
                        meta["target"] = clip(val.string(errors="replace", length=MAX_CHARS + 1).split("\x00")[0])
                    except Exception:
                        pass
                else:
                    target, tmeta = to_json(val.dereference(), 1)
                    if tmeta.get("kind") != "error":
                        meta["target"] = target
            return (hex(addr) if addr else None), meta
        if code in (gdb.TYPE_CODE_STRUCT, gdb.TYPE_CODE_UNION):
            if str(st).startswith("std::array<"):
                # libstdc++ không có pretty printer cho std::array: bỏ lớp vỏ _M_elems
                return to_json(val["_M_elems"], depth, zero_trim)
            if depth >= MAX_DEPTH:
                return "…", {"kind": "struct"}
            out = {}
            for f in st.fields():
                if f.artificial or getattr(f, "is_base_class", False) or not f.name:
                    continue
                if hasattr(f, "bitpos") is False:  # static member
                    continue
                try:
                    out[f.name] = to_json(val[f.name], depth + 1)[0]
                except Exception:
                    out[f.name] = "?"
            return out, {"kind": "struct"}
        return clip(val), {"kind": "other"}
    except Exception as e:  # giá trị chưa khởi tạo / không đọc được
        return "?", {"kind": "error", "error": clip(e)[:80]}


def bitset_bits(vis, st, depth):
    """Printer của libstdc++ chỉ liệt kê các bit bật ([0] = 1, [2] = 1…), mất vị trí nếu chỉ
    giữ giá trị. Trả đủ dãy bit theo chỉ số để khớp với bs[i] trong code."""
    n = int(st.template_argument(0))
    cap = MAX_ELEMS if depth == 0 else max(8, MAX_ELEMS // 4)
    bits = [0] * min(n, cap)
    for name, child in vis.children():
        i = int(str(name).strip("[]"))
        if i >= len(bits):
            break
        bits[i] = 1 if int(child) else 0
    return bits, {"kind": "bitset", "size": n, "truncated": n > len(bits)}


# (frame_key, block.start, tên) của biến đã thấy ở một dòng khác dòng khai báo. Biến khai báo
# đúng dòng sắp chạy (`for (int i = 0; ...)`, `int x = f();`) chưa được gán: giá trị là rác của
# stack, nên chỉ hiện sau khi chương trình đã đi qua dòng đó trong lần gọi hàm này.
_BORN = set()


def forget_dead_frames(live_keys):
    _BORN.difference_update({b for b in _BORN if b[0] not in live_keys})


def frame_vars(frame):
    out = {}
    try:
        block = frame.block()
    except RuntimeError:
        return out
    cur_line = frame.find_sal().line
    fkey = frame_key(frame)
    seen = set()
    while block is not None and not block.is_global and not block.is_static:
        for sym in block:
            if not (sym.is_variable or sym.is_argument) or sym.name in seen:
                continue
            if sym.name.startswith("__"):  # biến do trình biên dịch sinh (__for_range...)
                continue
            # chỉ hiện biến đã được khai báo tới dòng hiện tại
            if sym.line and cur_line and sym.line > cur_line and not sym.is_argument:
                continue
            born = (fkey, block.start, sym.name)
            if not sym.is_argument and born not in _BORN:
                if sym.line == cur_line:
                    continue
                _BORN.add(born)
            seen.add(sym.name)
            v, meta = to_json(sym.value(frame))
            out[sym.name] = {"type": clip(sym.type), "value": v, **meta,
                             "arg": bool(sym.is_argument)}
        if block.function is not None:
            break
        block = block.superblock
    return out


_GLOBAL_SYMS = None


def global_syms(frame):
    global _GLOBAL_SYMS
    if _GLOBAL_SYMS is None:
        _GLOBAL_SYMS = []
        b = frame.block()
        for blk in (b.global_block, b.static_block):
            for sym in blk:
                if sym.is_variable and is_user_file(sym.symtab) and not sym.name.startswith(("std::", "__")):
                    _GLOBAL_SYMS.append(sym)
    return _GLOBAL_SYMS


def stdout_size():
    try:
        return os.path.getsize(STDOUT_FILE)
    except OSError:
        return 0


def read_stdout():
    try:
        with open(STDOUT_FILE, "rb") as f:
            data = f.read(MAX_STDOUT + 1)
    except OSError:
        return "", False
    return data[:MAX_STDOUT].decode("utf-8", errors="replace"), len(data) > MAX_STDOUT


def user_frames():
    """Tối đa MAX_FRAMES frame trong cùng thuộc file người dùng, ngoài -> trong.

    Không duyệt cả stack: đệ quy sâu (DFS 10^5 tầng) sẽ làm mỗi bước chậm theo độ sâu.
    Độ sâu thật do DepthTracker đếm. Trả thêm cờ "còn frame người dùng bên ngoài"."""
    frames = []
    f = gdb.newest_frame()
    walked = 0
    while f is not None and walked < FRAME_WALK:
        walked += 1
        if is_user_file(f.find_sal().symtab):
            if len(frames) == MAX_FRAMES:
                return list(reversed(frames)), True
            frames.append(f)
        f = f.older()
    return list(reversed(frames)), False


class DepthTracker:
    """Đếm số frame người dùng đang sống bằng giá trị rbp của frame tại mỗi lần dừng.

    Stack mọc xuống: frame sâu hơn có rbp nhỏ hơn. Mọi lần vào hàm của người dùng đều dừng
    ở breakpoint đầu thân hàm, nên khi dừng ở frame có rbp = R: các frame đã biết có rbp < R
    đã trả về (bỏ đi), rồi nếu R chưa có thì đây là frame mới (thêm vào). O(1) mỗi bước."""

    def __init__(self):
        self.rbps = []

    def update(self, rbp):
        while self.rbps and self.rbps[-1] < rbp:
            self.rbps.pop()
        if not self.rbps or self.rbps[-1] != rbp:
            self.rbps.append(rbp)
        return len(self.rbps)


DEPTH = DepthTracker()


def frame_rbp(frame):
    try:
        return int(frame.read_register("rbp"))
    except Exception:
        return 0


def snapshot(step_no, prev_flat):
    frames, stack_truncated = user_frames()
    if not frames:
        return None, prev_flat
    inner = frames[-1]
    forget_dead_frames({frame_key(f) for f in frames})
    depth = max(DEPTH.update(frame_rbp(inner)), len(frames))
    stack = []
    n = len(frames)
    for i, f in enumerate(frames):
        entry = {"func": clip(f.name() or "?"), "line": f.find_sal().line}
        if i == 0 or i >= n - LOCALS_FRAMES:
            entry["locals"] = frame_vars(f)
        else:
            entry["locals"] = {}
            entry["locals_elided"] = True
        stack.append(entry)
    globs = {}
    for sym in global_syms(inner):
        v, meta = to_json(sym.value(), zero_trim=True)
        globs[sym.name] = {"type": clip(sym.type), "value": v, **meta}
    # So sánh theo độ sâu tuyệt đối của frame: khi stack bị cắt còn MAX_FRAMES frame trong cùng,
    # chỉ số i dịch đi mỗi lần gọi đệ quy, so theo i thì mọi frame đều bị coi là "vừa đổi".
    # changed vẫn ghi theo chỉ số i trong stack của bước này (định dạng trace v1).
    # Frame ngoài vừa lọt vào cửa sổ 40 frame (không có ở bước trước) cũng không tính là đổi.
    flat = {}
    out_key = {}
    fresh_ok = set()
    base = depth - n
    for i, fr in enumerate(stack):
        for k, v in fr["locals"].items():
            key = f"{base + i}:{fr['func']}:{k}"
            flat[key] = json.dumps(v["value"], sort_keys=True)
            out_key[key] = f"{i}:{fr['func']}:{k}"
            if i == n - 1 or not stack_truncated:
                fresh_ok.add(key)
    for k, v in globs.items():
        flat[f"g:{k}"] = json.dumps(v["value"], sort_keys=True)
        fresh_ok.add(f"g:{k}")
    changed = [out_key.get(k, k) for k, v in flat.items()
               if (k in prev_flat and prev_flat[k] != v) or (k not in prev_flat and k in fresh_ok)]
    snap = {
        "step": step_no,
        "line": inner.find_sal().line,
        "func": clip(inner.name() or "?"),
        "depth": depth,
        "stack": stack,
        "globals": globs,
        "changed": changed,
        "stdout_len": stdout_size(),
    }
    if stack_truncated:
        snap["stack_truncated"] = True  # stack chỉ giữ MAX_FRAMES frame trong cùng
    return snap, flat


# ------------------------------------------------------------------ điều khiển


class Stops:
    """Ghi lý do dừng gần nhất (breakpoint / tín hiệu) và mã thoát."""

    def __init__(self):
        self.signal = None
        self.exit_code = None
        self.exited = False

    def on_stop(self, event):
        if isinstance(event, gdb.SignalEvent):
            self.signal = event.stop_signal

    def on_exit(self, event):
        self.exited = True
        self.exit_code = getattr(event, "exit_code", None)


SIGNAL_TEXT = {
    "SIGSEGV": "truy cập bộ nhớ không hợp lệ (thường do chỉ số mảng vượt giới hạn hoặc đệ quy quá sâu)",
    "SIGFPE": "lỗi số học (thường do chia cho 0 hoặc lấy dư cho 0)",
    "SIGABRT": "chương trình tự dừng (assert sai, ngoại lệ không được bắt, hoặc lỗi cấp phát)",
    "SIGBUS": "truy cập bộ nhớ không hợp lệ",
    "SIGILL": "lệnh máy không hợp lệ",
    "SIGKILL": "bị dừng do vượt giới hạn tài nguyên",
    "SIGXCPU": "vượt giới hạn thời gian CPU",
    "SIGXFSZ": "in ra hoặc ghi file quá nhiều (vượt giới hạn output)",
}
# Chương trình bị giết bằng tín hiệu không bắt được (SIGKILL), gdb không dừng lại mà chỉ
# báo "đã thoát" không có mã thoát. Trong sandbox, đó thường là OOM killer của cgroup.
KILLED_TEXT = ("Lỗi khi chạy: chương trình bị hệ thống dừng đột ngột (thường do dùng quá "
               "nhiều bộ nhớ)")


def user_pcs(symtab):
    """Địa chỉ trong line table của file người dùng, bỏ địa chỉ đầu hàm (prologue: frame
    chưa dựng xong nên đọc tham số ra rác; gdb `break hàm` cũng bỏ qua phần này)."""
    pcs = set()
    for e in symtab.linetable():
        if not e.line or e.line <= 0:
            continue
        try:
            b = gdb.block_for_pc(e.pc)
        except RuntimeError:
            b = None
        while b is not None and b.function is None:
            b = b.superblock
        if b is not None and b.start == e.pc:
            continue
        pcs.add(e.pc)
    return sorted(pcs)


def frame_key(frame):
    return (frame.name(), frame_rbp(frame))


def main():
    stops = Stops()
    gdb.events.stop.connect(stops.on_stop)
    gdb.events.exited.connect(stops.on_exit)
    gdb.execute("set pagination off")
    gdb.execute("set confirm off")
    gdb.execute("set print pretty off")
    gdb.execute("handle SIGINT stop print nopass", to_string=True)
    gdb.execute("break main", to_string=True)
    gdb.execute(f"run < {CFG['input_file']} > {STDOUT_FILE}", to_string=True)
    # Xoá ngay breakpoint `main`: nó có thể nằm trong thân vòng lặp (vd. `while (true)` mà
    # thân ở dòng sau), và nếu còn thì khi hết số bước chương trình vẫn dừng mỗi vòng thay
    # vì chạy tốc độ thật, nên in vô hạn không kịp chạm giới hạn output trước time limit.
    gdb.execute("delete", to_string=True)

    progress = open(PROGRESS_FILE, "w") if PROGRESS_FILE else None
    steps, prev_flat = [], {}
    trace_bytes = 0
    status, error, stopped_line = "finished", None, None
    last = None  # (frame_key, line, pc) của bước ghi gần nhất

    def record(note=None):
        nonlocal prev_flat, trace_bytes
        snap, prev_flat = snapshot(len(steps), prev_flat)
        if snap is None:
            return None
        if note:
            snap["error"] = note
        steps.append(snap)
        line = json.dumps(snap, ensure_ascii=False)
        trace_bytes += len(line) + 1
        if progress:
            progress.write(line + "\n")
            progress.flush()
        return snap

    frame = gdb.selected_frame()
    symtab = frame.find_sal().symtab
    if not is_user_file(symtab):
        raise gdb.GdbError("main không nằm trong file người dùng")
    bps = [gdb.Breakpoint(f"*{pc:#x}", internal=True) for pc in user_pcs(symtab)]

    pid = gdb.selected_inferior().pid
    done = threading.Event()

    def watchdog():
        if not done.wait(TIME_LIMIT_S):
            try:
                os.kill(pid, signal.SIGINT)
            except OSError:
                pass

    threading.Thread(target=watchdog, daemon=True).start()
    t0 = time.monotonic()

    record()
    last = (frame_key(frame), frame.find_sal().line, frame.pc())
    free_run = False  # đã hết số bước: chạy nốt không ghi
    while True:
        stops.signal = None
        try:
            gdb.execute("continue", to_string=True)
        except gdb.error as e:
            if stops.exited or "not being run" in str(e):
                break
            status, error = "tracer_error", clip(e)
            break
        if stops.exited or gdb.selected_inferior().pid == 0:
            break
        sig = stops.signal
        if sig == "SIGINT":
            status = "timeout"
            frames, _ = user_frames()
            stopped_line = frames[-1].find_sal().line if frames else None
            where = f" (đang ở dòng {stopped_line})" if stopped_line else ""
            error = (f"Chương trình chạy quá {TIME_LIMIT_S:g} giây{where}: có thể là vòng lặp "
                     f"không dừng hoặc test quá lớn.")
            if not free_run:
                record(error)
            break
        if sig is not None and sig != "SIGTRAP":
            status = "runtime_error"
            frames, _ = user_frames()
            stopped_line = frames[-1].find_sal().line if frames else None
            desc = SIGNAL_TEXT.get(sig, "lỗi khi chạy")
            error = f"Lỗi khi chạy: {sig}, {desc}" + (f", tại dòng {stopped_line}" if stopped_line else "")
            if len(steps) < MAX_STEPS + 1:
                record(error)
            break
        if free_run:
            continue
        frame = gdb.selected_frame()
        key, line, pc = frame_key(frame), frame.find_sal().line, frame.pc()
        new_step = last is None or key != last[0] or line != last[1] or pc <= last[2]
        last = (key, line, pc)
        if not new_step:
            continue
        record()
        if len(steps) >= MAX_STEPS or trace_bytes >= MAX_TRACE_BYTES:
            status = "step_limit"
            for b in bps:
                b.delete()
            bps = []
            free_run = True

    done.set()
    if status == "step_limit" and stops.signal == "SIGINT":
        status = "timeout"
    if status in ("finished", "step_limit") and stops.exited and stops.exit_code is None:
        # Thoát mà không có mã thoát = bị tín hiệu giết (vd. SIGKILL khi tràn bộ nhớ). Trước
        # đây trace ghi "finished" nên người dùng thấy "chạy xong" với output rỗng.
        status, error = "runtime_error", KILLED_TEXT
        stopped_line = steps[-1]["line"] if steps else None
    out, out_truncated = read_stdout()
    line_counts = {}
    for s in steps:
        line_counts[str(s["line"])] = line_counts.get(str(s["line"]), 0) + 1
    result = {"version": FORMAT_VERSION, "status": status, "error": error,
              "exit_code": stops.exit_code if stops.exited else None,
              "stopped_line": stopped_line,
              "steps": steps, "stdout": out, "stdout_truncated": out_truncated,
              "line_counts": line_counts,
              "elapsed_s": round(time.monotonic() - t0, 3),
              "limits": {"max_steps": MAX_STEPS, "time_limit_s": TIME_LIMIT_S,
                         "max_elems": MAX_ELEMS, "max_value_chars": MAX_CHARS}}
    tmp = CFG["trace_out"] + ".tmp"
    with open(tmp, "w") as f:
        f.write(json.dumps(result, ensure_ascii=False))  # dumps dùng bộ mã hoá C, nhanh hơn dump
    os.replace(tmp, CFG["trace_out"])
    if progress:
        progress.close()
    try:
        gdb.execute("kill", to_string=True)
    except gdb.error:
        pass


main()
