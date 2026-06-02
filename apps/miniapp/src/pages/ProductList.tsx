import { useQuery } from "@tanstack/react-query";

import { api } from "@/api/client";
import { ProductCard } from "@/components/ProductCard";
import { SummaryBar } from "@/components/SummaryBar";

export function ProductList() {
  const subsQuery = useQuery({
    queryKey: ["subscriptions"],
    queryFn: () => api.listSubscriptions(),
  });

  const dashQuery = useQuery({
    queryKey: ["dashboard"],
    queryFn: () => api.getDashboard(),
  });

  if (subsQuery.isLoading || dashQuery.isLoading) {
    return <div className="p-4 text-tg-hint">Загружаем…</div>;
  }
  if (subsQuery.error) {
    return <div className="p-4 text-red-500">Ошибка: {String(subsQuery.error)}</div>;
  }

  const subs = subsQuery.data ?? [];
  const dash = dashQuery.data;

  return (
    <div className="flex flex-col gap-3 p-3">
      <div className="flex items-center justify-between px-1 pt-1">
        <h1 className="text-base font-medium">Droppy</h1>
        <span className="text-[11px] text-tg-hint">
          Добавить — пришли ссылку боту
        </span>
      </div>

      {dash && (
        <SummaryBar
          savedKopecks={dash.saved_kopecks}
          trackedCount={dash.tracked_count}
          slotLimit={dash.slot_limit}
        />
      )}

      {dash && dash.ozon_checks_balance === 0 && subs.some((sub) => sub.marketplace === "ozon") && (
        <div className="rounded-xl bg-amber-50 px-3 py-2 text-[12px] text-amber-800">
          Проверки Ozon закончились. Товары останутся в списке, но ежедневные обновления
          приостановлены. Пополнить баланс можно в профиле.
        </div>
      )}

      {subs.length === 0 ? (
        <div className="text-center text-tg-hint mt-12 px-6">
          Пока пусто. Пришли в чат боту ссылку на товар с маркетплейса — и он появится здесь.
        </div>
      ) : (
        <div className="flex flex-col gap-2">
          {subs.map((sub) => (
            <ProductCard key={sub.id} sub={sub} />
          ))}
        </div>
      )}
    </div>
  );
}
