"use client";

import { useRef } from "react";
import { Plus, Trash2 } from "lucide-react";
import ArtistPicker, { type ArtistValue } from "./artist-picker";
import type { Artist } from "@/lib/types";
import { duplicateArtist } from "@/lib/errors";
import api from "@/lib/api";

export interface Coauthor extends ArtistValue {
  key: string;
}

export async function resolveArtists(primary: ArtistValue, others: Coauthor[]) {
  const ids = new Set<number>();
  for (const value of [primary, ...others]) {
    if (value.artist_id) {
      ids.add(value.artist_id);
      continue;
    }
    const name_ru = value.new_artist_name.trim();
    if (!name_ru) continue;
    try {
      const { data } = await api.post<Artist>("/artists", { name_ru });
      ids.add(data.id);
    } catch (e) {
      const existing = duplicateArtist(e);
      if (!existing) throw e;
      ids.add(existing.id);
    }
  }
  const [artist_id, ...coauthor_ids] = ids;
  if (!artist_id) throw new Error("no-artist");
  return { artist_id, coauthor_ids };
}

export function Coauthors({ artists, value, onChange }: {
  artists: Artist[];
  value: Coauthor[];
  onChange: (next: Coauthor[]) => void;
}) {
  const nextKey = useRef(0);
  return (
    <div className="mt-2 space-y-2">
      {value.map((item, i) => (
        <div key={item.key} className="flex items-start gap-2">
          <ArtistPicker
            className="min-w-0 flex-1"
            artists={artists}
            placeholder="Имя соавтора"
            value={item}
            onChange={(v) => onChange(value.map((row) => row === item ? { ...row, ...v } : row))}
          />
          <button type="button" className="p-2 text-gray-500 hover:text-red-600"
            aria-label={`Убрать соавтора ${i + 1}`}
            onClick={() => onChange(value.filter((row) => row !== item))}>
            <Trash2 size={16} />
          </button>
        </div>
      ))}
      <button type="button" className="flex items-center gap-1 text-sm text-blue-600 hover:underline"
        onClick={() => onChange([...value, { key: "new-" + nextKey.current++, artist_id: 0, new_artist_name: "" }])}>
        <Plus size={14} /> Добавить соавтора
      </button>
    </div>
  );
}
