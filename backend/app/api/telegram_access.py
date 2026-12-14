"""Доступ к Telegram без предоставления учётной записи CRM."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user, require_admin
from app.config import settings
from app.database import get_db
from app.models.user import TelegramAccess, User

router = APIRouter()
TelegramID = Annotated[int, Field(strict=True, gt=0, lt=2**52)]


class Identity(BaseModel):
    model_config = ConfigDict(extra="forbid")
    telegram_id: TelegramID


class Grant(Identity):
    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""


def _ids(value: str) -> set[int]:
    return {int(i.strip()) for i in value.split(",") if i.strip()}


def _enabled(uid: int, row: TelegramAccess | None) -> bool:
    return row.enabled if row else uid in _ids(settings.allowed_telegram_ids)


@router.post("/check/")
async def check_access(
    body: Identity, db: AsyncSession = Depends(get_db), actor: User = Depends(get_current_user),
):
    # Бот уже авторизован в CRM своим JWT. Обычным пользователям проверка недоступна.
    if not settings.crm_user_email or actor.email.lower() != settings.crm_user_email.strip().lower():
        raise HTTPException(403, "Проверка доступна только боту")
    uid = body.telegram_id
    row = await db.get(TelegramAccess, uid)
    return {"allowed": _enabled(uid, row)}


@router.get("/")
async def list_access(db: AsyncSession = Depends(get_db), _: User = Depends(require_admin)):
    rows = {r.telegram_id: r for r in await db.scalars(select(TelegramAccess))}
    admins = _ids(settings.admin_telegram_ids)
    return [
        {"telegram_id": uid, "name": rows[uid].name if uid in rows else "", "admin": uid in admins}
        for uid in sorted(_ids(settings.allowed_telegram_ids) | rows.keys())
        if _enabled(uid, rows.get(uid))
    ]


async def _change(db: AsyncSession, uid: int, enabled: bool, name: str = ""):
    if uid in _ids(settings.admin_telegram_ids):
        raise HTTPException(403, "Права администратора бота защищены")
    row = await db.get(TelegramAccess, uid, with_for_update=True)
    if _enabled(uid, row) == enabled:
        raise HTTPException(409, "Этот ID уже имеет доступ" if enabled else "Доступ уже отозван")
    if row is None:
        row = TelegramAccess(telegram_id=uid)
        db.add(row)
    row.enabled = enabled
    row.name = name
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "Список изменился. Обновите страницу")
    return {"ok": True}


@router.post("/", status_code=201)
async def grant_access(body: Grant, db: AsyncSession = Depends(get_db), _: User = Depends(require_admin)):
    return await _change(db, body.telegram_id, True, body.name)


@router.delete("/{telegram_id}/")
async def revoke_access(telegram_id: int, db: AsyncSession = Depends(get_db), _: User = Depends(require_admin)):
    if not 0 < telegram_id < 2**52:
        raise HTTPException(422, "Некорректный Telegram ID")
    return await _change(db, telegram_id, False)
