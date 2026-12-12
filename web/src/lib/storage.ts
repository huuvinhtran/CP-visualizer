// localStorage: bản nháp code/input và các link chia sẻ bạn đã tạo (kèm mã xoá) trên trình duyệt này.
// Không gửi đi đâu. Lỗi (chế độ riêng tư, đầy bộ nhớ) bị bỏ qua.
const DRAFT = "cpviz.draft.v1";
const SHARES = "cpviz.shares.v1";
const HANDOFF = "cpviz.handoff.v1";

function read<T>(store: Storage, key: string): T | null {
  try {
    const s = store.getItem(key);
    return s ? (JSON.parse(s) as T) : null;
  } catch {
    return null;
  }
}
function write(store: Storage, key: string, v: unknown) {
  try {
    store.setItem(key, JSON.stringify(v));
  } catch {
    /* bỏ qua */
  }
}

export interface Draft {
  code: string;
  stdin: string;
  std?: string;
}
export const loadDraft = () => read<Draft>(localStorage, DRAFT);
export const saveDraft = (d: Draft) => write(localStorage, DRAFT, d);

export interface MyShare {
  slug: string;
  token: string;
  created: string;
}
export const myShares = () => read<MyShare[]>(localStorage, SHARES) ?? [];
export const rememberShare = (s: MyShare) => write(localStorage, SHARES, [s, ...myShares().filter((x) => x.slug !== s.slug)].slice(0, 100));
export const forgetShare = (slug: string) => write(localStorage, SHARES, myShares().filter((x) => x.slug !== slug));

/** Trang chia sẻ → editor: "sửa và chạy lại" mang theo code + input của link. */
export const setHandoff = (d: Draft) => write(sessionStorage, HANDOFF, d);
export function takeHandoff(): Draft | null {
  const d = read<Draft>(sessionStorage, HANDOFF);
  try {
    sessionStorage.removeItem(HANDOFF);
  } catch {
    /* bỏ qua */
  }
  return d;
}
