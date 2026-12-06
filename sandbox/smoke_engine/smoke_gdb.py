# Chạy bên trong gdb (gdb -x smoke_gdb.py). Xem smoke_trace.py.
import json
import os

import gdb

OUT = os.environ["SMOKE_OUT"]
SRC = os.path.basename(os.environ["SMOKE_SRC"])
INPUT = os.environ["SMOKE_INPUT"]
MAX_STEPS = int(os.environ["SMOKE_MAX"])
PROG_OUT = os.path.join(os.path.dirname(OUT), "program_stdout.txt")

steps, status, message = [], "ok", None


def snapshot():
    frame = gdb.selected_frame()
    sal = frame.find_sal()
    if sal.symtab is None or os.path.basename(sal.symtab.filename) != SRC:
        return None
    local_vars = {}
    try:
        block = frame.block()
        while block is not None and block.function is None:
            for sym in block:
                if sym.is_variable or sym.is_argument:
                    local_vars.setdefault(sym.name, str(sym.value(frame))[:200])
            block = block.superblock
        if block is not None:
            for sym in block:
                if sym.is_variable or sym.is_argument:
                    local_vars.setdefault(sym.name, str(sym.value(frame))[:200])
    except (gdb.error, RuntimeError):
        pass
    return {"line": sal.line, "func": frame.name(), "locals": local_vars}


try:
    gdb.execute("set pagination off")
    gdb.execute("set confirm off")
    gdb.execute("break main", to_string=True)
    gdb.execute(f"run < {INPUT} > {PROG_OUT}", to_string=True)
    while True:
        if gdb.selected_inferior().pid == 0:
            break
        snap = snapshot()
        if snap is None:
            break  # đã ra khỏi main
        steps.append(snap)
        if len(steps) >= MAX_STEPS:
            status = "step_limit"
            break
        gdb.execute("next", to_string=True)
except gdb.error as e:
    if "not being run" not in str(e):
        status, message = "tracer_error", str(e)[:500]

with open(OUT, "w") as f:
    json.dump({"version": "smoke-1", "status": status, "message": message, "steps": steps}, f)
if gdb.selected_inferior().pid:
    if status == "ok":
        # Ra khỏi main rồi: cho chương trình chạy nốt để xả bộ đệm stdout.
        gdb.execute("delete", to_string=True)
        try:
            gdb.execute("continue", to_string=True)
        except gdb.error:
            pass
    if gdb.selected_inferior().pid:
        gdb.execute("kill", to_string=True)
