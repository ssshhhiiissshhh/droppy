import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { api, marketplaceLabel, marketplaceProductUrl, NOTIFY_OPTIONS } from "@/api/client";
import { PriceChart } from "@/components/PriceChart";
import { PriceDeltaPill } from "@/components/PriceDeltaPill";
import { formatRub, priceDelta } from "@/lib/format";
import { hapticImpact, hapticNotify } from "@/lib/telegram";

const RANGE_OPTIONS = [
  { value: 7, label: "7д" },
  { value: 30, label: "30д" },
  { value: 90, label: "90д" },
  { value: 365, label: "год" },
] as const;

export function ProductDetail() {
  const { productId } = useParams<{ productId: string }>();
  const numericProductId = Number(productId);
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const subsQuery = useQuery({
    queryKey: ["subscriptions"],
    queryFn: () => api.listSubscriptions(),
  });

  // Период истории цены. Сохраняем в localStorage, чтобы при возвращении в карточку
  // выбор оставался — иначе раздражает каждый раз переключать на 7д.
  const [rangeDays, setRangeDays] = useState<number>(() => {
    const saved = Number(localStorage.getItem("history_range_days"));
    return RANGE_OPTIONS.some((o) => o.value === saved) ? saved : 90;
  });
  useEffect(() => {
    localStorage.setItem("history_range_days", String(rangeDays));
  }, [rangeDays]);

  const historyQuery = useQuery({
    queryKey: ["history", numericProductId, rangeDays],
    queryFn: () => api.getProductHistory(numericProductId, rangeDays),
    enabled: !Number.isNaN(numericProductId),
  });

  const sub = subsQuery.data?.find((s) => s.id === numericProductId);

  const updateMutation = useMutation({
    mutationFn: (patch: { target_price?: number | null; notify_on?: string }) =>
      api.updateSubscription(numericProductId, patch),
    onSuccess: () => {
      hapticNotify("success");
      queryClient.invalidateQueries({ queryKey: ["subscriptions"] });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: () => api.deleteSubscription(numericProductId),
    onSuccess: () => {
      hapticNotify("success");
      queryClient.invalidateQueries({ queryKey: ["subscriptions"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      navigate("/");
    },
  });

  const [editingTarget, setEditingTarget] = useState(false);
  const [targetDraft, setTargetDraft] = useState("");

  if (subsQuery.isLoading || historyQuery.isLoading) {
    return <div className="p-4 text-tg-hint">Загружаем…</div>;
  }
  if (!sub) {
    return (
      <div className="p-4 text-tg-hint">
        Подписка не найдена.{" "}
        <Link to="/" className="text-tg-link">
          К списку
        </Link>
      </div>
    );
  }

  const delta = priceDelta(sub.last_price, sub.added_price);

  function saveTarget() {
    const raw = targetDraft.replace(/\s/g, "").replace(",", ".");
    if (raw === "") {
      updateMutation.mutate({ target_price: null });
    } else {
      const rubles = Number(raw);
      if (!Number.isFinite(rubles) || rubles < 0) {
        hapticNotify("error");
        return;
      }
      updateMutation.mutate({ target_price: Math.round(rubles * 100) });
    }
    setEditingTarget(false);
  }

  return (
    <div className="flex flex-col gap-3 p-3">
      {/* Header с back. 3-col grid чтобы заголовок был дед-центр независимо от ширины кнопок */}
      <div className="grid grid-cols-3 items-center py-1">
        <button
          onClick={() => navigate("/")}
          className="justify-self-start flex items-center gap-1 text-tg-link text-sm"
        >
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="w-5 h-5">
            <path d="M15 6l-6 6 6 6" />
          </svg>
          Назад
        </button>
        <h2 className="justify-self-center text-base font-medium">Товар</h2>
        <a
          href={marketplaceProductUrl(sub)}
          target="_blank"
          rel="noopener noreferrer"
          className="justify-self-end text-tg-link"
          onClick={() => hapticImpact()}
        >
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="w-5 h-5">
            <path d="M14 4h6v6" />
            <path d="M10 14L21 3" />
            <path d="M19 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2h6" />
          </svg>
        </a>
      </div>

      {/* Фото */}
      <div className="w-full aspect-[16/10] rounded-2xl overflow-hidden bg-tg-secondary-bg flex items-center justify-center">
        {sub.image_url ? (
          <img
            src={sub.image_url}
            alt=""
            className="w-full h-full object-contain"
            onError={(e) => {
              (e.currentTarget as HTMLImageElement).style.display = "none";
            }}
          />
        ) : (
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" className="w-12 h-12 text-tg-hint">
            <rect x="3" y="5" width="18" height="14" rx="2" />
            <circle cx="9" cy="11" r="1.5" />
            <path d="M3 17l5-5 4 4 3-3 6 6" />
          </svg>
        )}
      </div>

      {/* Заголовок и цена */}
      <div className="space-y-1">
        <div className="text-[15px] font-medium leading-tight">{sub.name}</div>
        <div className="text-[12px] text-tg-hint">
          {marketplaceLabel(sub.marketplace)} · {sub.brand || "—"}
          {sub.last_in_stock === false && (
            <span className="ml-2 text-red-600">нет в наличии</span>
          )}
        </div>
        <div className="flex items-baseline gap-3 mt-1">
          <span className="text-3xl font-medium tracking-tight">{formatRub(sub.last_price)}</span>
          {sub.added_price !== sub.last_price && (
            <span className="text-sm text-tg-hint line-through">{formatRub(sub.added_price)}</span>
          )}
        </div>
        <PriceDeltaPill delta={delta} verbose />
      </div>

      {/* График */}
      <div className="rounded-2xl border border-tg-secondary-bg p-3">
        <div className="flex items-center justify-between mb-2">
          <div className="text-[13px] font-medium">История цены</div>
          <div className="flex bg-tg-secondary-bg rounded-lg p-0.5 gap-0.5">
            {RANGE_OPTIONS.map((opt) => {
              const isOn = rangeDays === opt.value;
              return (
                <button
                  key={opt.value}
                  onClick={() => {
                    hapticImpact();
                    setRangeDays(opt.value);
                  }}
                  className={`px-2 py-0.5 rounded text-[10px] transition ${
                    isOn ? "bg-tg-bg text-tg-text font-medium shadow-sm" : "text-tg-hint"
                  }`}
                >
                  {opt.label}
                </button>
              );
            })}
          </div>
        </div>
        <PriceChart
          history={historyQuery.data ?? []}
          addedAtIso={sub.added_at}
          targetKopecks={sub.target_price}
          marketplace={sub.marketplace}
        />
      </div>

      {/* Целевая цена */}
      <div className="rounded-xl border border-tg-secondary-bg p-3">
        {editingTarget ? (
          <div className="flex items-center gap-2">
            <input
              autoFocus
              // type=text + inputMode=decimal: на десктопе можно вводить с клавиатуры,
              // на мобиле появляется цифровая раскладка. type=number ловит десктопные
              // стрелочки и мешает нормальному вводу.
              type="text"
              inputMode="decimal"
              pattern="[0-9]*[.,]?[0-9]*"
              value={targetDraft}
              onChange={(e) => {
                const cleaned = e.target.value.replace(/[^0-9.,]/g, "");
                setTargetDraft(cleaned);
              }}
              placeholder="₽ — оставь пусто, чтобы убрать"
              className="flex-1 bg-tg-secondary-bg rounded-lg px-3 py-2 text-sm outline-none"
              onKeyDown={(e) => {
                if (e.key === "Enter") saveTarget();
                if (e.key === "Escape") setEditingTarget(false);
              }}
            />
            <button onClick={saveTarget} className="text-tg-link text-sm font-medium px-2">
              ок
            </button>
            <button onClick={() => setEditingTarget(false)} className="text-tg-hint text-sm px-2">
              ✕
            </button>
          </div>
        ) : (
          <button
            onClick={() => {
              setTargetDraft(sub.target_price ? String(sub.target_price / 100) : "");
              setEditingTarget(true);
            }}
            className="flex items-center justify-between w-full"
          >
            <span className="flex items-center gap-2 text-sm">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="w-4 h-4 text-tg-hint">
                <circle cx="12" cy="12" r="9" />
                <circle cx="12" cy="12" r="4" />
                <circle cx="12" cy="12" r="1" fill="currentColor" />
              </svg>
              Целевая цена
            </span>
            <span className="text-sm text-tg-link">
              {sub.target_price ? formatRub(sub.target_price) : "указать"} ›
            </span>
          </button>
        )}
      </div>

      {/* Режим уведомлений */}
      <div>
        <div className="text-[11px] text-tg-hint px-2 mb-1">Уведомлять</div>
        <div className="flex bg-tg-secondary-bg rounded-xl p-1 gap-0.5">
          {NOTIFY_OPTIONS.map((opt) => {
            const isOn = sub.notify_on === opt.value;
            return (
              <button
                key={opt.value}
                onClick={() => {
                  hapticImpact();
                  updateMutation.mutate({ notify_on: opt.value });
                }}
                className={`flex-1 py-1.5 rounded-lg text-[11px] transition ${
                  isOn ? "bg-tg-bg text-tg-text font-medium shadow-sm" : "text-tg-hint"
                }`}
              >
                {opt.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Кнопки действий */}
      <a
        href={marketplaceProductUrl(sub)}
        target="_blank"
        rel="noopener noreferrer"
        onClick={() => hapticImpact()}
        className="block text-center bg-tg-button text-tg-button-text rounded-xl py-3 text-sm font-medium"
      >
        Открыть на {marketplaceLabel(sub.marketplace)}
      </a>
      <button
        onClick={() => {
          if (window.confirm(`Перестать следить за «${sub.name}»?`)) {
            deleteMutation.mutate();
          }
        }}
        className="text-center text-red-500 rounded-xl py-3 text-sm border border-tg-secondary-bg flex items-center justify-center gap-2"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="w-4 h-4">
          <path d="M3 6h18" />
          <path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
          <path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" />
        </svg>
        Перестать следить
      </button>
    </div>
  );
}
