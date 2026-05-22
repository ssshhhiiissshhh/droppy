import { useQuery } from "@tanstack/react-query";

import { api } from "@/api/client";

function formatRub(kopecks: number) {
  return (kopecks / 100).toLocaleString("ru-RU", {
    maximumFractionDigits: 0,
  });
}

export function Dashboard() {
  const { data, isLoading, error } = useQuery({
    queryKey: ["dashboard"],
    queryFn: () => api.getDashboard(),
  });

  if (isLoading) return <div className="text-tg-hint">Загружаем…</div>;
  if (error) return <div className="text-red-500">Ошибка: {String(error)}</div>;
  if (!data) return null;

  return (
    <div className="space-y-4">
      <div className="rounded-2xl bg-tg-secondary-bg p-5">
        <div className="text-sm text-tg-hint">Сэкономлено</div>
        <div className="text-3xl font-semibold mt-1">{formatRub(data.saved_kopecks)} ₽</div>
      </div>
      <div className="grid grid-cols-2 gap-3">
        <div className="rounded-xl bg-tg-secondary-bg p-4">
          <div className="text-xs text-tg-hint">Отслеживается</div>
          <div className="text-2xl font-semibold mt-1">
            {data.tracked_count} <span className="text-base text-tg-hint">/ {data.slot_limit}</span>
          </div>
        </div>
        <div className="rounded-xl bg-tg-secondary-bg p-4">
          <div className="text-xs text-tg-hint">Друзей привёл</div>
          <div className="text-2xl font-semibold mt-1">{data.referrals_count}</div>
        </div>
      </div>
      <p className="text-sm text-tg-hint">
        Чтобы добавить товар — просто пришли ссылку или артикул в чат с ботом.
      </p>
    </div>
  );
}
