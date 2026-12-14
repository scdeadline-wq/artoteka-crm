"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Send, ShieldCheck } from "lucide-react";
import api from "@/lib/api";
import { errorText } from "@/lib/errors";

type Entry = { telegram_id: number; name: string; admin: boolean };
type Change = { action: "add"; id: number; name: string } | { action: "remove"; id: number };

export default function TelegramAccess() {
  const cache = useQueryClient();
  const [id, setId] = useState("");
  const [name, setName] = useState("");
  const [notice, setNotice] = useState("");
  const queryKey = ["telegram-access"];
  const list = useQuery({
    queryKey,
    queryFn: async () => (await api.get<Entry[]>("/telegram-access/")).data,
  });
  const change = useMutation({
    mutationFn: (v: Change) => v.action === "add"
      ? api.post("/telegram-access/", { telegram_id: v.id, name: v.name })
      : api.delete(`/telegram-access/${v.id}/`),
    onMutate: () => setNotice(""),
    onSuccess: async (_, v) => {
      if (v.action === "add") {
        setId("");
        setName("");
      }
      setNotice(v.action === "add" ? `Доступ выдан для ID ${v.id}` : `Доступ отозван для ID ${v.id}`);
      await cache.invalidateQueries({ queryKey });
    },
    onError: () => cache.invalidateQueries({ queryKey }),
  });
  const valid = /^[1-9]\d{0,15}$/.test(id) && Number(id) < 2 ** 52;
  return (
    <section className="mt-6 rounded-xl bg-white p-5 shadow-sm">
      <h2 className="flex items-center gap-2 text-lg font-semibold text-gray-900">
        <Send size={18} className="text-blue-600" /> Доступ к Telegram-боту
      </h2>
      <p className="mt-1 text-sm text-gray-500">
        Сотрудник может работать с каталогом, добавлять клиентов и оформлять продажи без входа в CRM.
        Чтобы узнать свой ID, отправьте боту /start с аккаунта сотрудника.
      </p>
      <form className="my-4 grid gap-3 sm:grid-cols-[1fr_1fr_auto] sm:items-end"
        onSubmit={(e) => {
          e.preventDefault();
          if (!valid || change.isPending || !list.isSuccess) return;
          change.mutate({ action: "add", id: Number(id), name: name.trim() });
        }}>
        <label className="text-xs text-gray-600">Telegram ID
          <input required inputMode="numeric" autoComplete="off" placeholder="Только цифры"
            value={id} disabled={change.isPending} onChange={(e) => setId(e.target.value.trim())}
            className="mt-1 block w-full rounded-lg border px-3 py-2 text-sm text-gray-900" />
        </label>
        <label className="text-xs text-gray-600">Имя сотрудника (необязательно)
          <input value={name} maxLength={200} disabled={change.isPending} onChange={(e) => setName(e.target.value)}
            className="mt-1 block w-full rounded-lg border px-3 py-2 text-sm text-gray-900" />
        </label>
        <button disabled={!valid || change.isPending || !list.isSuccess}
          className="rounded-lg bg-gray-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-50">
          Выдать доступ
        </button>
      </form>
      {id && !valid && <p role="alert" className="text-sm text-red-700">Проверьте ID. Введите цифры без пробелов и знака №.</p>}
      {change.isError && <p role="alert" className="text-sm text-red-700">{errorText(change.error, "Не удалось изменить доступ")}</p>}
      {notice && <p role="status" className="mb-2 text-sm text-green-700">{notice}</p>}
      {list.isLoading && <p className="text-sm text-gray-500">Загрузка…</p>}
      {list.isError && <p className="text-sm text-red-700">Список недоступен. <button onClick={() => list.refetch()} className="underline">Повторить</button></p>}
      {list.isSuccess && !list.data.length && <p className="text-sm text-gray-500">Доступ пока никому не выдан.</p>}
      <ul className="divide-y divide-gray-100">
        {list.data?.map((row) => (
          <li key={row.telegram_id} className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm">
            <div className="min-w-0">
              <div className="break-words font-medium">{row.name || (row.admin ? "Администратор бота" : "Сотрудник")}</div>
              <div className="text-xs tabular-nums text-gray-500">ID {row.telegram_id}</div>
            </div>
            {row.admin ? <span className="flex items-center gap-1 text-xs text-gray-500"><ShieldCheck size={15} /> Защищён</span> :
              <button disabled={change.isPending || !list.isSuccess} className="rounded-lg px-3 py-2 text-red-600 hover:bg-red-50 disabled:opacity-50"
                onClick={() => {
                  if (confirm(`Отозвать доступ к боту для ${row.name || "сотрудника"} (ID ${row.telegram_id})?`)) {
                    change.mutate({ action: "remove", id: row.telegram_id });
                  }
                }}>Отозвать доступ</button>}
          </li>
        ))}
      </ul>
      <p className="mt-2 text-xs text-gray-500">Изменения действуют со следующего сообщения или нажатия кнопки. Доступ к боту управляется отдельно от аккаунтов CRM.</p>
    </section>
  );
}
