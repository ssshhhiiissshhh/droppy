import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import { api } from "@/api/client";

function formatRub(kopecks: number) {
  return (kopecks / 100).toLocaleString("ru-RU", { maximumFractionDigits: 0 });
}

export function ProductList() {
  const { data, isLoading } = useQuery({
    queryKey: ["subscriptions"],
    queryFn: () => api.listSubscriptions(),
  });

  if (isLoading) return <div className="text-tg-hint">Загружаем…</div>;
  if (!data || data.length === 0) {
    return (
      <div className="text-center text-tg-hint mt-12">
        Пока нет товаров. Пришли в чат ссылку с WB.
      </div>
    );
  }

  return (
    <ul className="space-y-2">
      {data.map((s) => {
        const diff =
          s.last_price !== null ? s.last_price - s.added_price : 0;
        const pct =
          s.added_price > 0 && s.last_price !== null
            ? Math.round((diff / s.added_price) * 100)
            : 0;
        return (
          <li key={s.article}>
            <Link
              to={`/products/${s.article}`}
              className="flex gap-3 rounded-xl bg-tg-secondary-bg p-3 hover:opacity-90"
            >
              {s.image_url && (
                <img
                  src={s.image_url}
                  alt=""
                  className="w-14 h-14 rounded-lg object-cover bg-white"
                />
              )}
              <div className="flex-1 min-w-0">
                <div className="font-medium truncate">{s.name}</div>
                <div className="text-sm mt-0.5">
                  {s.last_price !== null && (
                    <span>{formatRub(s.last_price)} ₽</span>
                  )}
                  {pct !== 0 && (
                    <span
                      className={`ml-2 ${
                        pct < 0 ? "text-green-600" : "text-red-500"
                      }`}
                    >
                      {pct > 0 ? "+" : ""}
                      {pct}%
                    </span>
                  )}
                </div>
              </div>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}
