from collections.abc import Sequence
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, ResourceNotFoundError
from app.models.user import User
from app.repositories.users import UserRepository
from app.schemas.auth import AuthenticatedIdentity


class UserService:
    def __init__(self, session: AsyncSession, repository: UserRepository | None = None) -> None:
        self.session = session
        self.repository = repository or UserRepository(session)

    @staticmethod
    def normalize_email(email: str) -> str:
        return email.strip().lower()

    async def create_user(self, *, email: str, full_name: str | None = None) -> User:
        normalized_email = self.normalize_email(email)
        if await self.repository.get_by_email(normalized_email):
            raise ConflictError(f"User email already exists: {normalized_email}")

        try:
            user = await self.repository.create(email=normalized_email, full_name=full_name)
            await self.session.commit()
            return user
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError(f"User email already exists: {normalized_email}") from exc
        except Exception:
            await self.session.rollback()
            raise

    async def sync_authenticated_user(self, identity: AuthenticatedIdentity) -> User:
        existing_by_auth_id = await self.repository.get_by_auth_user_id(identity.auth_user_id)
        if existing_by_auth_id is not None:
            return existing_by_auth_id

        normalized_email = self.normalize_email(str(identity.email))
        existing_by_email = await self.repository.get_by_email(normalized_email)

        try:
            if existing_by_email is not None and existing_by_email.auth_user_id is None:
                user = await self.repository.update(
                    existing_by_email,
                    auth_user_id=identity.auth_user_id,
                )
            elif existing_by_email is not None:
                raise ConflictError("Authenticated identity conflicts with an existing user")
            else:
                user = await self.repository.create(
                    email=normalized_email,
                    full_name=identity.full_name,
                    auth_user_id=identity.auth_user_id,
                )

            await self.session.commit()
            return user
        except ConflictError:
            await self.session.rollback()
            raise
        except IntegrityError as exc:
            await self.session.rollback()
            resolved = await self.repository.get_by_auth_user_id(identity.auth_user_id)
            if resolved is not None:
                return resolved
            raise ConflictError("Authenticated user could not be synchronized") from exc
        except Exception:
            await self.session.rollback()
            raise

    async def get_user(self, user_id: UUID) -> User:
        user = await self.repository.get_by_id(user_id)
        if user is None:
            raise ResourceNotFoundError("User", str(user_id))
        return user

    async def list_users(self) -> Sequence[User]:
        return await self.repository.list()

    async def update_user(
        self,
        user_id: UUID,
        *,
        email: str | None = None,
        full_name: str | None = None,
    ) -> User:
        user = await self.get_user(user_id)
        normalized_email = self.normalize_email(email) if email is not None else None

        if normalized_email is not None:
            existing = await self.repository.get_by_email(normalized_email)
            if existing is not None and existing.id != user_id:
                raise ConflictError(f"User email already exists: {normalized_email}")

        try:
            updated = await self.repository.update(
                user,
                email=normalized_email,
                full_name=full_name,
            )
            await self.session.commit()
            return updated
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError("User update conflicts with an existing record") from exc
        except Exception:
            await self.session.rollback()
            raise
