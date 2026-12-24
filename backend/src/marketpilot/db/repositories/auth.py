"""User-scoped async repository for rotating SHA-256 refresh token hashes.

Security invariant:
    Only 64-character lowercase SHA-256 hex digests are accepted, persisted,
    or returned. Raw refresh tokens must never enter this repository.
"""

import re
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from marketpilot.core.errors import (
    AuthenticationError,
    ConflictError,
    ValidationFailureError,
)
from marketpilot.db.models.auth import RefreshToken

_SHA256_HEX_RE = re.compile(r"[0-9a-f]{64}")


def _validate_token_hash(token_hash: str) -> str:
    if not isinstance(token_hash, str) or _SHA256_HEX_RE.fullmatch(token_hash) is None:
        raise ValidationFailureError(
            "Refresh token hash must be a 64-character lowercase SHA-256 hex digest.",
            code="INVALID_TOKEN_HASH",
            retryable=False,
        )
    return token_hash


class RefreshTokenRepository:
    """Manages refresh token hashes, rotation chains, and family-wide revocation."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        *,
        user_id: UUID,
        family_id: UUID,
        token_hash: str,
        expires_at: datetime,
        token_id: UUID | None = None,
    ) -> RefreshToken:
        validated_hash = _validate_token_hash(token_hash)
        kwargs: dict[str, object] = {
            "user_id": user_id,
            "family_id": family_id,
            "token_hash": validated_hash,
            "expires_at": expires_at,
        }
        if token_id is not None:
            kwargs["id"] = token_id
        record = RefreshToken(**kwargs)
        self._session.add(record)
        try:
            await self._session.flush()
        except IntegrityError as exc:
            raise ConflictError(
                "Refresh token hash already exists.",
                code="REFRESH_TOKEN_CONFLICT",
            ) from exc
        return record

    async def get_by_token_hash(
        self,
        *,
        token_hash: str,
        for_update: bool = False,
    ) -> RefreshToken | None:
        validated_hash = _validate_token_hash(token_hash)
        stmt = select(RefreshToken).where(RefreshToken.token_hash == validated_hash)
        if for_update:
            stmt = stmt.with_for_update()
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_id_for_user(
        self,
        *,
        token_id: UUID,
        user_id: UUID,
        for_update: bool = False,
    ) -> RefreshToken | None:
        stmt = select(RefreshToken).where(
            RefreshToken.id == token_id,
            RefreshToken.user_id == user_id,
        )
        if for_update:
            stmt = stmt.with_for_update()
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def rotate(
        self,
        *,
        current_token_hash: str,
        new_token_hash: str,
        new_expires_at: datetime,
        now: datetime | None = None,
        new_token_id: UUID | None = None,
    ) -> RefreshToken:
        """Atomically rotate a refresh token within its family.

        Callers must commit the enclosing transaction even on
        ``REFRESH_TOKEN_REUSED`` so family-wide revocation persists.
        """
        validated_current = _validate_token_hash(current_token_hash)
        validated_new = _validate_token_hash(new_token_hash)
        current_time = now if now is not None else datetime.now(tz=UTC)

        existing = await self.get_by_token_hash(
            token_hash=validated_current,
            for_update=True,
        )
        if existing is None:
            raise AuthenticationError(
                "Invalid refresh token.",
                code="INVALID_REFRESH_TOKEN",
            )

        if existing.revoked_at is not None:
            await self.revoke_family(
                user_id=existing.user_id,
                family_id=existing.family_id,
                now=current_time,
            )
            raise AuthenticationError(
                "Refresh token reuse detected; session revoked.",
                code="REFRESH_TOKEN_REUSED",
            )

        if existing.expires_at <= current_time:
            existing.revoked_at = current_time
            await self._session.flush()
            raise AuthenticationError(
                "Refresh token has expired.",
                code="REFRESH_TOKEN_EXPIRED",
            )

        if validated_new == validated_current:
            raise ValidationFailureError(
                "Rotated refresh token hash must differ from the previous token hash.",
                code="INVALID_TOKEN_HASH",
                retryable=False,
            )

        replacement = await self.create(
            user_id=existing.user_id,
            family_id=existing.family_id,
            token_hash=validated_new,
            expires_at=new_expires_at,
            token_id=new_token_id,
        )
        existing.revoked_at = current_time
        existing.replaced_by_id = replacement.id
        await self._session.flush()
        return replacement

    async def revoke_by_id_for_user(
        self,
        *,
        token_id: UUID,
        user_id: UUID,
        now: datetime | None = None,
    ) -> bool:
        current_time = now if now is not None else datetime.now(tz=UTC)
        record = await self.get_by_id_for_user(
            token_id=token_id,
            user_id=user_id,
            for_update=True,
        )
        if record is None:
            return False
        if record.revoked_at is None:
            record.revoked_at = current_time
            await self._session.flush()
        return True

    async def revoke_family(
        self,
        *,
        user_id: UUID,
        family_id: UUID,
        now: datetime | None = None,
    ) -> int:
        current_time = now if now is not None else datetime.now(tz=UTC)
        stmt = (
            update(RefreshToken)
            .where(
                RefreshToken.user_id == user_id,
                RefreshToken.family_id == family_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=current_time)
        )
        result = await self._session.execute(stmt)
        await self._session.flush()
        return int(result.rowcount or 0)

    async def revoke_all_for_user(
        self,
        *,
        user_id: UUID,
        now: datetime | None = None,
    ) -> int:
        current_time = now if now is not None else datetime.now(tz=UTC)
        stmt = (
            update(RefreshToken)
            .where(
                RefreshToken.user_id == user_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=current_time)
        )
        result = await self._session.execute(stmt)
        await self._session.flush()
        return int(result.rowcount or 0)
