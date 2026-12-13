"""Kiểm tra trace.json (dữ liệu KHÔNG tin cậy, sinh ra trong sandbox) trước khi dùng.

    from cpviz_engine.schema import validate_trace
    errors = validate_trace(trace, code=code_da_gui, stdin=input_da_gui)
    if errors: ...  # từ chối trace, ghi log, báo lỗi hệ thống cho người dùng

Hai lớp kiểm tra:
1. Cấu trúc theo JSON Schema (schema/trace-v1.schema.json): kiểu dữ liệu, trường cho phép,
   giới hạn kích thước. Mặc định dùng bộ kiểm tra viết tay chỉ bằng thư viện chuẩn
   (`_structural_errors`): thư viện `jsonschema` mất ~17 s cho trace 12 MB, bộ viết tay
   dưới 1 s. Bộ viết tay chặt hơn hoặc bằng schema (thêm giới hạn độ sâu lồng 32);
   tests/test_trace_schema.py đối chiếu hai bộ trên trace thật và trace bị sửa hỏng.
   `use_jsonschema=True` để dùng thư viện `jsonschema` làm chuẩn đối chiếu.
2. Kiểm tra ngữ nghĩa không diễn tả được bằng schema: số thứ tự bước liên tục, số dòng
   nằm trong code, stdout_len không giảm, và (nếu truyền vào) code/input trong trace
   phải đúng là cái API đã gửi đi. API nên dùng bản code/input của chính nó, không dùng
   bản trong trace.

Hiển thị: frontend chỉ được đưa giá trị trong trace vào DOM bằng textContent.
"""
from __future__ import annotations

import json
import os

SCHEMA_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema", "trace-v1.schema.json")
MAX_ERRORS = 20

_validator = None


def load_schema() -> dict:
    with open(SCHEMA_PATH, encoding="utf-8") as f:
        return json.load(f)


def _get_validator():
    global _validator
    if _validator is None:
        try:
            import jsonschema
        except ImportError as e:  # pragma: no cover
            raise RuntimeError("Cần cài `jsonschema` để kiểm tra trace (pip install jsonschema)") from e
        schema = load_schema()
        cls = jsonschema.validators.validator_for(schema)
        cls.check_schema(schema)
        _validator = cls(schema)
    return _validator


def _semantic_errors(trace: dict, code: str | None, stdin: str | None) -> list[str]:
    errs = []
    if code is not None and "code" in trace and trace["code"] != code:
        errs.append("code trong trace khác code đã gửi")
    if stdin is not None and "input" in trace and trace["input"] != stdin:
        errs.append("input trong trace khác input đã gửi")
    src = code if code is not None else trace.get("code")
    n_lines = src.count("\n") + 1 if isinstance(src, str) else None
    prev_out = 0
    for i, s in enumerate(trace.get("steps", [])):
        if s.get("step") != i:
            errs.append(f"steps[{i}].step = {s.get('step')} (mong đợi {i})")
        lines = [s.get("line")] + [fr.get("line") for fr in s.get("stack", [])]
        if n_lines is not None and any(isinstance(x, int) and x > n_lines for x in lines):
            errs.append(f"steps[{i}] trỏ tới dòng ngoài code ({n_lines} dòng)")
        if isinstance(s.get("stdout_len"), int):
            if s["stdout_len"] < prev_out:
                errs.append(f"steps[{i}].stdout_len giảm")
            prev_out = s["stdout_len"]
        if s.get("stack") and s["stack"][-1].get("line") != s.get("line"):
            errs.append(f"steps[{i}].line khác dòng của frame trong cùng")
        if len(errs) >= MAX_ERRORS:
            break
    if n_lines is not None and isinstance(trace.get("stopped_line"), int) and trace["stopped_line"] > n_lines:
        errs.append("stopped_line nằm ngoài code")
    return errs


# ------------------------------------------------------------ bộ kiểm tra viết tay

_STATUS = {"finished", "step_limit", "timeout", "runtime_error", "compile_error", "tracer_error"}
_KINDS = {"scalar", "string", "array", "vector", "deque", "set", "list", "queue", "stack",
          "priority_queue", "bitset", "map", "struct", "pointer", "opaque", "other",
          "uninitialized", "error"}
_TOP_KEYS = {"version", "source_path", "code", "input", "status", "error", "exit_code",
             "stopped_line", "stdout", "stdout_truncated", "notes", "line_counts", "elapsed_s",
             "limits", "steps"}
_STEP_KEYS = {"step", "line", "func", "depth", "stack", "stack_truncated", "globals", "changed",
              "stdout_len", "error"}
