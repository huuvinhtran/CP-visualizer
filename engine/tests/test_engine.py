"""Test engine: tracer trên các ca khó của code CP + kiểm tra trace theo schema v1.

    python3 -m pytest engine/tests -v        (cần g++ và gdb)

Chạy ngoài sandbox, chỉ với code trong repo.
"""
import os
import shutil
import sys
import time

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "engine"))

from cpviz_engine import detect, trace, trace_file  # noqa: E402
from cpviz_engine.preprocess import prepare  # noqa: E402
from cpviz_engine.schema import validate_trace  # noqa: E402

pytestmark = pytest.mark.skipif(not (shutil.which("g++") and shutil.which("gdb")),
                                reason="cần g++ và gdb")

CASES = os.path.join(HERE, "cases")
SAMPLES = os.path.join(ROOT, "samples")


def run_case(name, stdin="", **kw):
    path = os.path.join(CASES, name)
    t0 = time.monotonic()
    t = trace_file(path, stdin, **kw)
    wall = time.monotonic() - t0
    errs = validate_trace(t, code=open(path).read(), stdin=stdin)
    assert errs == [], errs
    return t, wall


def test_one_line_loop_is_fast():
    # 10^6 vòng trên một dòng: bản single-step cũ mất hàng phút
    t, wall = run_case("one_line_loop.cpp")
    assert t["status"] == "finished"
    assert t["stdout"] == "499999500000\n"
    assert t["exit_code"] == 0
    assert wall < 8


def test_big_global_arrays_are_fast():
    # sàng + giai thừa 10^6 kiểu CP; mảng 8 MB không được đọc toàn bộ ở mỗi bước
    t, wall = run_case("big_globals.cpp", max_steps=500)
    assert t["status"] == "step_limit"           # hết bước ghi, rồi chạy nốt
    assert t["stdout"] == "3628800 1\n"          # vẫn có đủ output
    fact = t["steps"][-1]["globals"]["fact"]
    assert fact["size"] == 1000005 and fact["truncated"] is True
    assert len(fact["value"]) == 64
    assert wall < 10


@pytest.mark.parametrize("name,line", [("infinite_loop.cpp", None), ("infinite_one_line.cpp", 2)])
def test_infinite_loop_gives_partial_trace(name, line):
    t, wall = run_case(name, time_limit_s=3)
    assert t["status"] == "timeout"
    assert t["steps"], "phải còn trace một phần"
    assert "3 giây" in t["error"]
    if line:
        assert t["stopped_line"] == line
    else:
        assert t["stopped_line"] in (4, 5)
    assert wall < 3 + 6


def test_runtime_error_points_at_line():
    t, _ = run_case("div_zero.cpp", "7\n")
    assert t["status"] == "runtime_error"
    assert "SIGFPE" in t["error"] and "dòng 8" in t["error"]
    assert t["stopped_line"] == 8
    assert t["steps"][-1]["line"] == 8 and "error" in t["steps"][-1]


def test_themis_style_freopen_and_pragma():
    t, _ = run_case("themis_style.cpp", "3\n10 20 30\n")
    assert t["status"] == "finished"
    assert t["stdout"] == "60\n"
    assert len(t["notes"]) == 2
    # biến đọc được dù code có #pragma GCC optimize("O3")
    last_s = [s for s in t["steps"] if "s" in s["stack"][-1]["locals"]][-1]
    assert last_s["stack"][-1]["locals"]["s"]["value"] == 60


def test_recursion_depth_and_adjacency_list():
    t, _ = run_case("deep_dfs.cpp")
    assert t["status"] == "finished" and t["stdout"] == "59\n"
    deepest = max(t["steps"], key=lambda s: s["depth"])
    assert deepest["depth"] == 61                     # main + dfs(1..60)
    assert len(deepest["stack"]) == 40 and deepest.get("stack_truncated")
    assert deepest["stack"][1]["locals_elided"] is True   # chỉ đọc biến frame trong cùng (+ ngoài cùng)
    g = deepest["globals"]["g"]
    assert g["value"][:4] == [[], [2], [1, 3], [2, 4]]  # vector<int> g[N] đọc thẳng bộ nhớ
    assert not any(k.startswith("__") for k in deepest["stack"][-1]["locals"])


def test_killed_by_signal_is_runtime_error():
    # SIGKILL (vd. OOM killer của sandbox) không làm gdb dừng lại, chỉ báo "đã thoát" không có
    # mã thoát. Trước đây trace ghi "finished" nên người dùng thấy "chạy xong" với output rỗng.
    t, _ = run_case("killed_by_signal.cpp")
    assert t["status"] == "runtime_error" and t["exit_code"] is None
    assert "dừng đột ngột" in t["error"]
    assert t["stopped_line"] == 7 and t["stdout"] == ""


def test_free_run_is_fast_when_main_starts_in_a_loop():
    # `break main` rơi vào thân vòng lặp `while (true)`; breakpoint đó từng còn sót sau khi
    # hết số bước nên 3·10^6 vòng còn lại vẫn dừng từng vòng và chạy quá time limit.
    t, wall = run_case("loop_at_main_start.cpp", max_steps=100, time_limit_s=8)
    assert t["status"] == "step_limit", t["status"]
    assert t["stdout"] == "3000000\n"
    assert wall < 6


def test_nonzero_exit_code():
    t, _ = run_case("exit_code.cpp")
    assert t["status"] == "finished" and t["exit_code"] == 3 and t["stdout"] == "hi\n"


def test_compile_error_hides_temp_path():
    t = trace("int main() { return x; }\n")
    assert t["status"] == "compile_error"
    assert "main.cpp:1" in t["error"] and "/tmp/" not in t["error"]
    assert validate_trace(t) == []


