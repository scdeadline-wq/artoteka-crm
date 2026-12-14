"""Запуск из backend: установите зависимости из tests/requirements.txt и выполните python -m unittest discover -s tests."""

from datetime import datetime, timezone
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from sqlalchemy import JSON, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.api.artworks import ArtworkFilters, create_artwork, update_artwork, list_artworks
from app.api.sales import create_sale, export_sales, cancel_sale
from app.api.shares import public_share
from app.api.clients import add_to_selection
from app.schemas.sale import SaleCreate
from app.schemas.client import SelectionCreate
from app.schemas.artwork import ArtworkUpdate
from app.models import Client, ArtworkStatus
from fastapi import HTTPException
from app.database import Base
from app.models import Artist, Artwork, ShareLink, Technique, User, UserRole
from app.schemas.artwork import ArtworkCreate


class ArtworkCreationTest(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        engine = create_async_engine("sqlite+aiosqlite://")
        self.addAsyncCleanup(engine.dispose)
        # В тестовой SQLite храним PostgreSQL-массивы как JSON.
        for col in (Artwork.__table__.c.tags, ShareLink.__table__.c.tags, ShareLink.__table__.c.artist_ids):
            self.enterContext(patch.object(col, "type", JSON()))
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.db = async_sessionmaker(engine, expire_on_commit=False)()
        self.addAsyncCleanup(self.db.close)
        self.user = User(name="Test", email="test@example.org", password_hash="x", role=UserRole.admin)
        artist = Artist(name_ru="Художник")
        technique = Technique(name="Холст, масло")
        self.db.add_all([self.user, artist, technique])
        await self.db.commit()
        self.body = ArtworkCreate(
            artist_id=artist.id, technique_ids=[technique.id], currency="RUB",
            year_text="2013", width_cm=110, height_cm=90,
        )

    async def test_deleted_number_stays_reserved(self):
        first = await create_artwork(self.body, self.db, self.user)
        deleted = await self.db.get(Artwork, first.id)
        deleted.deleted_at = datetime.now(timezone.utc)
        await self.db.commit()
        second = await create_artwork(self.body, self.db, self.user)
        self.assertEqual(second.inventory_number, first.inventory_number + 1)
        self.assertEqual(list(await self.db.scalars(select(Artwork.id))), [second.id])
        deleted.deleted_at = None
        await self.db.commit()
        self.assertCountEqual(list(await self.db.scalars(select(Artwork.id))), [first.id, second.id])

    async def test_retry_after_inventory_collision(self):
        first = await create_artwork(self.body, self.db, self.user)
        # Имитируем устаревший max при параллельной вставке. Конфликт UNIQUE настоящий.
        with patch("app.api.artworks._next_inventory_number", side_effect=[first.inventory_number, 2]):
            second = await create_artwork(self.body, self.db, self.user)
        self.assertEqual(second.inventory_number, 2)
        self.assertEqual(second.created_by.id, self.user.id)
        self.assertEqual([t.name for t in second.techniques], ["Холст, масло"])

    async def test_coauthors_and_selections(self):
        other = Artist(name_ru="Соавтор", name_en="Other")
        client = Client(name="Покупатель")
        self.db.add_all([other, client])
        await self.db.commit()
        self.body.coauthor_ids = [other.id, other.id, self.body.artist_id]
        self.body.status = "for_sale"
        work = await create_artwork(self.body, self.db, self.user)
        self.assertEqual([a.id for a in work.artists], [self.body.artist_id, other.id])
        self.db.add(ShareLink(title="Подборка", token="test", artist_ids=[other.id]))
        await self.db.commit()
        self.db.expunge_all()
        for filters in (ArtworkFilters(q="Other"), ArtworkFilters(q="Соавтор"),
                        ArtworkFilters(artist_id=other.id), ArtworkFilters(artist_id=self.body.artist_id)):
            found = await list_artworks(filters, 10, 0, self.db, self.user)
            self.assertEqual([item.id for item in found], [work.id])
            self.assertEqual(len(found[0].artists), 2)
        share = await public_share("test", self.db)
        self.assertEqual([a.artist_name for a in share.artworks], ["Художник, Соавтор"])
        item = await add_to_selection(client.id, SelectionCreate(artwork_id=work.id), self.db, self.user)
        self.assertEqual(item.artist_name, "Художник, Соавтор")
        edited = await update_artwork(work.id, ArtworkUpdate(title="Новое"), self.db, self.user)
        self.assertEqual(len(edited.artists), 2)
        edited = await update_artwork(work.id, ArtworkUpdate(coauthor_ids=[]), self.db, self.user)
        self.assertEqual(len(edited.artists), 1)
        self.assertEqual((await public_share("test", self.db)).artworks, [])
        edited = await update_artwork(work.id, ArtworkUpdate(artist_id=other.id), self.db, self.user)
        self.assertEqual(edited.artist.id, other.id)

    async def test_optional_client(self):
        work = await create_artwork(self.body, self.db, self.user)
        body = SaleCreate(artwork_id=work.id, sold_price=100)
        with self.assertRaises(HTTPException):
            await create_sale(body.model_copy(update={"client_id": 999}), self.db, self.user)
        sale = await create_sale(body, self.db, self.user)
        self.assertIsNone(sale.client_name)
        self.assertIsNone(sale.client_id)
        self.assertEqual((await self.db.get(Artwork, work.id)).status, ArtworkStatus.sold)
        self.assertFalse(list(await self.db.scalars(select(Client))))
        csv = await export_sales(None, None, self.db, self.user)
        self.assertIn("Художник;;100", csv.body.decode())
        await cancel_sale(sale.id, self.db, self.user)
        client = Client(name="Покупатель")
        self.db.add(client)
        await self.db.commit()
        body.client_id = client.id
        self.assertEqual((await create_sale(body, self.db, self.user)).client_name, client.name)