_STEP_REQ = {"step", "line", "func", "depth", "stack", "globals", "changed", "stdout_len"}
_FRAME_KEYS = {"func", "line", "locals", "locals_elided"}
_VAR_KEYS = {"type", "value", "kind", "size", "used", "truncated", "summary", "arg", "error", "target"}
_LIMIT_KEYS = {"max_steps", "time_limit_s", "max_elems", "max_value_chars"}
NAME_MAX = 201
MAX_VALUE_NESTING = 32


def _is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)


def _is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _is_str(x, n):
    return isinstance(x, str) and len(x) <= n


class _Errors(list):
    def add(self, path, msg):
        if len(self) < MAX_ERRORS:
            self.append(f"{path}: {msg}")


def _check_value(v, path, errs):
    stack = [(v, path, 0)]
    while stack and len(errs) < MAX_ERRORS:
        x, p, d = stack.pop()
        if x is None or isinstance(x, (bool, int, float)):
            continue
        if isinstance(x, str):
            if len(x) > NAME_MAX:
                errs.add(p, "chuỗi quá dài")
            continue
        if d >= MAX_VALUE_NESTING:
            errs.add(p, "giá trị lồng quá sâu")
            continue
        if isinstance(x, list):
            if len(x) > 4096:
                errs.add(p, "list quá dài")
                continue
            stack.extend((y, f"{p}/{i}", d + 1) for i, y in enumerate(x))
        elif isinstance(x, dict):
            if len(x) > 200:
                errs.add(p, "object quá nhiều trường")
                continue
            for k, y in x.items():
                if len(k) > NAME_MAX:
                    errs.add(p, "tên trường quá dài")
                stack.append((y, f"{p}/{k[:40]}", d + 1))
        else:
            errs.add(p, "kiểu giá trị không hợp lệ")


def _check_variables(obj, path, errs):
    if not isinstance(obj, dict):
        errs.add(path, "phải là object")
        return
    if len(obj) > 500:
        errs.add(path, "quá nhiều biến")
        return
    for name, var in obj.items():
        vp = f"{path}/{name[:40]}"
        if len(name) > NAME_MAX:
            errs.add(vp, "tên biến quá dài")
        if not isinstance(var, dict):
            errs.add(vp, "phải là object")
            continue
        if not var.keys() <= _VAR_KEYS:
            errs.add(vp, f"trường lạ {sorted(var.keys() - _VAR_KEYS)[:3]}")
        if not {"type", "value", "kind"} <= var.keys():
            errs.add(vp, "thiếu type/value/kind")
            continue
        if not _is_str(var["type"], NAME_MAX):
            errs.add(vp + "/type", "sai kiểu")
        if var["kind"] not in _KINDS:
            errs.add(vp + "/kind", "kind không hợp lệ")
        for k in ("size", "used"):
            if k in var and not (_is_int(var[k]) and var[k] >= 0):
                errs.add(f"{vp}/{k}", "phải là số nguyên >= 0")
        for k in ("truncated", "arg"):
            if k in var and not isinstance(var[k], bool):
                errs.add(f"{vp}/{k}", "phải là bool")
        if "summary" in var and not _is_str(var["summary"], NAME_MAX):
            errs.add(vp + "/summary", "sai kiểu")
        if "error" in var and not _is_str(var["error"], NAME_MAX):
            errs.add(vp + "/error", "sai kiểu")
        _check_value(var["value"], vp + "/value", errs)
        if "target" in var:
            _check_value(var["target"], vp + "/target", errs)


def _check_step(st, path, errs):
    if not isinstance(st, dict):
        errs.add(path, "phải là object")
        return
    if not st.keys() <= _STEP_KEYS:
        errs.add(path, f"trường lạ {sorted(st.keys() - _STEP_KEYS)[:3]}")
    if not _STEP_REQ <= st.keys():
        errs.add(path, f"thiếu {sorted(_STEP_REQ - st.keys())}")
        return
    for k, lo in (("step", 0), ("line", 1), ("depth", 0), ("stdout_len", 0)):
        if not (_is_int(st[k]) and st[k] >= lo):
            errs.add(f"{path}/{k}", f"phải là số nguyên >= {lo}")
    if not _is_str(st["func"], NAME_MAX):
        errs.add(path + "/func", "sai kiểu")
    if "stack_truncated" in st and not isinstance(st["stack_truncated"], bool):
        errs.add(path + "/stack_truncated", "phải là bool")
    if "error" in st and not _is_str(st["error"], 1024):
        errs.add(path + "/error", "sai kiểu")
    ch = st["changed"]
    if not (isinstance(ch, list) and len(ch) <= 2000 and all(_is_str(c, 512) for c in ch)):
        errs.add(path + "/changed", "phải là list chuỗi ngắn")
    stack = st["stack"]
    if not (isinstance(stack, list) and len(stack) <= 40):
        errs.add(path + "/stack", "phải là list tối đa 40 frame")
        return
    for i, fr in enumerate(stack):
        fp = f"{path}/stack/{i}"
        if not isinstance(fr, dict) or not fr.keys() <= _FRAME_KEYS or \
                not {"func", "line", "locals"} <= fr.keys():
            errs.add(fp, "frame sai cấu trúc")
            continue
        if not _is_str(fr["func"], NAME_MAX):
            errs.add(fp + "/func", "sai kiểu")
        if fr["line"] is not None and not _is_int(fr["line"]):
            errs.add(fp + "/line", "sai kiểu")
        if "locals_elided" in fr and not isinstance(fr["locals_elided"], bool):
            errs.add(fp + "/locals_elided", "phải là bool")
        _check_variables(fr["locals"], fp + "/locals", errs)
    _check_variables(st["globals"], path + "/globals", errs)