def test_api_trace_and_detect_on_string():
    code = open(os.path.join(SAMPLES, "segment_tree.cpp")).read()
    stdin = open(os.path.join(SAMPLES, "segment_tree.in")).read()
    t = trace(code, stdin)
    assert t["status"] == "finished" and t["stdout"] == "6\n14\n"
    assert validate_trace(t, code=code, stdin=stdin) == []
    assert "segment_tree" in {x["id"] for x in detect(code)["techniques"] if x["primary"]}


def test_prepare_keeps_line_numbers():
    code = '#pragma GCC optimize("O3")\nint main(){ std::freopen("a","r",stdin); }\n'
    out, notes = prepare(code)
    assert out.count("\n") == code.count("\n")
    assert "std::freopen" not in out and out.startswith("// cpviz")
    assert len(notes) == 2


def test_large_integers_are_strings():
    # JSON.parse ở trình duyệt làm tròn số > 2^53 - 1: các số này phải ghi dạng chuỗi
    t, _ = run_case("big_ints.cpp")
    assert t["status"] == "finished" and t["stdout"] == "7 5 7 42 1\n"
    loc = t["steps"][-1]["stack"][-1]["locals"]
    assert loc["x"]["value"] == "1000000000000000007"
    assert loc["h"]["value"] == "18446744073709551615"
    assert loc["v"]["value"] == ["9007199254740993", 7]
    assert loc["small"]["value"] == 5
    assert t["steps"][-1]["globals"]["big"]["value"] == ["1000000000000000001", "-9007199254740993", 42]


def test_int128_values_are_read():
    t, _ = run_case("int128.cpp")
    assert t["status"] == "finished"
    loc = t["steps"][-1]["stack"][-1]["locals"]
    assert loc["x"]["value"] == str(2 ** 100)
    assert loc["neg"]["value"] == str(-(2 ** 100))
    assert loc["v"]["value"] == [1, str(2 ** 70)]
    assert loc["ld"]["value"] == 2.5
    assert t["steps"][-1]["globals"]["uu"]["value"] == 5


def test_bitset_keeps_positions_and_std_array_is_an_array():
    t, _ = run_case("std_bitset_array.cpp")
    assert t["stdout"] == "10000101 3 9 1\n"
    last = t["steps"][-1]
    loc = last["stack"][-1]["locals"]
    assert loc["bs"]["value"] == [1, 0, 1, 0, 0, 0, 0, 1] and loc["bs"]["kind"] == "bitset"
    assert loc["m"]["value"] == [[1, 2], [3, 4]] and loc["m"]["kind"] == "array"
    assert last["globals"]["g"]["value"] == [9, 8, 7, 6]
    big = last["globals"]["big"]
    assert big["size"] == 100000 and big["truncated"] and big["value"][3] == 1


def test_deep_recursion_only_marks_frames_that_changed():
    # stack bị cắt còn 40 frame: biến của frame ngoài không đổi thì không được đánh dấu "vừa đổi"
    t, _ = run_case("deep_dfs.cpp")
    deep = [s for s in t["steps"] if s.get("stack_truncated") and s["func"] == "dfs"]
    assert deep
    for s in deep:
        inner = len(s["stack"]) - 1
        assert all(int(ref.split(":")[0]) >= inner - 1 for ref in s["changed"] if not ref.startswith("g:")), s["changed"]


def test_variable_is_hidden_until_its_declaration_line_ran():
    t, _ = run_case("decl_line.cpp")
    assert t["stdout"] == "5 20\n"
    steps = t["steps"]
    main_at = lambda ln: [s["stack"][-1]["locals"] for s in steps if s["stack"][-1]["func"].startswith("main") and s["line"] == ln]
    for_header = main_at(9)
    assert "i" not in for_header[0]
    assert [loc["i"]["value"] for loc in for_header[1:]] == [0, 1, 2]
    assert "t" not in main_at(10)[0]
    assert "x" not in main_at(13)[0] and "y" not in main_at(14)[0]
    f_first = [s["stack"][-1]["locals"] for s in steps if s["stack"][-1]["func"].startswith("f") and s["line"] == 4]
    assert len(f_first) == 2 and all("r" not in loc and loc["a"]["arg"] for loc in f_first)


def test_char_array_is_a_string_even_with_garbage_after_nul():
    t, _ = run_case("char_array.cpp")
    loc = t["steps"][-1]["stack"][-1]["locals"]
    assert loc["buf"] == {**loc["buf"], "value": "xyz", "kind": "string"}
    assert loc["word"]["value"] == "hé"
    assert loc["bytes"]["value"] == [1, 200, 3] and loc["bytes"]["kind"] == "array"


def test_pointer_variable_shows_what_it_points_to():
    t, _ = run_case("pointer_target.cpp")
    assert t["stdout"] == "28hi1\n"
    loc = t["steps"][-1]["stack"][-1]["locals"]
    assert loc["p"]["kind"] == "pointer" and loc["p"]["target"] == 8
    head = loc["head"]["target"]
    assert head["val"] == 2 and isinstance(head["next"], str) and head["next"].startswith("0x")
    assert loc["msg"]["target"] == "hi"
    assert loc["list"]["value"][1] is None and "target" not in loc["list"]


def test_abort_error_names_the_exception_or_failed_assert():
    t, _ = run_case("abort_reason.cpp")
    assert t["status"] == "runtime_error"
    assert "std::out_of_range" in t["error"] and "(which is 3)" in t["error"] and "dòng 6" in t["error"]
    assert t["steps"][-1]["error"] == t["error"]
    t, _ = run_case("assert_reason.cpp")
    assert "assert sai: n % 2 == 0" in t["error"]
