import json
import logging
import re

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.services import llm
from app.database import get_db
from app.sorting import surname_expr
from app.auth import get_current_user, require_admin
from app.models import Artist, User
from app.schemas.artist import ArtistCreate, ArtistUpdate, ArtistOut

router = APIRouter()
log = logging.getLogger(__name__)


@router.get("/", response_model=list[ArtistOut])
async def list_artists(
    q: str | None = None,
    is_group: bool | None = None,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    # По фамилии = последнее слово name_ru (данные в формате «Имя Фамилия»).
    stmt = select(Artist).order_by(surname_expr(Artist.name_ru), Artist.name_ru)
    if q:
        from app.api.artworks import _escape_like
        q_like = f"%{_escape_like(q)}%"
        stmt = stmt.where(
            Artist.name_ru.ilike(q_like, escape="\\") | Artist.name_en.ilike(q_like, escape="\\")
        )
    if is_group is not None:
        stmt = stmt.where(Artist.is_group == is_group)
    return (await db.execute(stmt)).scalars().all()


def name_key(name: str | None) -> str:
    """Ключ для сравнения имён: регистр, ё/е, пунктуация, лишние пробелы и порядок
    слов не важны — «Смирнов  Алексей» == «алексей смирнов» == «Алексей Смирнов.»"""
    if not name:
        return ""
    s = name.lower().replace("ё", "е")
    s = re.sub(r"[^\w\s]", " ", s)
    return " ".join(sorted(s.split()))


async def find_duplicate(
    db: AsyncSession, names: list[str | None], exclude_id: int | None = None
) -> Artist | None:
    keys = {k for k in (name_key(n) for n in names) if k}
    if not keys:
        return None
    for a in (await db.execute(select(Artist))).scalars().all():
        if a.id == exclude_id:
            continue
        if name_key(a.name_ru) in keys or name_key(a.name_en) in keys:
            return a
    return None


def _duplicate_error(existing: Artist) -> HTTPException:
    # detail — объект: фронт и бот берут из него id и подставляют существующего художника
    return HTTPException(status_code=409, detail={
        "message": f"Художник «{existing.name_ru}» уже есть в базе",
        "artist": ArtistOut.model_validate(existing).model_dump(),
    })


@router.post("/", response_model=ArtistOut, status_code=201)
async def create_artist(
    body: ArtistCreate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    body.name_ru = body.name_ru.strip()
    if not body.name_ru:
        raise HTTPException(status_code=400, detail="Имя художника пустое")
    dup = await find_duplicate(db, [body.name_ru, body.name_en])
    if dup:
        raise _duplicate_error(dup)
    artist = Artist(**body.model_dump())
    db.add(artist)
    await db.commit()
    await db.refresh(artist)
    return artist


@router.get("/{artist_id}/", response_model=ArtistOut)
async def get_artist(
    artist_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    artist = await db.get(Artist, artist_id)
    if not artist:
        raise HTTPException(status_code=404, detail="Artist not found")
    return artist


@router.put("/{artist_id}/", response_model=ArtistOut)
async def update_artist(
    artist_id: int,
    body: ArtistUpdate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    artist = await db.get(Artist, artist_id)
    if not artist:
        raise HTTPException(status_code=404, detail="Artist not found")
    data = body.model_dump(exclude_unset=True)
    if "name_ru" in data or "name_en" in data:
        dup = await find_duplicate(
            db, [data.get("name_ru"), data.get("name_en")], exclude_id=artist.id
        )
        if dup:
            raise _duplicate_error(dup)
    for key, value in data.items():
        setattr(artist, key, value)
    await db.commit()
    await db.refresh(artist)
    return artist


TRANSLATE_PROMPT = """Ты переводишь имена художников с русского на английский для каталога галереи.

Правила:
- Известный художник (есть в Wikipedia) → официальное английское имя как в Wikipedia (например «Дмитрий Пригов» → «Dmitri Prigov», «Пабло Пикассо» → «Pablo Picasso», «Виктор Пивоваров» → «Viktor Pivovarov»).
- Малоизвестный → стандартная транслитерация (BGN/PCGN). Русские отчества опускай.
- Уже на латинице (например «Dariel D.») → возвращай как есть.
- Скобки сохраняй: «Алексей Смирнов (фон Раух)» → «Aleksey Smirnov (von Rauch)».
- Запись с запятой (группа авторов) — переводи каждое имя, запятую сохрани: «Andrey Monastyrsky, Vladimir Zakharov».
- «Неизвестный автор» → «Unknown artist».
- НЕ выдумывай. Если не уверен в Wikipedia-варианте — просто транслитерируй.

Верни ТОЛЬКО JSON-массив (никаких комментариев и markdown):
[{"id": 1, "name_en": "..."}, ...]
"""


async def _translate_batch(items: list[dict]) -> list[dict]:
    data = await llm.chat({
        "model": settings.ai_model,
        "messages": [
            {"role": "system", "content": TRANSLATE_PROMPT},
            {"role": "user", "content": json.dumps(items, ensure_ascii=False)},
        ],
        "max_tokens": 4000,
    }, timeout=120.0)
    content = llm.text_of(data)
    return json.loads(content)


BIO_PROMPT = """Ты заполняешь биографии художников для каталога галереи.

Я дам JSON с русским и английским именем. Для каждого художника верни биографию на русском.

Что писать:
- Годы жизни / даты рождения
- Учебное заведение, школа, направление
- Стиль / творческая манера
- Известные работы, выставки, музейные коллекции, награды
- Связи с другими художниками или арт-движениями

Когда писать:
- Если знаешь хотя бы 2-3 КОНКРЕТНЫХ факта — пиши, даже коротко (2-3 предложения), это полезно для каталога.
- Если ничего конкретного не знаешь и пришлось бы выдумывать — bio: null.

Чего НЕ делать:
- НЕ выдумывай конкретные даты, названия работ, биографические факты.
- НЕ пиши «возможно», «вероятно», «по некоторым данным», «(предположительно)».
- НЕ пиши воду без конкретики: «известный художник», «талантливый мастер», «значимый автор».
- НЕ повторяй имя в начале bio.

Верни ТОЛЬКО JSON-массив (никакого markdown):
[{"id": 1, "bio": "..."}, {"id": 2, "bio": null}, ...]
"""

ENRICH_BIO_PROMPT = """Ты заполняешь биографии художников по результатам веб-поиска.

Тебе дадут JSON: для каждого художника — имя и сниппеты (заголовок + текст) из поисковика.
На основе этих сниппетов напиши биографию на русском (2-4 предложения):
- Годы жизни / годы творчества
- Школа, направление, стиль
- Известные работы, выставки, коллекции
- Связи с движениями

Правила:
- Опирайся ТОЛЬКО на сниппеты. Не добавляй фактов от себя.
- Если в сниппетах нет информации о конкретном художнике (поиск нашёл что-то другое) — bio: null.
- Если сниппеты противоречат друг другу — выбирай согласованную версию или null.
- Не пиши «согласно поиску», «по данным интернета», «возможно».
- Не повторяй имя в начале bio.

Верни ТОЛЬКО JSON-массив:
[{"id": 1, "bio": "..."}, {"id": 2, "bio": null}, ...]
"""


async def _fill_bio_batch(items: list[dict]) -> list[dict]:
    data = await llm.chat({
        "model": settings.ai_model,
        "messages": [
            {"role": "system", "content": BIO_PROMPT},
            {"role": "user", "content": json.dumps(items, ensure_ascii=False)},
        ],
        "max_tokens": 6000,
    }, timeout=180.0)
    content = llm.text_of(data)
    return json.loads(content)


@router.post("/fill-bios/")
async def fill_bios(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
) -> dict:
    """Заполняет bio через Claude у всех артистов с пустым bio. Только admin."""
    if not llm.configured():
        raise HTTPException(status_code=500, detail="AI API key not configured")

    artists = (await db.execute(
        select(Artist).where(or_(Artist.bio.is_(None), Artist.bio == ""))
    )).scalars().all()

    if not artists:
        return {"updated": 0, "skipped_unknown": 0, "total_pending": 0}

    by_id = {a.id: a for a in artists}
    items = [
        {"id": a.id, "name_ru": a.name_ru, "name_en": a.name_en or None}
        for a in artists
    ]

    updated = 0
    skipped = 0
    BATCH = 20
    for i in range(0, len(items), BATCH):
        batch = items[i:i + BATCH]
        try:
            results = await _fill_bio_batch(batch)
        except Exception as e:
            log.exception("bio batch failed: %s", e)
            continue
        for r in results:
            artist = by_id.get(r.get("id"))
            if not artist:
                continue
            bio = r.get("bio")
            if bio:
                artist.bio = bio.strip()
                updated += 1
            else:
                skipped += 1
        await db.commit()

    return {
        "updated": updated,
        "skipped_unknown": skipped,
        "total_pending": len(items),
    }


SEARCHAPI_TEXT_URL = "https://www.searchapi.io/api/v1/search"


async def _text_search(query: str) -> list[dict]:
    """Поиск в Google через SearchAPI.io. Возвращает organic_results (top 5)."""
    if not settings.searchapi_key:
        return []
    async with httpx.AsyncClient(timeout=15.0) as client:
        try:
            r = await client.get(
                SEARCHAPI_TEXT_URL,
                params={
                    "engine": "google",
                    "q": query,
                    "api_key": settings.searchapi_key,
                    "num": 5,
                },
            )
            r.raise_for_status()
            data = r.json()
        except Exception as e:
            log.warning("text search failed for %r: %s", query, e)
            return []
    return [
        {"title": x.get("title"), "snippet": x.get("snippet"), "source": x.get("displayed_link")}
        for x in (data.get("organic_results") or [])[:5]
    ]


async def _search_artist_snippets(artist: Artist) -> list[dict]:
    """Сниппеты для одного артиста: имя + 'художник биография'."""
    name = artist.name_ru.strip()
    return await _text_search(f"{name} художник биография")


@router.post("/enrich-bios-with-search/")
async def enrich_bios_with_search(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
) -> dict:
    """Для всех артистов с пустым bio: Google-поиск + Claude. Только admin."""
    if not llm.configured():
        raise HTTPException(status_code=500, detail="AI API key not configured")
    if not settings.searchapi_key:
        raise HTTPException(status_code=500, detail="SearchAPI not configured")

    artists = (await db.execute(
        select(Artist).where(or_(Artist.bio.is_(None), Artist.bio == ""))
    )).scalars().all()
    if not artists:
        return {"updated": 0, "no_results": 0, "total_pending": 0}

    # Параллельный поиск (по 5 одновременно)
    import asyncio
    semaphore = asyncio.Semaphore(5)

    async def fetch(a: Artist) -> tuple[Artist, list[dict]]:
        async with semaphore:
            return a, await _search_artist_snippets(a)

    pairs = await asyncio.gather(*(fetch(a) for a in artists))

    # В Claude отправляем только тех, для кого есть сниппеты
    items = []
    no_results = 0
    for artist, snippets in pairs:
        if not snippets:
            no_results += 1
            continue
        items.append({
            "id": artist.id,
            "name_ru": artist.name_ru,
            "name_en": artist.name_en,
            "snippets": snippets,
        })

    by_id = {a.id: a for a in artists}
    updated = 0
    BATCH = 10
    for i in range(0, len(items), BATCH):
        batch = items[i:i + BATCH]
        try:
            data = await llm.chat({
                "model": settings.ai_model,
                "messages": [
                    {"role": "system", "content": ENRICH_BIO_PROMPT},
                    {"role": "user", "content": json.dumps(batch, ensure_ascii=False)},
                ],
                "max_tokens": 6000,
            }, timeout=240.0)
            content = llm.text_of(data)
            results = json.loads(content)
        except Exception as e:
            log.exception("enrich batch failed: %s", e)
            continue
        for r in results:
            artist = by_id.get(r.get("id"))
            bio = (r.get("bio") or "").strip()
            if artist and bio:
                artist.bio = bio
                updated += 1
        await db.commit()

    return {
        "updated": updated,
        "no_results": no_results,
        "total_pending": len(artists),
        "snippets_found": len(items),
    }


@router.post("/translate-names/")
async def translate_names(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
) -> dict:
    """Заполняет name_en у всех артистов с пустым name_en (через Claude). Только admin."""
    if not llm.configured():
        raise HTTPException(status_code=500, detail="AI API key not configured")

    artists = (await db.execute(
        select(Artist).where(or_(Artist.name_en.is_(None), Artist.name_en == ""))
    )).scalars().all()

    if not artists:
        return {"updated": 0, "total_pending": 0}

    by_id = {a.id: a for a in artists}
    items = [{"id": a.id, "name_ru": a.name_ru} for a in artists]

    updated = 0
    BATCH = 30
    for i in range(0, len(items), BATCH):
        batch = items[i:i + BATCH]
        try:
            results = await _translate_batch(batch)
        except Exception as e:
            log.exception("translate batch failed: %s", e)
            continue
        for r in results:
            artist = by_id.get(r.get("id"))
            name_en = (r.get("name_en") or "").strip()
            if artist and name_en:
                artist.name_en = name_en
                updated += 1
        await db.commit()

    return {"updated": updated, "total_pending": len(items)}
