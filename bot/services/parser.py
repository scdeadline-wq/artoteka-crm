"""Парсер свободного текстового описания работы через LLM (MixRoute).

Извлекает структурированные поля (artist, title, year, technique, размеры, цена)
из произвольного русского текста или транскрипции голосового сообщения.
"""
from __future__ import annotations

import json
import math
import re

import httpx

from bot.config import settings
from bot.services import alerts, llm

PARSE_PROMPT = """Ты — парсер описаний произведений искусства для CRM галереи.
Получаешь свободный текст на русском (часто из голосового сообщения, могут быть ошибки распознавания).
Извлеки структурированные поля и верни ТОЛЬКО валидный JSON:

{
  "title": "Название работы или null",
  "artist_name": "Имя художника (Фамилия Имя) или null",
  "year": "Год как сказано: '2024', '2016-2017', '2000-е' или null",
  "technique": "Техника как сказано (напр. 'масло, холст') или null",
  "style_period": "Стиль/направление (импрессионизм, соц-арт, абстракция и т.п.) или null",
  "width_cm": 60 или null,
  "height_cm": 80 или null,
  "sale_price": 180000 или null,
  "edition": "Тираж '12/50' или null",
  "location": "Место хранения или null",
  "description": "Если в речи есть развёрнутое описание сюжета/композиции — сюда. Иначе null.",
  "notes": "Прочее что не легло в поля выше или null"
}

Не выдумывай. Если поля нет в описании — null. Размеры могут говорить как '80 на 60', '80x60', 'восемьдесят на шестьдесят' — нормализуй в числа. Принято писать высота × ширина: первое число — height_cm, второе — width_cm."""


def _manual_fields(text: str, separator: str) -> dict:
    if text.count(separator) != 1 or "\n" in text:
        return {}
    artist, title = (part.strip() for part in text.split(separator))
    if not artist or not title:
        return {}
    return {"artist_name": artist, "title": title}


async def parse_description(text: str) -> dict:
    """При сбое AI оставляем возможность заполнить превью вручную."""
    text = text.strip()
    if not text:
        return {}
    if "|" in text:
        return _manual_fields(text, "|")

    pair = _manual_fields(text, ",")
    # Короткое описание «Имя Фамилия, Название» без года и размеров.
    if pair and re.fullmatch(r"[^\W\d_]+(?:[ -][^\W\d_]+){1,3}", pair["artist_name"]):
        if pair["title"].casefold() == "без названия":
            return pair

    if not settings.ai_api_key:
        return {}
    try:
        parsed = await _parse_ai(text)
        if not parsed:
            alerts.report("Разбор текста в MixRoute")
        return parsed
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError, AttributeError, OverflowError) as exc:
        alerts.report("Разбор текста в MixRoute", exc)
        return {}


async def _parse_ai(text: str) -> dict:
    raw = await llm.chat({
        "model": settings.parse_model,
        "messages": [
            {"role": "system", "content": PARSE_PROMPT},
            {"role": "user", "content": text},
        ],
        "max_tokens": 1500,
        "reasoning_effort": "none",
    }, timeout=30.0)
    data = json.loads(raw)
    if not isinstance(data, dict):
        return {}
    result = {}
    for key, value in data.items():
        if value is None or value == "":
            continue
        if key in ("sale_price", "height_cm", "width_cm"):
            if isinstance(value, bool) or not math.isfinite(float(value)):
                return {}
        elif key == "year" and type(value) is int:
            value = str(value)
        elif not isinstance(value, str):
            return {}
        result[key] = value
    return result
