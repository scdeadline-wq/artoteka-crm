import enum
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    String, Text, Enum, ForeignKey, Integer, Numeric,
    Boolean, DateTime, Date, Table, Column, func,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class ArtworkStatus(str, enum.Enum):
    draft = "draft"
    review = "review"
    for_sale = "for_sale"
    reserved = "reserved"
    sold = "sold"
    collection = "collection"
    on_exhibition = "on_exhibition"


# Many-to-many: artwork <-> technique
artwork_techniques = Table(
    "artwork_techniques",
    Base.metadata,
    Column("artwork_id", Integer, ForeignKey("artworks.id", ondelete="CASCADE"), primary_key=True),
    Column("technique_id", Integer, ForeignKey("techniques.id", ondelete="CASCADE"), primary_key=True),
)


# Основной автор остаётся в artist_id для совместимости с импортом и ботом.
artwork_coauthors = Table(
    "artwork_coauthors",
    Base.metadata,
    Column("artwork_id", Integer, ForeignKey("artworks.id", ondelete="CASCADE"), primary_key=True),
    Column("artist_id", Integer, ForeignKey("artists.id"), primary_key=True, index=True),
)


class Artwork(Base):
    __tablename__ = "artworks"

    id: Mapped[int] = mapped_column(primary_key=True)
    inventory_number: Mapped[int] = mapped_column(Integer, unique=True, index=True)
    title: Mapped[str | None] = mapped_column(String(500), default=None)
    artist_id: Mapped[int] = mapped_column(ForeignKey("artists.id"))
    year: Mapped[int | None] = mapped_column(Integer, default=None)  # для фильтров/сортировки (начало интервала)
    year_text: Mapped[str | None] = mapped_column(String(50), default=None)  # как ввели: "2016-2017", "2000-е"
    edition: Mapped[str | None] = mapped_column(String(100), default=None)
    description: Mapped[str | None] = mapped_column(Text, default=None)
    condition: Mapped[str | None] = mapped_column(Text, default=None)
    provenance: Mapped[str | None] = mapped_column(Text, default=None)  # биография работы: коллекции, выставки, каталоги
    style_period: Mapped[str | None] = mapped_column(Text, default=None)
    has_expertise: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[ArtworkStatus] = mapped_column(Enum(ArtworkStatus), default=ArtworkStatus.draft, index=True)
    # Хранение — выпадающие справочники (admin ведёт, менеджер выбирает). См. StorageOption.
    warehouse_id: Mapped[int | None] = mapped_column(ForeignKey("storage_options.id", ondelete="SET NULL"), default=None)  # склад/адрес
    rack_id: Mapped[int | None] = mapped_column(ForeignKey("storage_options.id", ondelete="SET NULL"), default=None)       # стеллаж
    shelf_id: Mapped[int | None] = mapped_column(ForeignKey("storage_options.id", ondelete="SET NULL"), default=None)      # полка
    width_cm: Mapped[float | None] = mapped_column(Numeric(8, 1), default=None)
    height_cm: Mapped[float | None] = mapped_column(Numeric(8, 1), default=None)
    purchase_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), default=None)
    sale_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), default=None)
    currency: Mapped[str] = mapped_column(String(3), default="USD", server_default="USD")  # валюта цен работы
    notes: Mapped[str | None] = mapped_column(Text, default=None)  # внутренний комментарий сотрудников — НЕ в PDF и не в публичные подборки
    room_id: Mapped[int | None] = mapped_column(ForeignKey("rooms.id", ondelete="SET NULL"), default=None, index=True)
    is_framed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    reserved_client_id: Mapped[int | None] = mapped_column(ForeignKey("clients.id", ondelete="SET NULL"), default=None)
    reserved_until: Mapped[date | None] = mapped_column(Date, default=None)
    reserve_note: Mapped[str | None] = mapped_column(String(500), default=None)
    # Выставка с точными сроками (статус on_exhibition) — по аналогии с резервом
    exhibition_from: Mapped[date | None] = mapped_column(Date, default=None)
    exhibition_to: Mapped[date | None] = mapped_column(Date, default=None)
    exhibition_place: Mapped[str | None] = mapped_column(String(500), default=None)
    tags: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list, server_default="{}")
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None, index=True)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), default=None)  # кто внёс работу
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    artist: Mapped["Artist"] = relationship(back_populates="artworks")
    coauthors: Mapped[list["Artist"]] = relationship(
        secondary=artwork_coauthors, lazy="selectin", order_by="Artist.id"
    )

    @property
    def artists(self) -> list["Artist"]:
        return [self.artist, *self.coauthors]

    @property
    def artist_names(self) -> str:
        return ", ".join(a.name_ru for a in self.artists)

    techniques: Mapped[list["Technique"]] = relationship(secondary=artwork_techniques)
    images: Mapped[list["Image"]] = relationship(back_populates="artwork", cascade="all, delete-orphan")
    attachments: Mapped[list["ArtworkAttachment"]] = relationship(back_populates="artwork", cascade="all, delete-orphan")
    room: Mapped["Room | None"] = relationship(back_populates="artworks")
    warehouse: Mapped["StorageOption | None"] = relationship(foreign_keys=[warehouse_id])
    rack: Mapped["StorageOption | None"] = relationship(foreign_keys=[rack_id])
    shelf: Mapped["StorageOption | None"] = relationship(foreign_keys=[shelf_id])
    # selectin: подгружается всегда, чтобы ArtworkOut не падал в async (MissingGreenlet)
    created_by: Mapped["User | None"] = relationship(foreign_keys=[created_by_id], lazy="selectin")


class Image(Base):
    __tablename__ = "images"

    id: Mapped[int] = mapped_column(primary_key=True)
    artwork_id: Mapped[int] = mapped_column(ForeignKey("artworks.id", ondelete="CASCADE"))
    url: Mapped[str] = mapped_column(String(500))
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    is_internal: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")  # внутреннее фото (сертификат, оборот) — не в клиентский PDF
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    artwork: Mapped["Artwork"] = relationship(back_populates="images")
