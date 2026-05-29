import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/api/client";
import { hapticImpact, hapticNotify } from "@/lib/telegram";

const DEFAULT_RULES = [
  { value: "any_drop", title: "При любом падении", desc: "Даже если −10 ₽" },
  { value: "drop_5pct", title: "Падение на 5% или больше", desc: "Меньше шума" },
  { value: "drop_10pct", title: "Падение на 10% или больше", desc: "Только серьёзные скидки" },
  { value: "below_target", title: "Достижение целевой цены", desc: "Если задана в карточке товара" },
] as const;

const SUPPORT_EMAIL = "droppy.app@yandex.com";
const LANDING_URL = (
  import.meta.env.VITE_LANDING_URL ?? "https://droppy-maksim-s-projects3.vercel.app"
).replace(/\/+$/, "");
const PRIVACY_URL = `${LANDING_URL}/privacy`;
const TERMS_URL = `${LANDING_URL}/terms`;

export function Settings() {
  const [deleteArmed, setDeleteArmed] = useState(false);
  const [accountDeleted, setAccountDeleted] = useState(false);
  const [supportCopied, setSupportCopied] = useState(false);
  const meQuery = useQuery({
    queryKey: ["me"],
    queryFn: () => api.getMe(),
  });

  const queryClient = useQueryClient();
  const updateMutation = useMutation({
    mutationFn: (patch: Parameters<typeof api.updateMe>[0]) => api.updateMe(patch),
    onSuccess: (data) => {
      queryClient.setQueryData(["me"], data);
    },
  });
  const deleteMutation = useMutation({
    mutationFn: () => api.deleteMe(),
    onSuccess: () => {
      hapticNotify("success");
      setAccountDeleted(true);
      setDeleteArmed(false);
      queryClient.clear();
    },
    onError: () => {
      hapticNotify("error");
    },
  });

  if (meQuery.isLoading) {
    return <div className="p-4 text-tg-hint">Загружаем…</div>;
  }
  const me = meQuery.data;
  if (!me) {
    return <div className="p-4 text-tg-hint">Не получилось загрузить настройки.</div>;
  }

  return (
    <div className="flex flex-col gap-4 p-3">
      <h1 className="text-base font-medium px-1">Уведомления</h1>

      <SectionLabel>Общее</SectionLabel>
      <SwitchRow
        title="Присылать алерты"
        desc="Глобальный выключатель"
        value={me.notifications_enabled}
        onChange={(v) => {
          hapticImpact();
          updateMutation.mutate({ notifications_enabled: v });
        }}
      />

      <SectionLabel>Когда уведомлять по умолчанию</SectionLabel>
      <div className="rounded-xl border border-tg-secondary-bg overflow-hidden bg-tg-bg">
        {DEFAULT_RULES.map((rule, i) => {
          const isOn = me.default_notify_on === rule.value;
          return (
            <button
              key={rule.value}
              onClick={() => {
                hapticImpact();
                updateMutation.mutate({ default_notify_on: rule.value });
              }}
              className={`w-full flex items-center justify-between p-3 text-left ${
                i > 0 ? "border-t border-tg-secondary-bg" : ""
              }`}
            >
              <div>
                <div className="text-[13px]">{rule.title}</div>
                <div className="text-[11px] text-tg-hint mt-0.5">{rule.desc}</div>
              </div>
              <span
                className={`w-4 h-4 rounded-full border-[1.5px] flex items-center justify-center flex-shrink-0 ${
                  isOn ? "border-tg-link" : "border-tg-hint"
                }`}
              >
                {isOn && <span className="w-2 h-2 rounded-full bg-tg-link" />}
              </span>
            </button>
          );
        })}
      </div>
      <div className="text-[11px] text-tg-hint px-2 -mt-1">
        Это значение по умолчанию применяется только к новым подпискам. Уже подписанные товары меняй в их карточках.
      </div>

      <SectionLabel>Возврат в продажу</SectionLabel>
      <SwitchRow
        title="Сообщать когда снова в наличии"
        desc="Отдельно от ценовых алертов"
        value={me.notify_back_in_stock}
        onChange={(v) => {
          hapticImpact();
          updateMutation.mutate({ notify_back_in_stock: v });
        }}
      />

      <SectionLabel>Документы и поддержка</SectionLabel>
      <div className="rounded-xl border border-tg-secondary-bg overflow-hidden bg-tg-bg">
        <LinkRow title="Privacy Policy" desc="Какие данные хранит Droppy" href={PRIVACY_URL} />
        <LinkRow title="Terms of Service" desc="Условия использования" href={TERMS_URL} />
        <CopyRow
          title={SUPPORT_EMAIL}
          desc={supportCopied ? "Адрес скопирован" : "Почта поддержки"}
          onCopy={async () => {
            hapticImpact();
            await copyText(SUPPORT_EMAIL);
            setSupportCopied(true);
            hapticNotify("success");
            window.setTimeout(() => setSupportCopied(false), 1800);
          }}
        />
      </div>

      <SectionLabel>Данные аккаунта</SectionLabel>
      <div className="rounded-xl border border-red-500/25 bg-red-500/5 p-3">
        {accountDeleted ? (
          <div>
            <div className="text-[13px] text-red-200">Данные удалены</div>
            <div className="text-[11px] text-tg-hint mt-1">
              Профиль, подписки и персональные логи уведомлений удалены. Общая история цен товаров осталась без привязки к тебе.
            </div>
          </div>
        ) : (
          <>
            <div className="text-[13px] text-red-200">Удалить мои данные</div>
            <div className="text-[11px] text-tg-hint mt-1">
              Удалим профиль, подписки, настройки уведомлений и персональные логи алертов. Действие нельзя отменить.
            </div>
            <div className="mt-3 flex gap-2">
              {deleteArmed && (
                <button
                  type="button"
                  onClick={() => {
                    hapticImpact();
                    setDeleteArmed(false);
                  }}
                  className="flex-1 rounded-lg border border-tg-secondary-bg px-3 py-2 text-[13px] text-tg-text"
                >
                  Отмена
                </button>
              )}
              <button
                type="button"
                disabled={deleteMutation.isPending}
                onClick={() => {
                  hapticImpact(deleteArmed ? "heavy" : "medium");
                  if (!deleteArmed) {
                    setDeleteArmed(true);
                    return;
                  }
                  deleteMutation.mutate();
                }}
                className="flex-1 rounded-lg bg-red-500 px-3 py-2 text-[13px] font-medium text-white disabled:opacity-60"
              >
                {deleteMutation.isPending
                  ? "Удаляем…"
                  : deleteArmed
                    ? "Подтвердить удаление"
                    : "Удалить данные"}
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}

function SectionLabel({ children }: { children: React.ReactNode }) {
  return (
    <div className="text-[11px] text-tg-hint px-2 uppercase tracking-wider mt-2 -mb-2">
      {children}
    </div>
  );
}

function SwitchRow({
  title,
  desc,
  value,
  onChange,
}: {
  title: string;
  desc: string;
  value: boolean;
  onChange: (v: boolean) => void;
}) {
  return (
    <div className="flex justify-between items-center bg-tg-bg border border-tg-secondary-bg p-3 rounded-xl">
      <div>
        <div className="text-[13px]">{title}</div>
        <div className="text-[11px] text-tg-hint mt-0.5">{desc}</div>
      </div>
      <button
        onClick={() => onChange(!value)}
        aria-pressed={value}
        className={`shrink-0 w-11 h-6 rounded-full p-0.5 flex items-center transition-colors ${
          value ? "bg-tg-button justify-end" : "bg-zinc-300 justify-start"
        }`}
      >
        <span className="w-5 h-5 bg-white rounded-full shadow" />
      </button>
    </div>
  );
}

function LinkRow({ title, desc, href }: { title: string; desc: string; href: string }) {
  return (
    <a
      href={href}
      target={href.startsWith("http") ? "_blank" : undefined}
      rel={href.startsWith("http") ? "noreferrer" : undefined}
      onClick={() => hapticImpact()}
      className="flex items-center justify-between border-t border-tg-secondary-bg first:border-t-0 p-3"
    >
      <div>
        <div className="text-[13px]">{title}</div>
        <div className="text-[11px] text-tg-hint mt-0.5">{desc}</div>
      </div>
      <span className="text-tg-hint">›</span>
    </a>
  );
}

function CopyRow({
  title,
  desc,
  onCopy,
}: {
  title: string;
  desc: string;
  onCopy: () => void | Promise<void>;
}) {
  return (
    <button
      type="button"
      onClick={onCopy}
      className="flex w-full items-center justify-between border-t border-tg-secondary-bg p-3 text-left"
    >
      <div>
        <div className="text-[13px]">{title}</div>
        <div className="text-[11px] text-tg-hint mt-0.5">{desc}</div>
      </div>
      <span className="text-tg-hint">⧉</span>
    </button>
  );
}

async function copyText(text: string): Promise<void> {
  if (navigator.clipboard?.writeText) {
    await navigator.clipboard.writeText(text);
    return;
  }

  const textarea = document.createElement("textarea");
  textarea.value = text;
  textarea.setAttribute("readonly", "");
  textarea.style.position = "fixed";
  textarea.style.left = "-9999px";
  document.body.appendChild(textarea);
  textarea.select();
  document.execCommand("copy");
  document.body.removeChild(textarea);
}
