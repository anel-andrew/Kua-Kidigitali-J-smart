from __future__ import annotations

import uuid
from collections.abc import Collection

from fastapi import status

from app.core.errors import AppError, ErrorCode
from app.core.permissions import ActorProtocol, UserRole, ensure_active_user, ensure_roles


def require_role(actor: ActorProtocol, roles: Collection[UserRole]) -> None:
    """Enforce active status and role membership (`BE-01` `require_role`)."""
    ensure_roles(actor, roles)


def require_super_admin(actor: ActorProtocol) -> None:
    ensure_roles(actor, (UserRole.SUPER_ADMIN,))


def require_self_access(actor: ActorProtocol, target_user_id: uuid.UUID) -> None:
    ensure_active_user(actor)
    if actor.id != target_user_id:
        raise AppError(
            status_code=status.HTTP_403_FORBIDDEN,
            code=ErrorCode.FORBIDDEN,
            message="You may only modify your own profile.",
        )


def validate_admin_user_mutation(
    actor: ActorProtocol,
    *,
    target_user_id: uuid.UUID,
    new_role: UserRole | None,
    new_active: bool | None,
) -> None:
    """Prevent a super_admin from demoting or deactivating their own account."""
    require_super_admin(actor)
    if actor.id == target_user_id:
        if new_active is False:
            raise AppError(
                status_code=status.HTTP_400_BAD_REQUEST,
                code=ErrorCode.INVALID_OPERATION,
                message="You cannot deactivate your own account.",
            )
        if new_role is not None and new_role != UserRole.SUPER_ADMIN:
            raise AppError(
                status_code=status.HTTP_400_BAD_REQUEST,
                code=ErrorCode.INVALID_OPERATION,
                message="You cannot remove super_admin role from your own account.",
            )
