// Đồng ý gửi code cho Anthropic: hỏi một lần cho mỗi trình duyệt (giống Godbolt).
const KEY = "cpviz_ai_consent_v1";

export function hasConsent(): boolean {
  try {
    return localStorage.getItem(KEY) === "yes";
  } catch {
    return false;
  }
}

export function giveConsent(): void {
  try {
    localStorage.setItem(KEY, "yes");
  } catch {
    /* chế độ riêng tư: hỏi lại lần sau */
  }
}
