"""
Chạy BÊN TRONG gdb (gdb -batch -x gdb_tracer.py). Không import trực tiếp.

Bước từng dòng chương trình C++ của người dùng, ghi lại trạng thái
(dòng, call stack, biến cục bộ, biến toàn cục, stdout) sau mỗi bước
và ghi ra file JSON. Cấu hình đọc từ biến môi trường CPVIZ_CONFIG.
"""
import json
import os

import gdb  # type: ignore  # chỉ có khi chạy trong gdb

CFG = json.load(open(os.environ["CPVIZ_CONFIG"]))
SRC = os.path.realpath(CFG["source"])
MAX_STEPS = CFG.get("max_steps", 3000)
MAX_ELEMS = CFG.get("max_elems", 64)
MAX_DEPTH = CFG.get("max_value_depth", 3)
MAX_FRAMES = CFG.get("max_frames", 40)
STDOUT_FILE = CFG["stdout_file"]

SCALAR_CODES = {gdb.TYPE_CODE_INT, gdb.TYPE_CODE_FLT, gdb.TYPE_CODE_BOOL,
                gdb.TYPE_CODE_CHAR, gdb.TYPE_CODE_ENUM}


def is_user_file(symtab):
    if symtab is None:
        return False
    try:
        return os.path.realpath(symtab.fullname()) == SRC
    except Exception:
        return False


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
        return str(val)
    return int(val)


SIZE_RE = __import__("re").compile(r"(?:length|with|of size|size)\s+(\d+)")

_STRUCT_FMT = {(1, True): "b", (1, False): "B", (2, True): "h", (2, False): "H",
               (4, True): "i", (4, False): "I", (8, True): "q", (8, False): "Q"}


