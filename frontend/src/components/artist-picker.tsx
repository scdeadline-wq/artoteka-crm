"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Plus, X } from "lucide-react";
import type { Artist } from "@/lib/types";
import { nameKey, normSearch } from "@/lib/errors";

export interface ArtistValue {
  artist_id: number; // 0 — не выбран
  new_artist_name: string; // имя нового художника (создастся при сохранении)
}

interface Props {
  artists: Artist[];
  value: ArtistValue;
  onChange: (v: ArtistValue) => void;
  className?: string;
  placeholder?: string;
}

const MAX_SUGGESTIONS = 8;

/**
 * Поле «Художник» с автоподсказками: вводишь часть имени (в любом порядке слов,
 * ё/е не важны) — показываются совпадения из базы. Если точного совпадения нет —
 * пункт «Добавить нового». Если имя уже есть в базе, новый не предлагается (защита от дублей).
 */
export default function ArtistPicker({ artists, value, onChange, className = "", placeholder }: Props) {
  const selected = artists.find((a) => a.id === value.artist_id) || null;
  const [query, setQuery] = useState(selected?.name_ru ?? value.new_artist_name);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const boxRef = useRef<HTMLDivElement>(null);

  // Внешняя смена значения (AI-подстановка, загрузка списка художников) — синхронизируем
  // текст прямо в рендере. Сравниваем по ключу, а не строкой — иначе при наборе
  // съедается пробел между словами.
  const sig = `${selected?.id ?? ""}|${value.new_artist_name}`;
  const [syncedSig, setSyncedSig] = useState(sig);
  if (sig !== syncedSig) {
    setSyncedSig(sig);
    if (selected) {
      const k = nameKey(query);
      if (!k || (k !== nameKey(selected.name_ru) && k !== nameKey(selected.name_en))) {
        setQuery(selected.name_ru);
      }
    } else if (value.new_artist_name && query.trim() !== value.new_artist_name) {
      setQuery(value.new_artist_name);
    }
  }

  useEffect(() => {
    const onDoc = (e: MouseEvent) => {
      if (boxRef.current && !boxRef.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, []);

  const trimmed = query.trim();
  const exact = useMemo(() => {
    const k = nameKey(trimmed);
    if (!k) return null;
    return artists.find((a) => nameKey(a.name_ru) === k || nameKey(a.name_en) === k) || null;
  }, [artists, trimmed]);

  const suggestions = useMemo(() => {
    const words = normSearch(trimmed).split(" ").filter(Boolean);
    if (!words.length) return artists.slice(0, MAX_SUGGESTIONS);
    const hits = artists.filter((a) => {
      const hay = `${normSearch(a.name_ru)} ${normSearch(a.name_en)}`;
      return words.every((w) => hay.includes(w));
    });
    // Точное совпадение — первым.
    if (exact) hits.sort((a, b) => (a.id === exact.id ? -1 : b.id === exact.id ? 1 : 0));
    return hits.slice(0, MAX_SUGGESTIONS);
  }, [artists, trimmed, exact]);

  const canAddNew = !!trimmed && !exact;
  const options: ({ kind: "artist"; artist: Artist } | { kind: "new" })[] = [
    ...suggestions.map((artist) => ({ kind: "artist" as const, artist })),
    ...(canAddNew ? [{ kind: "new" as const }] : []),
  ];

  function pick(a: Artist) {
    setQuery(a.name_ru);
    onChange({ artist_id: a.id, new_artist_name: "" });
    setOpen(false);
  }

  function pickNew() {
    onChange({ artist_id: 0, new_artist_name: trimmed });
    setOpen(false);
  }

  function onType(text: string) {
    setQuery(text);
    setOpen(true);
    setActive(0);
    // Пока не выбрано из списка — считаем, что это новое имя; при сохранении
    // форма всё равно сверит его с базой (exact) и не создаст дубль.
    const k = nameKey(text.trim());
    const match = k
      ? artists.find((a) => nameKey(a.name_ru) === k || nameKey(a.name_en) === k)
      : undefined;
    onChange(match ? { artist_id: match.id, new_artist_name: "" } : { artist_id: 0, new_artist_name: text.trim() });
  }

  function onKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setOpen(true);
      setActive((i) => Math.min(i + 1, options.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((i) => Math.max(i - 1, 0));
    } else if (e.key === "Enter") {
      if (!open || !options.length) return;
      e.preventDefault();
      const opt = options[active];
      if (opt?.kind === "artist") pick(opt.artist);
      else if (opt?.kind === "new") pickNew();
    } else if (e.key === "Escape") {
      setOpen(false);
    }
  }

  const isNew = !value.artist_id && !!value.new_artist_name;

  return (
    <div ref={boxRef} className={`relative ${className}`}>
      <div className="relative">
        <input
          value={query}
          onChange={(e) => onType(e.target.value)}
          onFocus={() => setOpen(true)}
          onKeyDown={onKeyDown}
          placeholder={placeholder || "Начните вводить имя художника"}
          className={`w-full rounded-lg border px-3 py-2 pr-8 text-sm ${
            isNew ? "border-amber-300 bg-amber-50" : ""
          }`}
          autoComplete="off"
        />
        {query && (
          <button
            type="button"
            onClick={() => {
              setQuery("");
              onChange({ artist_id: 0, new_artist_name: "" });
              setOpen(true);
            }}
            className="absolute right-2 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600"
            aria-label="Очистить"
          >
            <X size={14} />
          </button>
        )}
      </div>
      {isNew && !open && (
        <p className="mt-1 text-xs text-amber-700">Новый художник — будет добавлен в базу при сохранении</p>
      )}
      {open && options.length > 0 && (
        <ul className="absolute z-20 mt-1 max-h-72 w-full overflow-auto rounded-lg border bg-white py-1 text-sm shadow-lg">
          {options.map((opt, i) => (
            <li key={opt.kind === "artist" ? opt.artist.id : "new"}>
              <button
                type="button"
                onMouseDown={(e) => e.preventDefault()}
                onMouseEnter={() => setActive(i)}
                onClick={() => (opt.kind === "artist" ? pick(opt.artist) : pickNew())}
                className={`flex w-full items-center gap-2 px-3 py-1.5 text-left ${
                  i === active ? "bg-gray-100" : ""
                }`}
              >
                {opt.kind === "artist" ? (
                  <>
                    <span className="text-gray-900">{opt.artist.name_ru}</span>
                    {opt.artist.name_en && (
                      <span className="text-xs text-gray-400">{opt.artist.name_en}</span>
                    )}
                  </>
                ) : (
                  <span className="flex items-center gap-1 text-amber-700">
                    <Plus size={14} /> Добавить нового художника «{trimmed}»
                  </span>
                )}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
