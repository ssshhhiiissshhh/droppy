import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/api/client";
import { hapticImpact } from "@/lib/telegram";

const DEFAULT_RULES = [
  { value: "any_drop", title: "При любом падении", desc: "Даже если −10 ₽" },
  { value: "drop_5pct", title: "Падение на 5% или больше", desc: "Меньше шума" },
  { value: "drop_10pct", title: "Падение на 10% или больше", desc: "Только серьёзные скидки" },
  { value: "below_target", title: "Достижение целевой цены", desc: "Если задана в карточке товара" },
] as const;

export function Settings() {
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
        className={`w-10 h-6 rounded-full transition-colors relative ${
          value ? "bg-tg-button" : "bg-zinc-300"
        }`}
      >
        <span
          className={`absolute top-0.5 w-5 h-5 bg-white rounded-full transition-transform ${
            value ? "translate-x-[18px]" : "translate-x-0.5"
          }`}
        />
      </button>
    </div>
  );
}