def fast_scalar_array(val, elem_t, n, cap, zero_trim):
    """Đọc mảng số nguyên/số thực bằng một lần read_memory (nhanh hơn đọc từng phần tử).
    Với mảng toàn cục: tìm phần 'đã dùng' = tới phần tử khác 0 cuối cùng."""
    import struct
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
    if fmt is None:
        return None
    try:
        addr = int(val.address)
        raw = bytes(gdb.selected_inferior().read_memory(addr, n * size))
    except Exception:
        return None
    used = n
    if zero_trim:
        stripped = len(raw.rstrip(b"\x00"))
        used = (stripped + size - 1) // size
    k = min(used, cap)
    items = list(struct.unpack_from("<" + fmt * k, raw, 0))
    if code == gdb.TYPE_CODE_BOOL:
        items = [bool(x) for x in items]
    return items, used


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

        vis = gdb.default_visualizer(val)
        if vis is not None:
            hint = vis.display_hint() if hasattr(vis, "display_hint") else None
            if hint == "string":
                s = vis.to_string()
                s = s.string() if isinstance(s, gdb.Value) else str(s)
                return s.strip('"'), {"kind": "string"}
            if not hasattr(vis, "children"):
                s = vis.to_string()
                return (str(s) if s is not None else None), {"kind": "opaque"}
            summary = vis.to_string()
            summary = str(summary) if summary is not None else ""
            m = SIZE_RE.search(summary)
            total = int(m.group(1)) if m else None
            if total is not None and total > 10_000_000:
                # container chưa được khởi tạo (đọc rác trong bộ nhớ)
                return "?", {"kind": "uninitialized", "summary": summary[:80]}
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
                    kids.append(child)
            if total is None:
                total = count if count <= len(kids) else None
            if hint == "map":
                pairs = [[kids[i], kids[i + 1]] for i in range(0, len(kids) - 1, 2)]
                size = total if total is not None else len(pairs)
                return pairs, {"kind": "map", "size": size,
                               "truncated": size > len(pairs), "summary": summary}
            kind = "list"
            low = summary.lower()
            for k in ("priority_queue", "queue", "stack", "deque", "set", "vector", "bitset", "list"):
                if k in low or k in str(st):
                    kind = k
                    break
            size = total if total is not None else len(kids)
            return kids, {"kind": kind, "size": size, "truncated": size > len(kids),
                          "summary": summary}

        code = st.code
        if code in SCALAR_CODES:
            return scalar(val), {"kind": "scalar"}
        if code == gdb.TYPE_CODE_ARRAY:
            lo, hi = st.range()
            n = hi - lo + 1
            elem_t = st.target().strip_typedefs()
            if elem_t.code == gdb.TYPE_CODE_CHAR or (elem_t.code == gdb.TYPE_CODE_INT and elem_t.sizeof == 1):
                try:
                    return val.string(length=min(n, 4 * MAX_ELEMS)).split("\x00")[0], {"kind": "string"}
                except Exception:
                    pass
            cap = MAX_ELEMS if depth == 0 else max(8, MAX_ELEMS // 4)
            fast = fast_scalar_array(val, elem_t, n, cap, zero_trim)
            if fast is not None:
                items, used = fast
                return items, {"kind": "array", "size": n, "used": used,
                               "truncated": len(items) < (used if zero_trim else n)}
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
            return (hex(addr) if addr else None), {"kind": "pointer"}
        if code in (gdb.TYPE_CODE_STRUCT, gdb.TYPE_CODE_UNION):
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
        return str(val), {"kind": "other"}
    except Exception as e:  # giá trị chưa khởi tạo / không đọc được
        return "?", {"kind": "error", "error": str(e)[:80]}


def frame_vars(frame):
    out = {}
    try:
        block = frame.block()
    except RuntimeError:
        return out
    seen = set()
    while block is not None and not block.is_global and not block.is_static:
        for sym in block:
            if not (sym.is_variable or sym.is_argument) or sym.name in seen:
                continue
            # chỉ hiện biến đã được khai báo tới dòng hiện tại
            if sym.line and frame.find_sal().line and sym.line > frame.find_sal().line and not sym.is_argument:
                continue
            seen.add(sym.name)
            v, meta = to_json(sym.value(frame))
            out[sym.name] = {"type": str(sym.type), "value": v, **meta,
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


def read_stdout():
    try:
        with open(STDOUT_FILE, "r", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def user_frames():
    frames = []
    f = gdb.newest_frame()
    while f is not None:
        sal = f.find_sal()
        if is_user_file(sal.symtab):
            frames.append(f)
        f = f.older()
    return list(reversed(frames))  # ngoài cùng -> trong cùng


def snapshot(step_no, prev_flat):
    frames = user_frames()
    if not frames:
        return None, prev_flat
    inner = frames[-1]
    stack = []
    for f in frames[-MAX_FRAMES:]:
        stack.append({"func": f.name() or "?", "line": f.find_sal().line,
                      "locals": frame_vars(f)})
    globs = {}
    for sym in global_syms(inner):
        v, meta = to_json(sym.value(), zero_trim=True)
        globs[sym.name] = {"type": str(sym.type), "value": v, **meta}
    # đánh dấu biến thay đổi so với bước trước
    flat = {}
    for i, fr in enumerate(stack):
        for k, v in fr["locals"].items():
            flat[f"{i}:{fr['func']}:{k}"] = json.dumps(v["value"], sort_keys=True)
    for k, v in globs.items():
        flat[f"g:{k}"] = json.dumps(v["value"], sort_keys=True)
    changed = [k for k, v in flat.items() if prev_flat.get(k) != v]
    return {
        "step": step_no,
        "line": inner.find_sal().line,
        "func": inner.name() or "?",
        "depth": len(frames),
        "stack": stack,
        "globals": globs,
        "changed": changed,
        "stdout_len": len(read_stdout()),
    }, flat


LAST_SIGNAL = []


def _on_stop(event):
    if isinstance(event, gdb.SignalEvent) and event.stop_signal not in ("SIGTRAP", "0"):
        LAST_SIGNAL.append(event.stop_signal)


def main():
    gdb.events.stop.connect(_on_stop)
    gdb.execute("set pagination off")
    gdb.execute("set confirm off")
    gdb.execute("set print pretty off")
    # không bước vào thư viện chuẩn / file hệ thống / header được chèn
    for pattern in ("/usr/*", "*/bits/*", CFG.get("preamble", "/nonexistent")):
        try:
            gdb.execute(f"skip -gfi {pattern}", to_string=True)
        except gdb.error:
            pass
    gdb.execute("break main", to_string=True)
    gdb.execute(f"run < {CFG['input_file']} > {STDOUT_FILE}", to_string=True)

    steps = []
    prev_flat = {}
    status = "finished"
    error = None
    for n in range(MAX_STEPS):
        try:
            if gdb.selected_inferior().pid == 0:
                break
            snap, prev_flat = snapshot(len(steps), prev_flat)
            if snap is not None:
                steps.append(snap)
            frame = gdb.newest_frame()
            if not is_user_file(frame.find_sal().symtab):
                # đang ở ngoài code người dùng (vd. sau khi main trả về)
                if user_frames():
                    gdb.execute("finish", to_string=True)
                else:
                    gdb.execute("continue", to_string=True)
                continue
            out = gdb.execute("step", to_string=True)
            if LAST_SIGNAL or "received signal" in out:
                # crash (vd. SIGSEGV, chia cho 0): ghi lại trạng thái tại chỗ lỗi rồi dừng
                status = "runtime_error"
                error = f"Chương trình nhận tín hiệu {LAST_SIGNAL[0] if LAST_SIGNAL else ''} (lỗi khi chạy)"
                snap, prev_flat = snapshot(len(steps), prev_flat)
                if snap is not None:
                    snap["error"] = error
                    steps.append(snap)
                break
        except gdb.error as e:
            msg = str(e)
            if "not being run" in msg or "No stack" in msg:
                break
            if "SIGSEGV" in msg or "signal" in msg.lower():
                status, error = "runtime_error", msg[:200]
                break
            status, error = "gdb_error", msg[:200]
            break
    else:
        status = "step_limit"

    # phát hiện crash (vd. segfault) khi chương trình dừng do tín hiệu
    try:
        if gdb.selected_inferior().pid != 0:
            info = gdb.execute("info program", to_string=True)
            import re as _re
            m = _re.search(r"signal (SIG\w+), ([^.\n]+)", info)
            if m:
                line = steps[-1]["line"] if steps else "?"
                status = "runtime_error"
                error = f"Lỗi khi chạy: {m.group(1)} ({m.group(2)}) tại dòng {line}"
    except gdb.error:
        pass

    result = {"status": status, "error": error, "steps": steps,
              "stdout": read_stdout()}
    with open(CFG["trace_out"], "w") as f:
        json.dump(result, f, ensure_ascii=False)
    try:
        gdb.execute("kill", to_string=True)
    except gdb.error:
        pass


main()
