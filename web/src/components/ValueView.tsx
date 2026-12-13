// Hiển thị một giá trị trong trace. Mọi chuỗi đi qua text node của React (không dùng innerHTML).
import { useMemo, useRef } from "react";
import type { Json, VarValue } from "../lib/types";
import { fmt, is2D, isRecord, same } from "../lib/trace";
import { useI18n } from "../i18n";
import { changedCells, planSeq } from "../features/motion/planSeq";
import { useRiseOnChange, useSeqMotion } from "../features/motion/hooks";

const SEQ_KINDS = new Set(["array", "vector", "deque", "set", "list", "queue", "stack", "priority_queue", "bitset"]);

export interface Pointer {
  name: string;
  index: number;
}

/** copy: dòng vừa chạy chép một ô sang ô khác của chính biến này (giá trị trượt từ ô nguồn). */
export function ValueView({ v, prev, pointers, copy = false }: { v: VarValue; prev?: Json; pointers?: Pointer[]; copy?: boolean }) {
  const val = v.value;

  if (v.kind === "map" && Array.isArray(val)) return <MapView v={v} val={val} prev={prev} />;

  if (Array.isArray(val) && (v.kind === "array" || v.kind === "vector")) {
    // mảng 2 chiều (dp[i][j]) hoặc lưới ký tự char g[n][m] (mỗi hàng là một chuỗi)
    const charGrid = /^(?:const )?(?:unsigned )?char \[\d+\]\[\d+\]$/.test(v.type) && val.every((r) => typeof r === "string");
    const rows = charGrid ? (val as string[]).map((r) => [...r] as Json[]) : val;
    const prevRows = charGrid && Array.isArray(prev) ? (prev as Json[]).map((r) => (typeof r === "string" ? [...r] : r)) : prev;
    if (is2D(rows)) return <Table2D rows={rows} prev={Array.isArray(prevRows) ? (prevRows as Json[]) : undefined} v={v} cell={cellOf(pointers)} />;
  }

  if (Array.isArray(val) && (SEQ_KINDS.has(v.kind) || v.kind === "other")) {
    const ptrAt = new Map<number, string[]>();
    for (const ptr of pointers ?? [])
      if (ptr.index >= 0 && ptr.index < val.length) ptrAt.set(ptr.index, [...(ptrAt.get(ptr.index) ?? []), ptr.name]);
    const indexed = v.kind === "array" || v.kind === "vector" || v.kind === "deque" || v.kind === "bitset";
    const p = Array.isArray(prev) ? (prev as Json[]) : undefined;
    if (val.length > 0 && val.every(isRecord)) return <RecordTable rows={val} prev={p} v={v} indexed={indexed} ptrAt={ptrAt} />;
    return <SeqView v={v} val={val} prev={p} ptrAt={ptrAt} indexed={indexed} copy={copy} />;
  }

  if (v.kind === "struct" && val && typeof val === "object" && !Array.isArray(val)) return <StructView val={val} prev={prev} />;

  return <Scalar v={v} />;
}

function Scalar({ v }: { v: VarValue }) {
  const { t } = useI18n();
  const val = v.value;
  if (v.kind === "uninitialized" || v.kind === "error" || val === "?")
    return (
      <span className="muted" title={t("value.uninit_hint")}>
        ?
      </span>
    );
  if (v.kind === "pointer") {
    if (val === null) return <span className="muted">nullptr</span>;
    if (v.target === undefined) return <span>{fmt(val)}</span>;
    return (
      <span className="ptrval" title={String(val)}>
        → {typeof v.target === "string" && /\bchar\b/.test(v.type) ? <span className="str">"{v.target}"</span> : <Inline v={v.target} />}
      </span>
    );
  }
  if (v.kind === "string" && typeof val === "string") return <span className="str">"{val}"</span>;
  if (v.kind === "scalar" && typeof val === "string" && /\bchar\b/.test(v.type) && [...val].length === 1) return <span className="str">'{val}'</span>;
  return <span>{fmt(val)}</span>;
}

function SeqView({ v, val, prev, ptrAt, indexed, copy }: { v: VarValue; val: Json[]; prev?: Json[]; ptrAt: Map<number, string[]>; indexed: boolean; copy: boolean }) {
  const { t } = useI18n();
  const box = useRef<HTMLSpanElement>(null);
  useSeqMotion(box, val, copy, v.kind);
  const chg = useMemo(() => (prev === undefined ? new Set<number>() : changedCells(planSeq(prev, val), v.kind)), [prev, val, v.kind]);
  // stack in từ đáy lên đỉnh, priority_queue in theo mảng heap (phần tử đầu là top): đánh dấu
  // phần tử mà top()/front() trả về để người học không đoán nhầm đầu nào.
  const endIdx = v.kind === "stack" ? (v.truncated ? -1 : val.length - 1) : v.kind === "queue" || v.kind === "priority_queue" ? 0 : -1;
  const endLabel = v.kind === "queue" ? t("value.front") : t("value.top");
  return (
    <span className="arr" ref={box}>
      {val.map((x, i) => {
        const ptr = ptrAt.get(i);
        return (
          <span key={i} className={"cell" + (chg.has(i) ? " chg" : "") + (ptr ? " hl" : "")}>
            {indexed && <i>{i}</i>}
            {i === endIdx && <i className="end">{endLabel}</i>}
            <Inline v={x} />
            {ptr && (
              <b className="ptr">
                {ptr.map((n) => (
                  <span key={n} data-ptr={n}>
                    ↑{n}
                  </span>
                ))}
              </b>
            )}
          </span>
        );
      })}
      {!val.length && <span className="note">{v.kind === "array" && v.size ? t("value.all_zero", { size: v.size }) : t("value.empty")}</span>}
      {val.length > 0 && <More v={v} shown={val.length} />}
    </span>
  );
}

