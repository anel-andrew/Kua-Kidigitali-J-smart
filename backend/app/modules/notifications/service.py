from __future__ import annotations

import uuid

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ErrorCode
from app.core.pagination import PageParams, PaginatedResponse, paginate
from app.core.permissions import ActorProtocol, ensure_active_user
from app.database.base import utc_now
from app.modules.courses.access import ensure_course_staff, get_version_or_404
from app.modules.courses.models import CourseVersion
from app.modules.notifications.models import Notification, NotificationType
from app.modules.notifications.schemas import Notification as NotificationDTO
from app.modules.notifications.schemas import TargetedSupportRequest, TargetedSupportResponse
from app.modules.progress.models import Enrollment


async def enqueue_notice(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    type: NotificationType,
    title: str,
    message: str,
    target_path: str | None = None,
    dedupe_key: str | None = None,
    sender_id: uuid.UUID | None = None,
) -> bool:
    """Add a notice inside the caller's transaction. Returns False if `dedupe_key` was already
    used for this user, so repeating an event (or racing it) never notifies twice."""
    values = {
        "id": uuid.uuid4(),
        "user_id": user_id,
        "type": type,
        "title": title[:200],
        "message": message,
        "target_path": target_path,
        "dedupe_key": dedupe_key,
        "sender_id": sender_id,
        "created_at": utc_now(),
    }
    dialect = db.get_bind().dialect.name
    if dedupe_key is not None and dialect in ("postgresql", "sqlite"):
        insert = postgresql.insert if dialect == "postgresql" else sqlite.insert
        stmt = (
            insert(Notification)
            .values(**values)
            .on_conflict_do_nothing(index_elements=["user_id", "dedupe_key"])
        )
        result = await db.execute(stmt)
        return bool(result.rowcount)  # type: ignore[attr-defined]
    if dedupe_key is not None:
        existing = await db.scalar(
            select(Notification.id).where(
                Notification.user_id == user_id, Notification.dedupe_key == dedupe_key
            )
        )
        if existing is not None:
            return False
    db.add(Notification(**values))
    await db.flush()
    return True


async def notify_new_version(db: AsyncSession, version: CourseVersion) -> int:
    """Tell learners of the course's other editions that a new edition was published."""
    rows = await db.execute(
        select(Enrollment.learner_id)
        .join(CourseVersion, CourseVersion.id == Enrollment.version_id)
        .where(CourseVersion.course_id == version.course_id, CourseVersion.id != version.id)
        .distinct()
    )
    sent = 0
    for learner_id in rows.scalars().all():
        sent += await enqueue_notice(
            db,
            user_id=learner_id,
            type=NotificationType.NEW_VERSION,
            title="Toleo jipya la kozi",
            message=f'Toleo jipya la "{version.title}" limechapishwa.',
            target_path=f"/versions/{version.id}",
            dedupe_key=f"new_version:{version.id}",
        )
    return sent


class NotificationService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def list_mine(
        self, actor: ActorProtocol, *, params: PageParams, unread_only: bool = False
    ) -> PaginatedResponse[NotificationDTO]:
        ensure_active_user(actor)
        base = select(Notification).where(Notification.user_id == actor.id)
        if unread_only:
            base = base.where(Notification.read_at.is_(None))
        total = int(await self.db.scalar(select(func.count()).select_from(base.subquery())) or 0)
        rows = await self.db.execute(
            base.order_by(Notification.created_at.desc(), Notification.id)
            .offset(params.offset)
            .limit(params.page_size)
        )
        items = [NotificationDTO.model_validate(row) for row in rows.scalars().all()]
        return paginate(items, total=total, params=params)

    async def mark(
        self, actor: ActorProtocol, notification_id: uuid.UUID, *, read: bool
    ) -> NotificationDTO:
        ensure_active_user(actor)
        notice = await self.db.get(Notification, notification_id)
        # Another user's notice looks the same as a missing one.
        if notice is None or notice.user_id != actor.id:
            raise AppError(
                status_code=status.HTTP_404_NOT_FOUND,
                code=ErrorCode.NOT_FOUND,
                message="Notification not found.",
            )
        if read and notice.read_at is None:
            notice.read_at = utc_now()
        elif not read:
            notice.read_at = None
        await self.db.flush()
        return NotificationDTO.model_validate(notice)

    async def send_targeted(
        self, actor: ActorProtocol, data: TargetedSupportRequest
    ) -> TargetedSupportResponse:
        version = await get_version_or_404(self.db, data.version_id)
        await ensure_course_staff(self.db, actor, version.course_id)
        recipients = list(dict.fromkeys(data.learner_ids))
        enrolled = set(
            (
                await self.db.execute(
                    select(Enrollment.learner_id).where(
                        Enrollment.version_id == version.id,
                        Enrollment.learner_id.in_(recipients),
                    )
                )
            )
            .scalars()
            .all()
        )
        if any(learner_id not in enrolled for learner_id in recipients):
            message = "Every recipient must be enrolled in this version."
            raise AppError(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                code=ErrorCode.VALIDATION_ERROR,
                message=message,
                field_errors={"learner_ids": message},
            )
        for learner_id in recipients:
            await enqueue_notice(
                self.db,
                user_id=learner_id,
                type=NotificationType.TARGETED_SUPPORT,
                title=data.title,
                message=data.message,
                target_path=f"/versions/{version.id}",
                sender_id=actor.id,
            )
        return TargetedSupportResponse(sent_count=len(recipients))
