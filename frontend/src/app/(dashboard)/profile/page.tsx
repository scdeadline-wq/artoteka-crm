"use client";

import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Check, Loader2 } from "lucide-react";
import api from "@/lib/api";
import { useAuthStore, type AuthUser } from "@/lib/store";
import { errorText } from "@/lib/errors";

const ROLE_LABELS: Record<string, string> = {
  owner: "Владелец",
  admin: "Администратор",
  manager: "Менеджер",
  viewer: "Просмотр",
};

// Личный кабинет: любой пользователь сам меняет имя, почту и пароль.
// Почта и пароль меняются только с вводом текущего пароля.
export default function ProfilePage() {
  const user = useAuthStore((s) => s.user);
  if (!user) return null;
  return <ProfileForm key={user.id} user={user} />;
}

function ProfileForm({ user }: { user: AuthUser }) {
  const setUser = useAuthStore((s) => s.setUser);

  const [name, setName] = useState(user.name);
  const [email, setEmail] = useState(user.email);
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [newPassword2, setNewPassword2] = useState("");
  const [errMsg, setErrMsg] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  const emailChanged = email.trim().toLowerCase() !== user.email;
  const passwordChanged = !!newPassword;
  const needCurrent = emailChanged || passwordChanged;

  const save = useMutation({
    mutationFn: () =>
      api
        .put<AuthUser>("/auth/me/", {
          name: name.trim(),
          email: emailChanged ? email.trim() : undefined,
          current_password: needCurrent ? currentPassword : undefined,
          new_password: passwordChanged ? newPassword : undefined,
        })
        .then((r) => r.data),
    onSuccess: (u) => {
      setUser(u);
      setCurrentPassword("");
      setNewPassword("");
      setNewPassword2("");
      setErrMsg(null);
      setSaved(true);
      setTimeout(() => setSaved(false), 2500);
    },
    onError: (e) => setErrMsg(errorText(e, "Не удалось сохранить")),
  });

  function submit(e: React.FormEvent) {
    e.preventDefault();
    if (save.isPending) return;
    if (!name.trim()) return setErrMsg("Имя не может быть пустым");
    if (passwordChanged && newPassword.length < 6)
      return setErrMsg("Новый пароль — минимум 6 символов");
    if (passwordChanged && newPassword !== newPassword2)
      return setErrMsg("Новые пароли не совпадают");
    if (needCurrent && !currentPassword)
      return setErrMsg("Чтобы сменить почту или пароль, введите текущий пароль");
    setErrMsg(null);
    save.mutate();
  }

  return (
    <div className="max-w-xl">
      <h1 className="mb-1 text-2xl font-bold text-gray-900">Личный кабинет</h1>
      <p className="mb-6 text-sm text-gray-500">Роль: {ROLE_LABELS[user.role] || user.role}</p>

      <form onSubmit={submit} className="space-y-6 rounded-xl bg-white p-5 shadow-sm">
        {errMsg && (
          <div className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{errMsg}</div>
        )}

        <div className="space-y-4">
          <div>
            <label className="mb-1 block text-xs text-gray-500">Имя</label>
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full rounded-lg border px-3 py-2 text-sm"
              maxLength={200}
            />
          </div>
          <div>
            <label className="mb-1 block text-xs text-gray-500">Почта (логин для входа)</label>
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full rounded-lg border px-3 py-2 text-sm"
              autoComplete="email"
            />
          </div>
        </div>

        <div className="space-y-4 border-t pt-5">
          <h2 className="text-sm font-semibold text-gray-700">Сменить пароль</h2>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs text-gray-500">Новый пароль</label>
              <input
                type="password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                className="w-full rounded-lg border px-3 py-2 text-sm"
                autoComplete="new-password"
                placeholder="не меньше 6 символов"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-gray-500">Повторите новый пароль</label>
              <input
                type="password"
                value={newPassword2}
                onChange={(e) => setNewPassword2(e.target.value)}
                className="w-full rounded-lg border px-3 py-2 text-sm"
                autoComplete="new-password"
              />
            </div>
          </div>
        </div>

        {needCurrent && (
          <div className="rounded-lg border border-amber-200 bg-amber-50/50 p-4">
            <label className="mb-1 block text-xs text-gray-600">
              Текущий пароль — нужен, чтобы сменить почту или пароль
            </label>
            <input
              type="password"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              className="w-full rounded-lg border bg-white px-3 py-2 text-sm"
              autoComplete="current-password"
            />
          </div>
        )}

        <div className="flex items-center gap-3 border-t pt-5">
          <button
            type="submit"
            disabled={save.isPending}
            className="flex items-center gap-2 rounded-lg bg-gray-900 px-4 py-2 text-sm font-medium text-white hover:bg-gray-700 disabled:opacity-50"
          >
            {save.isPending && <Loader2 size={14} className="animate-spin" />}
            Сохранить
          </button>
          {saved && (
            <span className="flex items-center gap-1 text-sm text-green-600">
              <Check size={14} /> Сохранено
            </span>
          )}
        </div>
      </form>
    </div>
  );
}
