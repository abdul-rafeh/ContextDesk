from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.dependencies import CurrentUser, get_user_service
from app.core.exceptions import AuthorizationError
from app.schemas.user import UserRead
from app.services.users import UserService

router = APIRouter(prefix="/users", tags=["users"])

UserServiceDep = Annotated[UserService, Depends(get_user_service)]


@router.get("/{user_id}", response_model=UserRead)
async def get_user(
    user_id: UUID,
    service: UserServiceDep,
    current_user: CurrentUser,
) -> UserRead:
    if current_user.id != user_id:
        raise AuthorizationError("Users may only access their own profile")
    user = await service.get_user(user_id)
    return UserRead.model_validate(user)
