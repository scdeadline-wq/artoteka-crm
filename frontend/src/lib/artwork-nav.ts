// Фильтры/сортировка списка «Произведения» запоминаются в sessionStorage,
// чтобы карточка работы знала порядок для кнопок «← предыдущая / следующая →»,
// а при возврате в список фильтры не сбрасывались.
const KEY = "artworks:list-params";

export type ListParams = Record<string, string | number | undefined>;

export function saveListParams(params: ListParams): void {
  if (typeof window === "undefined") return;
  const clean: Record<string, string | number> = {};
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== "" && v !== 0) clean[k] = v;
  }
  try {
    sessionStorage.setItem(KEY, JSON.stringify(clean));
  } catch {
    /* приватный режим и т.п. — навигация просто пойдёт в порядке по умолчанию */
  }
}

export function readListParams(): Record<string, string | number> {
  if (typeof window === "undefined") return {};
  try {
    return JSON.parse(sessionStorage.getItem(KEY) || "{}");
  } catch {
    return {};
  }
}
