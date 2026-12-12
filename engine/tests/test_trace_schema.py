"""Đối chiếu bộ kiểm tra viết tay với JSON Schema (thư viện jsonschema) trên trace thật và
trace bị sửa hỏng. Bộ viết tay được dùng ở API vì nhanh hơn ~50 lần; test này giữ hai bộ
nói cùng một điều.

    python3 -m pytest engine/tests/test_trace_schema.py -v
"""
import copy
import json
import os
import shutil
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "engine"))

from cpviz_engine import trace_file  # noqa: E402
from cpviz_engine.schema import load_schema, validate_trace  # noqa: E402

jsonschema = pytest.importorskip("jsonschema")
need_gdb = pytest.mark.skipif(not (shutil.which("g++") and shutil.which("gdb")), reason="cần g++ và gdb")

SAMPLES = os.path.join(ROOT, "samples")


def test_schema_is_valid_draft_2020_12():
    schema = load_schema()
    jsonschema.Draft202012Validator.check_schema(schema)


@pytest.fixture(scope="module")
def traces():
    if not (shutil.which("g++") and shutil.which("gdb")):
        pytest.skip("cần g++ và gdb")
    out = {}
    for name in ("segment_tree", "dijkstra", "dsu_fenwick", "lis_binary_search", "kmp", "lca"):
        src = os.path.join(SAMPLES, name + ".cpp")
        inp = os.path.join(SAMPLES, name + ".in")
        stdin = open(inp).read() if os.path.exists(inp) else ""
        out[name] = (trace_file(src, stdin), open(src).read(), stdin)
    return out


@need_gdb
def test_real_traces_pass_both_validators(traces):
    for name, (t, code, stdin) in traces.items():
        assert validate_trace(t, code, stdin) == [], name
        assert validate_trace(t, code, stdin, use_jsonschema=True) == [], name


def _set(path, value):
    def f(t):
        obj = t
        for p in path[:-1]:
            obj = obj[p]
        obj[path[-1]] = value
    return f


def _first_var(t):
    st = next(s for s in t["steps"] if s["stack"][-1]["locals"])
    return st["stack"][-1]["locals"][next(iter(st["stack"][-1]["locals"]))]


# Mỗi phép sửa phải làm CẢ HAI bộ kiểm tra báo lỗi cấu trúc.
STRUCTURAL = {
    "version sai": _set(["version"], 2),
    "status lạ": _set(["status"], "ok"),
    "trường lạ ở gốc": _set(["html"], "<script>"),
    "steps không phải list": _set(["steps"], {}),
    "bước thiếu line": lambda t: t["steps"][0].pop("line"),
    "line là chuỗi": lambda t: t["steps"][0].__setitem__("line", "3"),
    "line là bool": lambda t: t["steps"][0].__setitem__("line", True),
    "depth âm": lambda t: t["steps"][0].__setitem__("depth", -1),
    "trường lạ trong bước": lambda t: t["steps"][0].__setitem__("onload", "x"),
    "stack quá 40 frame": lambda t: t["steps"][0].__setitem__("stack", t["steps"][0]["stack"] * 41),
    "kind lạ": lambda t: _first_var(t).__setitem__("kind", "html"),
    "chuỗi giá trị quá dài": lambda t: _first_var(t).__setitem__("value", "x" * 5000),
    "list giá trị quá dài": lambda t: _first_var(t).__setitem__("value", [0] * 5000),
    "trường lạ trong biến": lambda t: _first_var(t).__setitem__("innerHTML", "x"),
    "changed không phải chuỗi": lambda t: t["steps"][0].__setitem__("changed", [1]),
    "stdout quá dài": _set(["stdout"], "x" * 70000),
    "line_counts khoá lạ": _set(["line_counts"], {"abc": 1}),
    "exit_code là số thực": _set(["exit_code"], 1.5),
    "quá nhiều bước": lambda t: t.__setitem__("steps", t["steps"] * (3002 // len(t["steps"]) + 1)),
}


@need_gdb
@pytest.mark.parametrize("label", sorted(STRUCTURAL))
def test_corrupted_trace_rejected_by_both(traces, label):
    t = copy.deepcopy(traces["segment_tree"][0])
    STRUCTURAL[label](t)
    t = json.loads(json.dumps(t))  # như khi đọc từ file
    fast = validate_trace(t)
    ref = validate_trace(t, use_jsonschema=True)
    assert fast, f"bộ viết tay bỏ sót: {label}"
    assert ref, f"JSON Schema bỏ sót: {label}"


# Lỗi ngữ nghĩa: schema không diễn tả được, chỉ bộ kiểm tra ngữ nghĩa bắt.
SEMANTIC = {
    "đánh số bước sai": lambda t: t["steps"][1].__setitem__("step", 7),
    "dòng ngoài code": lambda t: t["steps"][0].__setitem__("line", 10_000),
    "stdout_len giảm": lambda t: t["steps"][-1].__setitem__("stdout_len", 0),
}


@need_gdb
@pytest.mark.parametrize("label", sorted(SEMANTIC))
def test_semantic_errors_detected(traces, label):
    t0, code, stdin = traces["segment_tree"]
    t = copy.deepcopy(t0)
    SEMANTIC[label](t)
    assert validate_trace(t, code, stdin), label


@need_gdb
def test_code_mismatch_detected(traces):
    t, code, stdin = traces["kmp"]
    assert validate_trace(t, code + "// khác", stdin) != []
