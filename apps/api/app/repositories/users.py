from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        *,
        email: str,
        full_name: str | None = None,
        auth_user_id: UUID | None = None,
    ) -> User:
        user = User(email=email, full_name=full_name, auth_user_id=auth_user_id)
        self.session.add(user)
        await self.session.flush()
        await self.session.refresh(user)
        return user

    async def get_by_id(self, user_id: UUID) -> User | None:
        return await self.session.get(User, user_id)

    async def get_by_email(self, email: str) -> User | None:
        result = await self.session.execute(select(User).where(User.email == email))
        return result.scalar_one_or_none()

    async def get_by_auth_user_id(self, auth_user_id: UUID) -> User | None:
        result = await self.session.execute(select(User).where(User.auth_user_id == auth_user_id))
        return result.scalar_one_or_none()

    async def list(self) -> Sequence[User]:
        result = await self.session.execute(select(User).order_by(User.email))
        return result.scalars().all()

    async def update(
        self,
        user: User,
        *,
        email: str | None = None,
        full_name: str | None = None,
        auth_user_id: UUID | None = None,
    ) -> User:
        if email is not None:
            user.email = email
        if full_name is not None:
            user.full_name = full_name
        if auth_user_id is not None:
            user.auth_user_id = auth_user_id
        await self.session.flush()
        await self.session.refresh(user)
        return user
