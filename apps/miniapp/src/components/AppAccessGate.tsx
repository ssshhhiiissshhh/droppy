import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";

import { api, ApiError } from "@/api/client";
import { BOT_URL } from "@/lib/config";

export function AppAccessGate({ children }: { children: ReactNode }) {
  const meQuery = useQuery({
    queryKey: ["me"],
    queryFn: () => api.getMe(),
    retry: false,
  });

  if (meQuery.isLoading) {
    return (
      <div className="min-h-screen bg-tg-bg p-4 text-sm text-tg-hint">
        Загружаем…
      </div>
    );
  }

  if (meQuery.error) {
    const isAccessDenied =
      meQuery.error instanceof ApiError && [401, 403].includes(meQuery.error.status);

    return (
      <AccessScreen
        accessDenied={isAccessDenied}
        onRetry={() => {
          void meQuery.refetch();
        }}
      />
    );
  }

  return children;
}

function AccessScreen({
  accessDenied,
  onRetry,
}: {
  accessDenied: boolean;
  onRetry: () => void;
}) {
  return (
    <main className="relative isolate flex min-h-screen items-center justify-center overflow-hidden bg-[#f6f8ff] px-5 py-10 text-slate-900">
      <div className="absolute -left-24 top-[-72px] h-56 w-56 rounded-full bg-blue-300/35 blur-3xl" />
      <div className="absolute -right-20 bottom-0 h-64 w-64 rounded-full bg-violet-300/35 blur-3xl" />

      <section className="relative w-full max-w-sm overflow-hidden rounded-[28px] border border-white/80 bg-white/90 p-6 text-center shadow-[0_22px_70px_rgba(50,77,150,0.16)] backdrop-blur">
        <div className="mx-auto flex h-20 w-20 items-center justify-center rounded-[26px] bg-gradient-to-br from-[#005bff] via-[#3672ff] to-[#873eff] shadow-[0_12px_28px_rgba(32,92,255,0.28)]">
          <svg viewBox="0 0 48 48" fill="none" className="h-12 w-12" aria-hidden="true">
            <path
              d="M24 6C18 14 11 20.4 11 29a13 13 0 0 0 26 0C37 20.4 30 14 24 6Z"
              fill="#ffffff"
            />
            <path
              d="M17.5 29.5c1.6 4.4 5 6.5 9.7 5.9"
              stroke="#005bff"
              strokeLinecap="round"
              strokeWidth="3"
            />
          </svg>
        </div>

        <div className="mt-5 text-[11px] font-bold uppercase tracking-[0.3em] text-blue-600">
          Droppy
        </div>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight">
          {accessDenied ? "Открой Droppy в Telegram" : "Droppy временно недоступен"}
        </h1>
        <p className="mx-auto mt-3 max-w-[280px] text-sm leading-6 text-slate-500">
          {accessDenied
            ? "Mini App работает внутри Telegram. Вернись в чат с ботом и открой приложение из меню."
            : "Не получилось загрузить данные. Проверь соединение и попробуй ещё раз."}
        </p>

        {accessDenied ? (
          <a
            href={BOT_URL}
            className="mt-6 block w-full rounded-2xl bg-[#2481cc] px-4 py-3.5 text-sm font-semibold text-white shadow-[0_10px_20px_rgba(36,129,204,0.22)] active:opacity-80"
          >
            Перейти в Telegram
          </a>
        ) : (
          <button
            type="button"
            onClick={onRetry}
            className="mt-6 w-full rounded-2xl bg-[#2481cc] px-4 py-3.5 text-sm font-semibold text-white shadow-[0_10px_20px_rgba(36,129,204,0.22)] active:opacity-80"
          >
            Попробовать снова
          </button>
        )}
      </section>
    </main>
  );
}
