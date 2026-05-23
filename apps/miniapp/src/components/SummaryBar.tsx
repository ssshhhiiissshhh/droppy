import { formatRub } from "@/lib/format";

interface Props {
  savedKopecks: number;
  trackedCount: number;
  slotLimit: number;
}

export function SummaryBar({ savedKopecks, trackedCount, slotLimit }: Props) {
  return (
    <div className="rounded-2xl bg-gradient-to-b from-tg-secondary-bg to-tg-secondary-bg/60 p-4">
      <div className="text-[22px] font-medium text-emerald-700 tracking-tight">
        Сэкономил {formatRub(savedKopecks)}
        <span className="ml-2 text-[11px] font-normal text-tg-hint">с момента добавления</span>
      </div>
      <div className="flex gap-4 text-[11px] text-tg-hint mt-1">
        <span className="flex items-center gap-1">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="w-3.5 h-3.5">
            <path d="M21 16V8a2 2 0 0 0-1-1.7l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.7l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z" />
          </svg>
          {trackedCount} {pluralize(trackedCount, "товар", "товара", "товаров")}
        </span>
        <span className="flex items-center gap-1">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="w-3.5 h-3.5">
            <rect x="3" y="3" width="7" height="7" rx="1" />
            <rect x="14" y="3" width="7" height="7" rx="1" />
            <rect x="3" y="14" width="7" height="7" rx="1" />
            <rect x="14" y="14" width="7" height="7" rx="1" />
          </svg>
          {trackedCount} из {slotLimit} слотов
        </span>
      </div>
    </div>
  );
}

function pluralize(n: number, one: string, few: string, many: string): string {
  const mod10 = n % 10;
  const mod100 = n % 100;
  if (mod10 === 1 && mod100 !== 11) return one;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 10 || mod100 >= 20)) return few;
  return many;
}