function MapView({ v, val, prev }: { v: VarValue; val: Json[]; prev?: Json }) {
  const { t } = useI18n();
  const box = useRef<HTMLSpanElement>(null);
  useRiseOnChange(box);
  return (
    <span className="arr" ref={box}>
      {val.map((pair, i) => {
        const [k, x] = Array.isArray(pair) ? pair : [i, pair];
        const old = Array.isArray(prev) ? (prev as Json[]).find((p) => Array.isArray(p) && same(p[0], k)) : undefined;
        const chg = prev !== undefined && (!old || !same((old as Json[])[1], x));
        return (
          <span key={i} className={"cell" + (chg ? " chg" : "")} data-cell={JSON.stringify(k)}>
            <i>{fmt(k)}</i>
            <Inline v={x} />
          </span>
        );
      })}
      {!val.length && <span className="note">{t("value.empty")}</span>}
      <More v={v} shown={val.length} />
    </span>
  );
}

function StructView({ val, prev }: { val: { [k: string]: Json }; prev?: Json }) {
  const box = useRef<HTMLSpanElement>(null);
  useRiseOnChange(box);
  return (
    <span className="arr" ref={box}>
      {Object.entries(val).map(([k, x]) => (
        <span key={k} className={"cell" + (isRecord(prev) && !same(prev[k], x) ? " chg" : "")} data-cell={k}>
          <i>{k}</i>
          <Inline v={x} />
        </span>
      ))}
    </span>
  );
}

function Inline({ v }: { v: Json }) {
  const nested = Array.isArray(v) || isRecord(v);
  return <span className={nested ? "cv nested" : "cv"}>{fmt(v)}</span>;
}

const MAX_RECORD_COLS = 8;

/** vector<Edge>, mảng struct: mỗi phần tử một hàng, mỗi trường một cột (dễ đọc hơn {u: 1, v: 2} xếp ngang). */
function RecordTable({ rows, prev, v, indexed, ptrAt }: { rows: { [k: string]: Json }[]; prev?: Json[]; v: VarValue; indexed: boolean; ptrAt: Map<number, string[]> }) {
  const box = useRef<HTMLDivElement>(null);
  useRiseOnChange(box);
  const cols: string[] = [];
  for (const r of rows) for (const k of Object.keys(r)) if (!cols.includes(k) && cols.length < MAX_RECORD_COLS) cols.push(k);
  return (
    <div className="table2d-wrap" ref={box}>
      <table className="table2d records">
        <thead>
          <tr>
            <th />
            {cols.map((c) => (
              <th key={c}>{c}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => {
            const pr = prev?.[i];
            const ptr = ptrAt.get(i);
            return (
              <tr key={i} className={ptr ? "hl" : undefined}>
                <th>
                  {indexed ? i : ""}
                  {ptr && <b className="ptr"> ↑{ptr.join(" ↑")}</b>}
                </th>
                {cols.map((c) => {
                  const chg = prev !== undefined && (!isRecord(pr) || !same(pr[c], r[c]));
                  return (
                    <td key={c} className={chg ? "chg" : undefined} data-cell={`${i}.${c}`}>
                      <span className="cv">{fmt(r[c])}</span>
                    </td>
                  );
                })}
              </tr>
            );
          })}
        </tbody>
      </table>
      <More v={v} shown={rows.length} />
    </div>
  );
}

function More({ v, shown }: { v: VarValue; shown: number }) {
  const { t } = useI18n();
  if (v.truncated) return <span className="more">{t("value.more", { total: v.size ?? "?" })}</span>;
  if (v.kind === "array" && v.size && v.size > shown) return <span className="more">{t("value.array_rest_zero", { size: v.size })}</span>;
  if (v.size && v.size > shown) return <span className="more">{t("value.more", { total: v.size })}</span>;
  return null;
}

const CELL_PAIRS: [string, string][] = [["i", "j"], ["x", "y"], ["r", "c"], ["u", "v"]];

/** Ô (hàng, cột) đang xét của bảng 2 chiều: cặp biến chỉ số quen thuộc ở frame trong cùng. */
function cellOf(pointers?: Pointer[]): [number, number] | null {
  const m = new Map((pointers ?? []).map((p) => [p.name, p.index]));
  for (const [a, b] of CELL_PAIRS) if (m.has(a) && m.has(b)) return [m.get(a)!, m.get(b)!];
  return null;
}

function Table2D({ rows, prev, v, cell }: { rows: Json[][]; prev?: Json[]; v: VarValue; cell: [number, number] | null }) {
  const box = useRef<HTMLDivElement>(null);
  useRiseOnChange(box);
  const cols = Math.max(...rows.map((r) => r.length));
  return (
    <div className="table2d-wrap" ref={box}>
      <table className="table2d">
        <thead>
          <tr>
            <th />
            {Array.from({ length: cols }, (_, j) => (
              <th key={j}>{j}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              <th>{i}</th>
              {Array.from({ length: cols }, (_, j) => {
                const pr = prev?.[i];
                const chg = Array.isArray(pr) && !same(pr[j], r[j]);
                return (
                  <td key={j} className={(chg ? "chg" : "") + (cell && cell[0] === i && cell[1] === j ? " hl" : "")} data-cell={`${i},${j}`}>
                    <span className="cv">{j < r.length ? fmt(r[j]) : ""}</span>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      {v.truncated && <span className="more">…</span>}
    </div>
  );
}
