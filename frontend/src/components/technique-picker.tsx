"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Check, Loader2, Plus, X } from "lucide-react";
import type { Technique } from "@/lib/types";
import { normSearch } from "@/lib/errors";

// Базовый перечень: основа + материал. Клик собирает строку вида «Холст, масло».
const BASES = ["Холст", "Бумага", "Картон", "Дерево", "Металл", "Стекло"];
const MATERIALS = [
  "Масло", "Акрил", "Темпера", "Акварель", "Гуашь", "Пастель",
  "Карандаш", "Тушь", "Уголь", "Смешанная техника",
];
const MAX_SUGGESTIONS = 8;

interface Props {
  techniques: Technique[];
  selectedIds: number[];
  onChange: (ids: number[]) => void;
  /** Создать технику в справочнике (бэк вернёт существующую, если такая уже есть). */
  onCreate: (name: string) => Promise<Technique>;
}

function splitParts(text: string): string[] {
  return text.split(",").map((p) => p.trim()).filter(Boolean);
}

function joinParts(parts: string[]): string {
  return parts
    .map((p, i) => (i === 0 ? p.charAt(0).toUpperCase() + p.slice(1) : p.toLowerCase()))
    .join(", ");
}

export default function TechniquePicker({ techniques, selectedIds, onChange, onCreate }: Props) {
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [creating, setCreating] = useState(false);
  const [showAll, setShowAll] = useState(false);
  const boxRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onDoc = (e: MouseEvent) => {
      if (boxRef.current && !boxRef.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, []);

  const selected = selectedIds
    .map((id) => techniques.find((t) => t.id === id))
    .filter((t): t is Technique => !!t);

  const trimmed = query.trim().replace(/,\s*$/, "");
  const exact = techniques.find((t) => normSearch(t.name) === normSearch(trimmed)) || null;

  const suggestions = useMemo(() => {
    // Каждое слово запроса должно встречаться в названии: «масло холст» найдёт «Холст, масло».
    const words = normSearch(trimmed).replace(/,/g, " ").split(" ").filter(Boolean);
    if (!words.length) return [];
    const hits = techniques.filter((t) => {
      const hay = normSearch(t.name);
      return words.every((w) => hay.includes(w));
    });
    if (exact) hits.sort((a, b) => (a.id === exact.id ? -1 : b.id === exact.id ? 1 : 0));
    return hits.slice(0, MAX_SUGGESTIONS);
  }, [techniques, trimmed, exact]);

  const options: ({ kind: "tech"; tech: Technique } | { kind: "new" })[] = [
    ...suggestions.map((tech) => ({ kind: "tech" as const, tech })),
    ...(trimmed && !exact ? [{ kind: "new" as const }] : []),
  ];

  function add(id: number) {
    if (!selectedIds.includes(id)) onChange([...selectedIds, id]);
    setQuery("");
    setOpen(false);
    setActive(0);
  }

  async function addNew() {
    if (!trimmed || creating) return;
    setCreating(true);
    try {
      const tech = await onCreate(joinParts(splitParts(trimmed)));
      add(tech.id);
    } finally {
      setCreating(false);
    }
  }

  function toggleQuick(word: string, isBase: boolean) {
    const parts = splitParts(query);
    const has = parts.findIndex((p) => normSearch(p) === normSearch(word));
    if (has >= 0) parts.splice(has, 1);
    else if (isBase) {
      // Основа одна и всегда первой.
      const rest = parts.filter((p) => !BASES.some((b) => normSearch(b) === normSearch(p)));
      parts.splice(0, parts.length, word, ...rest);
    } else parts.push(word);
    setQuery(joinParts(parts));
    setOpen(true);
    setActive(0);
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
      e.preventDefault();
      const opt = options[active];
      if (opt?.kind === "tech") add(opt.tech.id);
      else if (opt?.kind === "new") void addNew();
    } else if (e.key === "Escape") {
      setOpen(false);
    }
  }

  const inQuery = (w: string) => splitParts(query).some((p) => normSearch(p) === normSearch(w));
  const quickBtn = (w: string, isBase: boolean) => (
    <button
      key={w}
      type="button"
      onClick={() => toggleQuick(w, isBase)}
      className={`rounded-full px-2.5 py-1 text-xs transition-colors ${
        inQuery(w) ? "bg-blue-600 text-white" : "bg-gray-100 text-gray-600 hover:bg-gray-200"
      }`}
    >
      {w}
    </button>
  );

  const grouped = techniques.reduce<Record<string, Technique[]>>((acc, t) => {
    const cat = t.category || "Прочее";
    (acc[cat] = acc[cat] || []).push(t);
    return acc;
  }, {});

  return (
    <div ref={boxRef} className="space-y-2">
      {/* Выбранные */}
      {selected.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {selected.map((t) => (
            <span
              key={t.id}
              className="flex items-center gap-1 rounded-full bg-gray-900 px-2.5 py-1 text-xs text-white"
            >
              {t.name}
              <button
                type="button"
                onClick={() => onChange(selectedIds.filter((id) => id !== t.id))}
                aria-label={`Убрать ${t.name}`}
                className="text-gray-300 hover:text-white"
              >
                <X size={12} />
              </button>
            </span>
          ))}
        </div>
      )}

      {/* Быстрый выбор: основа + материал — над полем, чтобы подсказки его не перекрывали */}
      <div className="space-y-1.5">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="w-16 text-[10px] font-semibold uppercase text-gray-400">Основа</span>
          {BASES.map((w) => quickBtn(w, true))}
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="w-16 text-[10px] font-semibold uppercase text-gray-400">Материал</span>
          {MATERIALS.map((w) => quickBtn(w, false))}
        </div>
      </div>

      {/* Поиск / ввод своей */}
      <div className="relative">
        <div className="flex gap-2">
          <input
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setOpen(true);
              setActive(0);
            }}
            onFocus={() => setOpen(true)}
            onKeyDown={onKeyDown}
            placeholder="Начните вводить: «масло», «бумага, акварель»…"
            className="flex-1 rounded-lg border px-3 py-2 text-sm"
            autoComplete="off"
          />
          <button
            type="button"
            onClick={() => (exact ? add(exact.id) : void addNew())}
            disabled={!trimmed || creating}
            className="flex items-center gap-1 rounded-lg border px-3 py-2 text-sm text-gray-700 hover:bg-gray-50 disabled:opacity-50"
          >
            {creating ? <Loader2 size={14} className="animate-spin" /> : <Plus size={14} />}
            Добавить
          </button>
        </div>
        {open && options.length > 0 && (
          <ul className="absolute z-20 mt-1 max-h-64 w-full overflow-auto rounded-lg border bg-white py-1 text-sm shadow-lg">
            {options.map((opt, i) => (
              <li key={opt.kind === "tech" ? opt.tech.id : "new"}>
                <button
                  type="button"
                  onMouseDown={(e) => e.preventDefault()}
                  onMouseEnter={() => setActive(i)}
                  onClick={() => (opt.kind === "tech" ? add(opt.tech.id) : void addNew())}
                  className={`flex w-full items-center gap-2 px-3 py-1.5 text-left ${
                    i === active ? "bg-gray-100" : ""
                  }`}
                >
                  {opt.kind === "tech" ? (
                    <>
                      {selectedIds.includes(opt.tech.id) && <Check size={12} className="text-green-600" />}
                      <span>{opt.tech.name}</span>
                      {opt.tech.category && (
                        <span className="text-xs text-gray-400">{opt.tech.category}</span>
                      )}
                    </>
                  ) : (
                    <span className="flex items-center gap-1 text-amber-700">
                      <Plus size={14} /> Добавить свою: «{joinParts(splitParts(trimmed))}»
                    </span>
                  )}
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      <button
        type="button"
        onClick={() => setShowAll((v) => !v)}
        className="text-xs text-gray-400 underline hover:text-gray-600"
      >
        {showAll ? "Скрыть справочник" : "Весь справочник техник"}
      </button>
      {showAll && (
        <div className="max-h-48 space-y-2 overflow-y-auto rounded-lg border p-3">
          {Object.entries(grouped).map(([cat, techs]) => (
            <div key={cat}>
              <p className="mb-1 text-[10px] font-semibold uppercase text-gray-400">{cat}</p>
              <div className="flex flex-wrap gap-1.5">
                {techs.map((t) => (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() =>
                      onChange(
                        selectedIds.includes(t.id)
                          ? selectedIds.filter((x) => x !== t.id)
                          : [...selectedIds, t.id]
                      )
                    }
                    className={`rounded-full px-2.5 py-1 text-xs ${
                      selectedIds.includes(t.id)
                        ? "bg-gray-900 text-white"
                        : "bg-gray-100 text-gray-600 hover:bg-gray-200"
                    }`}
                  >
                    {t.name}
                  </button>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
