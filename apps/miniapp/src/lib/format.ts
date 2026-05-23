/** Форматирование цен и процентов под русский UI. */

export function formatRub(kopecks: number | null | undefined): string {
  if (kopecks === null || kopecks === undefined) return "—";
  const rubles = Math.round(kopecks / 100);
  return `${rubles.toLocaleString("ru-RU")} ₽`;
}

export interface PriceDelta {
  /** Абсолютная разница в копейках (current - reference). */
  diffKop: number;
  /** Целые проценты. */
  pct: number;
  direction: "down" | "up" | "flat";
}

export function priceDelta(currentKop: number | null, referenceKop: number): PriceDelta | null {
  if (currentKop === null || referenceKop <= 0) return null;
  const diff = currentKop - referenceKop;
  const pct = Math.round((Math.abs(diff) / referenceKop) * 100);
  if (diff === 0) return { diffKop: 0, pct: 0, direction: "flat" };
  return { diffKop: diff, pct, direction: diff < 0 ? "down" : "up" };
}

export function formatDelta(d: PriceDelta): string {
  if (d.direction === "flat") return "цена не менялась";
  const sign = d.direction === "down" ? "−" : "+";
  return `${sign}${d.pct}%`;
}
