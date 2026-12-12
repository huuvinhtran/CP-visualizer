"""Tóm tắt trace thành văn bản gọn (bước đánh số từ 1 như trên giao diện) để đưa vào prompt, dưới một trần ký tự.

Giữ đủ để model nói đúng về lần chạy: dòng, hàm, độ sâu, biến vừa đổi kèm giá trị mới. Trace
dài thì giữ đầu, cuối và các bước vào/ra hàm ở giữa, đánh dấu rõ chỗ đã lược.
"""
from __future__ import annotations

import json

VALUE_CHARS = 80
STDOUT_CHARS = 1500


def _fmt_value(v) -> str:
    s = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, separators=(",", ":"))
    return s if len(s) <= VALUE_CHARS else s[:VALUE_CHARS] + "…"


def _lookup(step: dict, ref: str):
    if ref.startswith("g:"):
        name = ref[2:]
        var = (step.get("globals") or {}).get(name)
        return name, var
    parts = ref.split(":", 2)
    if len(parts) != 3:
        return ref, None
    idx, _func, name = parts
    stack = step.get("stack") or []
    try:
        frame = stack[int(idx)]
    except (ValueError, IndexError):
        return name, None
    return name, (frame.get("locals") or {}).get(name)


MAX_CHANGES = 8
GAP_CHARS = 40


def _current_frame_ref(step: dict, ref: str) -> bool:
    """Chỉ giữ biến của frame đang chạy và biến toàn cục. Khi đệ quy, chỉ số frame dịch đi mỗi
    lần gọi nên tracer đánh dấu "đổi" cả biến của các frame ngoài (n=5000, n=4968, ...): đưa
    hết vào prompt vừa tốn token vừa làm model hiểu sai giá trị hiện tại."""
    if ref.startswith("g:"):
        return True
    idx = ref.split(":", 1)[0]
    return idx.isdigit() and int(idx) == len(step.get("stack") or []) - 1


def step_line(step: dict) -> str:
    head = f"#{int(step.get('step', 0)) + 1} L{step.get('line')} {step.get('func')} d{step.get('depth')}"
    changes: list[str] = []
    seen: set[str] = set()
    for ref in step.get("changed") or []:
        if not _current_frame_ref(step, ref):
            continue
        name, var = _lookup(step, ref)
        if name in seen:
            continue
        seen.add(name)
        if len(changes) == MAX_CHANGES:
            changes.append("…")
            break
        if isinstance(var, dict) and "value" in var:
            changes.append(f"{name}={_fmt_value(var['value'])}")
        else:
            changes.append(name)
    if step.get("error"):
        changes.append(f"LỖI: {str(step['error'])[:200]}")
    return head + (" | " + ", ".join(changes) if changes else "")


def _is_boundary(steps: list[dict], i: int) -> bool:
    if i == 0 or i == len(steps) - 1:
        return True
    return steps[i].get("depth") != steps[i - 1].get("depth") or bool(steps[i].get("error"))


def summarize_steps(steps: list[dict], max_chars: int) -> str:
    lines = [step_line(s) for s in steps]
    total = sum(len(x) + 1 for x in lines)
    if total <= max_chars:
        return "\n".join(lines)

    head_budget, tail_budget = int(max_chars * 0.45), int(max_chars * 0.2)
    mid_budget = max_chars - head_budget - tail_budget - 2 * GAP_CHARS
    head, used = [], 0
    for i, x in enumerate(lines):
        if used + len(x) + 1 > head_budget:
            break
        head.append(i)
        used += len(x) + 1
    tail, used = [], 0
    for i in range(len(lines) - 1, -1, -1):
        if i <= (head[-1] if head else -1) or used + len(lines[i]) + 1 > tail_budget:
            break
        tail.append(i)
        used += len(lines[i]) + 1
    tail.reverse()
    lo = head[-1] + 1 if head else 0
    hi = tail[0] if tail else len(lines)
    boundaries = [i for i in range(lo, hi) if _is_boundary(steps, i)]
    mid, used = [], 0
    if boundaries:
        stride = max(1, -(-sum(len(lines[i]) + 1 for i in boundaries) // max(mid_budget, 1)))
        prev_i = lo - 1
        for i in boundaries[::stride]:
            cost = len(lines[i]) + 1 + (GAP_CHARS if i > prev_i + 1 else 0)
            if used + cost > mid_budget:
                break
            mid.append(i)
            used += cost
            prev_i = i

    out: list[str] = []
    prev = -1
    for i in head + mid + tail:
        if i > prev + 1:
            out.append(f"… (lược {i - prev - 1} bước, #{prev + 2}–#{i})")
        out.append(lines[i])
        prev = i
    if prev < len(lines) - 1:
        out.append(f"… (lược {len(lines) - 1 - prev} bước cuối)")
    return "\n".join(out)


def hot_lines(line_counts: dict | None, top: int = 5) -> str:
    if not line_counts:
        return ""
    items = sorted(((int(k), int(v)) for k, v in line_counts.items()), key=lambda kv: -kv[1])[:top]
    return ", ".join(f"L{k}×{v}" for k, v in items)


def run_result(trace: dict | None, meta: dict, status: str | None) -> str:
    t = trace or {}
    rows = [f"trạng thái: {t.get('status') or status}"]
    for key, label in (("exit_code", "mã thoát"), ("stopped_line", "dừng ở dòng"), ("error", "lỗi")):
        v = t.get(key, meta.get(key))
        if v is not None:
            rows.append(f"{label}: {str(v)[:2000]}")
    if trace is not None:
        rows.append(f"số bước ghi được: {len(t.get('steps') or [])} (tối đa {(t.get('limits') or {}).get('max_steps', '?')})")
        hl = hot_lines(t.get("line_counts"))
        if hl:
            rows.append(f"dòng chạy nhiều nhất: {hl}")
    out = t.get("stdout", meta.get("program_stdout"))
    if out:
        cut = out[:STDOUT_CHARS]
        rows.append("stdout:\n" + cut + ("\n… (cắt bớt)" if len(out) > STDOUT_CHARS else ""))
    return "\n".join(rows)
