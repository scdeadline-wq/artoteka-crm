import type { Artist } from "@/lib/types";

type ApiError = { response?: { status?: number; data?: { detail?: unknown } } };

/** Текст ошибки API: detail бывает строкой, объектом {message} (409 дубль) или массивом (422). */
export function errorText(e: unknown, fallback: string): string {
  const detail = (e as ApiError)?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (detail && typeof detail === "object" && "message" in detail) {
    return String((detail as { message: unknown }).message);
  }
  if (Array.isArray(detail) && detail[0]?.msg) return String(detail[0].msg);
  return fallback;
}

/** 409 от POST/PUT /artists — такой художник уже есть; возвращает существующего. */
export function duplicateArtist(e: unknown): Artist | null {
  const err = e as ApiError;
  const detail = err?.response?.data?.detail;
  if (err?.response?.status === 409 && detail && typeof detail === "object" && "artist" in detail) {
    return (detail as { artist: Artist }).artist;
  }
  return null;
}

/** Ключ сравнения имён — как на бэке (artists.name_key): регистр, ё/е, пунктуация, порядок слов. */
export function nameKey(name: string | null | undefined): string {
  if (!name) return "";
  return name
    .toLowerCase()
    .replace(/ё/g, "е")
    .replace(/[^\p{L}\p{N}\s]/gu, " ")
    .split(/\s+/)
    .filter(Boolean)
    .sort()
    .join(" ");
}

/** Нормализация для поиска подстрокой. */
export function normSearch(s: string | null | undefined): string {
  return (s || "").toLowerCase().replace(/ё/g, "е").replace(/\s+/g, " ").trim();
}
