"""Ownership and authorization helpers enforcing strict individual user isolation."""

from fastapi import status

from app.core.exceptions import AppException
from app.models.user import User


def assert_resource_owner(resource_user_id: str, current_user: User) -> None:
    """Ensure the authenticated user strictly owns the requested resource.

    Raises 403 Forbidden if a different user attempts to access or modify it.
    """
    if resource_user_id != current_user.id:
        raise AppException(
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="FORBIDDEN",
            message="You do not have permission to access this resource",
        )
