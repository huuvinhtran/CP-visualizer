from ..errors import ApiError

AI_KINDS = {"ai_up", "ai_down", "ai_report"}
_WINDOW = 365 * 86400


async def admit_vote(ctx, bid: str, kind: str, explanation_id: int | None) -> None:
    """Một trình duyệt: một phiếu 👍/👎 và một báo cáo cho mỗi giải thích, để số liệu chất
    lượng (SC-003) không bị một người bấm nhiều lần làm lệch."""
    if kind not in AI_KINDS:
        return
    if explanation_id is None:
        raise ApiError(422, "invalid_feedback", "Phản hồi về giải thích AI cần explanation_id")
    bucket = "ai_report" if kind == "ai_report" else "ai_vote"
    hit = await ctx.limiter.hit(bucket, f"{bid}:{explanation_id}", 1, _WINDOW)
    if not hit.allowed:
        raise ApiError(409, "already_voted", "Bạn đã gửi phản hồi cho giải thích này rồi")
