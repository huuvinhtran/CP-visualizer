"""Link chia sẻ: snapshot bất biến của một lượt chạy đã xong.

- slug base62 10 ký tự ngẫu nhiên (không băm nội dung: ai có cùng code cũng không tự tính được
  link của người khác); URL phía frontend: /vi/s/{slug}?step=N (định dạng không đổi được sau
  khi có link đầu tiên).
- Mã xoá `secrets.token_urlsafe(32)` (256 bit) chỉ hiện một lần lúc tạo; DB giữ SHA-256, so
  sánh bằng hmac.compare_digest. Xoá xong trả 410 Gone (giữ "bia mộ" để phân biệt với link
  chưa từng có).
- Tạo link: lượt chạy được giữ lại (expires_at = NULL); link sống ≥ 12 tháng kể từ lần mở cuối.
- Người mở link sửa code và chạy lại = POST /api/v1/runs như thường → lượt mới, link mới.
"""
from __future__ import annotations

import datetime as dt
import hmac
import secrets

from sqlalchemy import delete, exists, insert, select, update
from sqlalchemy.exc import IntegrityError

from .errors import ApiError
from .models import runs, shares, traces
from .util import new_share_slug, sha256_hex


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


async def create_share(db, run_id: str) -> tuple[str, str]:
    """(slug, mã xoá)."""
    token = secrets.token_urlsafe(32)
    for _ in range(5):
        slug = new_share_slug()
        try:
            async with db.begin() as conn:
                row = (await conn.execute(select(runs.c.state).where(runs.c.id == run_id).with_for_update())
                       ).first()
                if row is None:
                    raise ApiError(404, "run_not_found", "Không tìm thấy lượt chạy (có thể đã hết hạn)")
                if row[0] != "done":
                    raise ApiError(409, "run_not_finished", "Lượt chạy chưa xong, chưa chia sẻ được")
                await conn.execute(insert(shares).values(slug=slug, run_id=run_id,
                                                         delete_token_hash=sha256_hex(token)))
                await conn.execute(update(runs).where(runs.c.id == run_id).values(expires_at=None))
            return slug, token
        except IntegrityError:
            continue  # trùng slug (cực hiếm): sinh lại
    raise ApiError(503, "share_failed", "Không tạo được link, hãy thử lại")


def valid_slug(slug: str) -> bool:
    return 1 <= len(slug) <= 32 and slug.isascii() and slug.isalnum()


async def open_share(db, slug: str, *, touch: bool = True):
    """Dòng `runs` của link; 404 nếu chưa từng có, 410 nếu đã xoá. Cập nhật lần mở cuối (tối đa
    một lần mỗi ngày để khỏi ghi DB mỗi lượt xem)."""
    if not valid_slug(slug):
        raise ApiError(404, "share_not_found", "Không tìm thấy link chia sẻ")
    async with db.begin() as conn:
        sh = (await conn.execute(select(shares).where(shares.c.slug == slug))).mappings().first()
        if sh is None:
            raise ApiError(404, "share_not_found", "Không tìm thấy link chia sẻ")
        if sh["deleted_at"] is not None or sh["run_id"] is None:
            raise ApiError(410, "share_deleted", "Link này đã bị người tạo xoá")
        row = (await conn.execute(select(runs).where(runs.c.id == sh["run_id"]))).mappings().first()
        if row is None:
            raise ApiError(410, "share_deleted", "Link này không còn dữ liệu")
        if touch and sh["last_opened_at"] < _now() - dt.timedelta(days=1):
            await conn.execute(update(shares).where(shares.c.slug == slug).values(last_opened_at=_now()))
    return sh, row


async def delete_share(db, slug: str, token: str | None) -> None:
    if not valid_slug(slug):
        raise ApiError(404, "share_not_found", "Không tìm thấy link chia sẻ")
    async with db.begin() as conn:
        sh = (await conn.execute(select(shares).where(shares.c.slug == slug).with_for_update())
              ).mappings().first()
        if sh is None:
            raise ApiError(404, "share_not_found", "Không tìm thấy link chia sẻ")
        if sh["deleted_at"] is not None:
            raise ApiError(410, "share_deleted", "Link này đã bị xoá")
        if not token or not hmac.compare_digest(sha256_hex(token), sh["delete_token_hash"]):
            raise ApiError(403, "bad_delete_token", "Mã xoá không đúng")
        await conn.execute(update(shares).where(shares.c.slug == slug).values(deleted_at=_now(), run_id=None))
        if sh["run_id"] is not None:
            await purge_run_if_unshared(conn, sh["run_id"])


async def purge_run_if_unshared(conn, run_id: str) -> None:
    """Xoá lượt chạy (code, input) nếu không còn link nào trỏ tới; xoá trace nếu không ai dùng."""
    still = (await conn.execute(select(exists().where(shares.c.run_id == run_id, shares.c.deleted_at.is_(None))))
             ).scalar()
    if still:
        return
    sha = (await conn.execute(delete(runs).where(runs.c.id == run_id).returning(runs.c.trace_sha256))).scalar()
    if sha:
        await conn.execute(delete(traces).where(traces.c.sha256 == sha,
                                                ~exists().where(runs.c.trace_sha256 == sha)))
