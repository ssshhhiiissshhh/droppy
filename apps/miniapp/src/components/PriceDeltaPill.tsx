import type { PriceDelta } from "@/lib/format";
import { formatDelta } from "@/lib/format";

interface Props {
  delta: PriceDelta | null;
  /** Если true, рендерим полную надпись "дешевле на 200 ₽ · −10%". */
  verbose?: boolean;
  className?: string;
}

import { formatRub } from "@/lib/format";

export function PriceDeltaPill({ delta, verbose = false, className = "" }: Props) {
  if (!delta) return null;

  const tone =
    delta.direction === "down"
      ? "bg-emerald-100 text-emerald-800"
      : delta.direction === "up"
        ? "bg-red-100 text-red-800"
        : "bg-zinc-200 text-zinc-700";

  let text: string;
  if (!verbose || delta.direction === "flat") {
    text = formatDelta(delta);
  } else {
    const word = delta.direction === "down" ? "дешевле" : "дороже";
    text = `${word} на ${formatRub(Math.abs(delta.diffKop))} · ${formatDelta(delta)}`;
  }

  return (
    <span className={`inline-block text-[11px] font-medium px-2 py-0.5 rounded-full ${tone} ${className}`}>
      {text}
    </span>
  );
}
