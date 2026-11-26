from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import User
from app.schemas.auth import LoginRequest, ProfileUpdate, TokenResponse, UserOut
from app.auth import verify_password, create_access_token, get_current_user, hash_password

router = APIRouter()


@router.post("/login/", response_model=TokenResponse)
async def login(body: LoginRequest, db: AsyncSession = Depends(get_db)):
    user = (await db.execute(select(User).where(User.email == body.email.strip().lower()))).scalar_one_or_none()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Bad credentials")
    return TokenResponse(access_token=create_access_token(user.id))


@router.get("/me/", response_model=UserOut)
async def me(user: User = Depends(get_current_user)):
    return user


@router.put("/me/", response_model=UserOut)
async def update_me(
    body: ProfileUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Личный кабинет: имя, почта, пароль. Роль тут не меняется."""
    data = body.model_dump(exclude_unset=True)
    new_email = (data.get("email") or "").strip().lower() or None
    if new_email == user.email:
        new_email = None
    new_password = data.get("new_password") or None

    if new_email or new_password:
        if not body.current_password or not verify_password(body.current_password, user.password_hash):
            raise HTTPException(status_code=400, detail="Текущий пароль указан неверно")

    if data.get("name"):
        user.name = data["name"].strip()
    if new_email:
        from app.api.users import _check_email
        user.email = _check_email(new_email)
    if new_password:
        user.password_hash = hash_password(new_password)

    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Эта почта уже занята другим пользователем")
    await db.refresh(user)
    return user
