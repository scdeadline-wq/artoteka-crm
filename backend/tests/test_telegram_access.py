from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.api.telegram_access import router
from app.auth import get_current_user
from app.config import settings
from app.database import get_db
from app.models.user import TelegramAccess, User, UserRole


class TelegramAccessTest(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.enterContext(patch.multiple(
            settings, allowed_telegram_ids="11, 22", admin_telegram_ids="11,33",
            crm_user_email="bot@example.org",
        ))
        engine = create_async_engine("sqlite+aiosqlite://")
        self.addAsyncCleanup(engine.dispose)
        async with engine.begin() as conn:
            await conn.run_sync(TelegramAccess.__table__.create)
        sessions = async_sessionmaker(engine, expire_on_commit=False)

        async def session():
            async with sessions() as db:
                yield db

        self.actor = User(role=UserRole.admin, email="admin@example.org")
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_db] = session
        app.dependency_overrides[get_current_user] = lambda: self.actor
        self.api = await self.enterAsyncContext(AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test",
        ))

    async def allowed(self, uid):
        with patch.object(self.actor, "email", "bot@example.org"):
            response = await self.api.post("/check/", json={"telegram_id": uid})
            self.assertEqual(response.status_code, 200)
            return response.json()["allowed"]

    async def test_access_lifecycle(self):
        uid = 5_123_456_789
        self.assertFalse(await self.allowed(uid))
        payload = {"telegram_id": uid, "name": "  Ирина  "}
        self.assertEqual((await self.api.post("/", json=payload)).status_code, 201)
        self.assertTrue(await self.allowed(uid))
        self.assertEqual((await self.api.post("/", json=payload)).status_code, 409)
        rows = (await self.api.get("/")).json()
        self.assertEqual(rows[-1], {"telegram_id": uid, "name": "Ирина", "admin": False})
        self.assertEqual((await self.api.delete(f"/{uid}/")).status_code, 200)
        self.assertFalse(await self.allowed(uid))
        self.assertEqual((await self.api.post("/", json=payload)).status_code, 201)
        self.assertTrue(await self.allowed(uid))

    async def test_legacy_and_admins(self):
        self.assertTrue(await self.allowed(11))
        self.assertFalse(await self.allowed(33))
        self.assertEqual((await self.api.post("/", json={"telegram_id": 33})).status_code, 403)
        self.assertEqual((await self.api.delete("/11/")).status_code, 403)
        self.assertTrue(await self.allowed(22))
        self.assertEqual((await self.api.delete("/22/")).status_code, 200)
        self.assertFalse(await self.allowed(22))
        self.assertEqual((await self.api.post("/", json={"telegram_id": 22})).status_code, 201)
        self.assertTrue(await self.allowed(22))

    async def test_permissions_and_validation(self):
        self.assertEqual((await self.api.post("/check/", json={"telegram_id": 11})).status_code, 403)
        for bad in (0, -1, True, 2**52, "1 23"):
            self.assertEqual((await self.api.post("/", json={"telegram_id": bad})).status_code, 422)
        self.assertEqual((await self.api.post("/", json={"telegram_id": 123, "admin": True})).status_code, 422)
        for role in (UserRole.manager, UserRole.viewer):
            self.actor.role = role
            self.assertEqual((await self.api.get("/")).status_code, 403)
            self.assertEqual((await self.api.post("/", json={"telegram_id": 44})).status_code, 403)
            self.assertEqual((await self.api.delete("/22/")).status_code, 403)
