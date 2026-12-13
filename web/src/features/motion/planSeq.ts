// Kế hoạch chuyển động của một dãy giữa hai lần vẽ: giá trị nào dời từ ô nào, ô nào mới, ô nào bị
// ghi đè. Chỉ suy ra từ hai giá trị thật; trường hợp mơ hồ (giá trị trùng) coi là ghi tại chỗ để
// không bao giờ vẽ một đường đi mà chương trình không có.
import type { Json } from "../../lib/types";

/** Container không có ô cố định: phần tử chỉ dời chỗ thì không tính là "vừa đổi". */
export const SHIFT_KINDS = new Set(["queue", "deque", "stack", "list", "priority_queue", "set"]);

export interface SeqPlan {
  /** chỉ số mới → chỉ số cũ của giá trị dời chỗ (hoặc được chép, khi copied) */
  moves: Map<number, number>;
  copied: boolean;
  added: number[];
  written: number[];
  /** chỉ số cũ của giá trị không còn ở đâu trong dãy mới (bị lấy ra, bị ghi đè) */
  removed: number[];
}

const key = (v: Json) => JSON.stringify(v);

export function planSeq(old: Json[] | undefined, cur: Json[], copy = false): SeqPlan {
  const plan: SeqPlan = { moves: new Map(), copied: false, added: [], written: [], removed: [] };
  if (!old) return plan;
  const o = old.map(key);
  const n = cur.map(key);
  const diff: number[] = [];
  for (let i = 0; i < n.length; i++) if (i >= o.length || o[i] !== n[i]) diff.push(i);
  const freed = new Map<string, number[]>();
  const freedAt: number[] = [];
  for (let j = 0; j < o.length; j++) {
    if (j < n.length && n[j] === o[j]) continue;
    freed.set(o[j], [...(freed.get(o[j]) ?? []), j]);
    freedAt.push(j);
  }
  const finish = () => {
    const used = new Set(plan.moves.values());
    plan.removed = freedAt.filter((j) => !used.has(j));
    return plan;
  };
  if (!diff.length) return finish();
  const wanted = new Map<string, number>();
  for (const i of diff) wanted.set(n[i], (wanted.get(n[i]) ?? 0) + 1);
  for (const i of diff) {
    const src = freed.get(n[i]);
    if (src && src.length === 1 && wanted.get(n[i]) === 1) {
      plan.moves.set(i, src[0]);
      continue;
    }
    if (copy && diff.length === 1 && n.length === o.length) {
      const same: number[] = [];
      for (let j = 0; j < o.length; j++) if (j !== i && o[j] === n[i]) same.push(j);
      if (same.length === 1) {
        plan.moves.set(i, same[0]);
        plan.copied = true;
        continue;
      }
    }
    (i >= o.length ? plan.added : plan.written).push(i);
  }
  return finish();
}

/** Ô tô "vừa đổi". Mảng/vector có ô cố định nên ô nhận giá trị dời tới cũng là ô đổi;
 *  hàng đợi, ngăn xếp, heap thì chỉ phần tử mới. */
export function changedCells(plan: SeqPlan, kind: string): Set<number> {
  const s = new Set([...plan.added, ...plan.written]);
  if (!SHIFT_KINDS.has(kind)) for (const i of plan.moves.keys()) s.add(i);
  return s;
}

/** Dòng vừa chạy chỉ chép nguyên một ô sang ô khác của cùng mảng, vd. a[j + 1] = a[j]; */
export function isElementCopy(src: string, name: string): boolean {
  if (!/^[A-Za-z_]\w*$/.test(name)) return false;
  return new RegExp(`\\b${name}\\s*\\[[^\\]]+\\]\\s*=\\s*${name}\\s*\\[[^\\]]+\\]\\s*;`).test(src);
}
