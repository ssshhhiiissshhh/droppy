import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { api } from "@/api/client";
import { formatRub } from "@/lib/format";
import { getCurrentUser, hapticNotify } from "@/lib/telegram";

const BOT_USERNAME = (import.meta.env.VITE_BOT_USERNAME ?? "droppy_poppy_bot") as string;

export function Profile() {
  const dashQuery = useQuery({
    queryKey: ["dashboard"],
    queryFn: () => api.getDashboard(),
  });
  const user = getCurrentUser();
  const [copied, setCopied] = useState(false);

  if (dashQuery.isLoading) {
    return <div className="p-4 text-tg-hint">Загружаем…</div>;
  }
  const dash = dashQuery.data;
  if (!dash) {
    return <div className="p-4 text-tg-hint">Не получилось загрузить профиль.</div>;
  }

  const refLink = user
    ? `https://t.me/${BOT_USERNAME}?start=ref_${user.id}`
    : `https://t.me/${BOT_USERNAME}`;

  const shareUrl = `https://t.me/share/url?url=${encodeURIComponent(
    refLink,
  )}&text=${encodeURIComponent(
    "Поставил себе Droppy — следит за ценами на Wildberries и пишет когда упало. Залетай:",
  )}`;
  const ozonShopUrl = `https://t.me/${BOT_USERNAME}?start=ozon`;

  const initials = (user?.first_name || user?.username || "?")
    .slice(0, 2)
    .toUpperCase();

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(refLink);
      setCopied(true);
      hapticNotify("success");
      setTimeout(() => setCopied(false), 1500);
    } catch {
      hapticNotify("error");
    }
  }

  return (
    <div className="flex flex-col gap-3 p-3">
      {/* Хедер с аватаром */}
      <div className="flex flex-col items-center gap-1 py-4">
        <div className="w-14 h-14 rounded-full bg-blue-100 text-blue-800 flex items-center justify-center font-medium text-lg">
          {initials}
        </div>
        <div className="text-[15px] font-medium">{user?.first_name || "Droppy user"}</div>
        {user?.username && (
          <div className="text-[12px] text-tg-hint">@{user.username}</div>
        )}
      </div>

      {/* Метрики */}
      <div className="grid grid-cols-2 gap-2">
        <StatCard label="сэкономлено всего" value={formatRub(dash.saved_kopecks)} />
        <StatCard label="слотов занято" value={`${dash.slot_used} / ${dash.slot_limit}`} />
        <StatCard label="друзей пришло" value={String(dash.referrals_count)} />
        <StatCard
          label="бонусных слотов"
          value={`+${Math.max(dash.slot_limit - 20, 0)}`}
        />
        <StatCard
          label="проверок Ozon"
          value={String(dash.ozon_checks_balance)}
          className="col-span-2"
        />
      </div>

      {/* Прогресс слотов */}
      <div className="h-1.5 bg-tg-secondary-bg rounded-full overflow-hidden">
        <div
          className="h-full bg-tg-button transition-all"
          style={{
            width: `${Math.min((dash.slot_used / dash.slot_limit) * 100, 100)}%`,
          }}
        />
      </div>

      {/* Реферальная ссылка */}
      <div className="rounded-2xl bg-tg-secondary-bg p-3 flex flex-col gap-2">
        <div className="text-[11px] text-tg-hint">Твоя ссылка для друзей</div>
        <button
          onClick={copyLink}
          className="flex items-center gap-2 bg-tg-bg rounded-lg px-3 py-2 text-left active:opacity-70"
        >
          <code className="text-[12px] font-mono flex-1 truncate">{refLink}</code>
          {copied ? (
            <span className="text-[11px] text-emerald-600 font-medium">скопировано</span>
          ) : (
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="w-4 h-4 text-tg-link">
              <rect x="9" y="9" width="13" height="13" rx="2" />
              <path d="M5 15V5a2 2 0 0 1 2-2h10" />
            </svg>
          )}
        </button>
        <div className="text-[11px] text-tg-hint">
          За каждого друга — +5 слотов. После его первого добавленного товара начислим ещё
          {" "}+30 проверок Ozon.
        </div>
      </div>

      <div className="rounded-2xl bg-tg-secondary-bg p-3 flex flex-col gap-2">
        <div className="text-sm font-medium">Проверки цен Ozon</div>
        <div className="text-[11px] text-tg-hint">
          При добавлении товара списывается одна проверка. Затем активный товар проверяется
          раз в сутки. Товар на паузе баланс не расходует.
        </div>
        <a
          href={ozonShopUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="block text-center bg-tg-button text-tg-button-text rounded-xl py-2.5 text-sm font-medium"
        >
          Купить проверки за Stars
        </a>
      </div>

      {/* Share */}
      <a
        href={shareUrl}
        target="_blank"
        rel="noopener noreferrer"
        className="block text-center bg-tg-button text-tg-button-text rounded-xl py-3 text-sm font-medium"
      >
        Поделиться в Telegram
      </a>
    </div>
  );
}

function StatCard({
  label,
  value,
  className = "",
}: {
  label: string;
  value: string;
  className?: string;
}) {
  return (
    <div className={`bg-tg-secondary-bg rounded-xl p-3 text-center ${className}`}>
      <div className="text-lg font-medium">{value}</div>
      <div className="text-[10px] text-tg-hint mt-0.5">{label}</div>
    </div>
  );
}