def _structural_errors(t) -> list[str]:
    errs = _Errors()
    if not t.keys() <= _TOP_KEYS:
        errs.add("(gốc)", f"trường lạ {sorted(t.keys() - _TOP_KEYS)[:3]}")
    for k in ("version", "status", "steps"):
        if k not in t:
            errs.add("(gốc)", f"thiếu {k}")
    if errs:
        return errs
    if t["version"] != 1 or not _is_int(t["version"]):
        errs.add("version", "phải là 1")
    if t["status"] not in _STATUS:
        errs.add("status", "không hợp lệ")
    for k, n in (("source_path", 255), ("code", 65536), ("input", 65536), ("stdout", 65536)):
        if k in t and not _is_str(t[k], n):
            errs.add(k, f"phải là chuỗi tối đa {n} ký tự")
    if "error" in t and t["error"] is not None and not _is_str(t["error"], 4096):
        errs.add("error", "sai kiểu")
    if "exit_code" in t and t["exit_code"] is not None and not _is_int(t["exit_code"]):
        errs.add("exit_code", "sai kiểu")
    if "stopped_line" in t and t["stopped_line"] is not None and \
            not (_is_int(t["stopped_line"]) and t["stopped_line"] >= 1):
        errs.add("stopped_line", "sai kiểu")
    if "stdout_truncated" in t and not isinstance(t["stdout_truncated"], bool):
        errs.add("stdout_truncated", "phải là bool")
    if "elapsed_s" in t and not (_is_num(t["elapsed_s"]) and t["elapsed_s"] >= 0):
        errs.add("elapsed_s", "sai kiểu")
    if "notes" in t and not (isinstance(t["notes"], list) and len(t["notes"]) <= 10
                             and all(_is_str(x, 500) for x in t["notes"])):
        errs.add("notes", "sai kiểu")
    if "line_counts" in t:
        lc = t["line_counts"]
        if not (isinstance(lc, dict) and len(lc) <= 5000 and all(
                k.isdigit() and k.isascii() and k[0] != "0" and len(k) <= 6
                and _is_int(v) and v >= 0 for k, v in lc.items())):
            errs.add("line_counts", "sai kiểu")
    if "limits" in t:
        lim = t["limits"]
        if not isinstance(lim, dict) or not lim.keys() <= _LIMIT_KEYS:
            errs.add("limits", "sai cấu trúc")
        else:
            for k, v in lim.items():
                ok = (_is_num(v) if k == "time_limit_s" else _is_int(v)) and v >= 0
                if not ok:
                    errs.add(f"limits/{k}", "sai kiểu")
    steps = t["steps"]
    if not isinstance(steps, list) or len(steps) > 3001:
        errs.add("steps", "phải là list tối đa 3001 bước")
        return errs
    for i, st in enumerate(steps):
        _check_step(st, f"steps/{i}", errs)
        if len(errs) >= MAX_ERRORS:
            break
    return errs


def _jsonschema_errors(trace) -> list[str]:
    errs = []
    for e in _get_validator().iter_errors(trace):
        path = "/".join(str(p) for p in e.absolute_path) or "(gốc)"
        errs.append(f"{path}: {e.message[:200]}")
        if len(errs) >= MAX_ERRORS:
            break
    return errs


def validate_trace(trace, code: str | None = None, stdin: str | None = None,
                   use_jsonschema: bool = False) -> list[str]:
    """Trả về danh sách lỗi (rỗng = hợp lệ). Không ném ngoại lệ với trace hỏng."""
    if not isinstance(trace, dict):
        return ["trace không phải object JSON"]
    errs = _jsonschema_errors(trace) if use_jsonschema else list(_structural_errors(trace))
    if errs:
        return errs  # sai cấu trúc thì không kiểm tra ngữ nghĩa
    return _semantic_errors(trace, code, stdin)
