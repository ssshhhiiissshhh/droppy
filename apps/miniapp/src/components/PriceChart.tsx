import {
  Area,
  ComposedChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { PricePoint } from "@/api/client";
import { formatRub } from "@/lib/format";

interface Props {
  history: PricePoint[];
  /** Дата добавления товара (ISO), показываем как вертикальную линию "начало отслеживания". */
  addedAtIso?: string;
  /** Целевая цена в копейках — показываем как горизонтальную пунктирную линию. */
  targetKopecks?: number | null;
  /** Площадка нужна только для понятной подписи линии цены. */
  marketplace?: "wildberries" | "ozon";
}

const TICK_COLOR = "#888780";

function CustomTooltip({ active, payload }: { active?: boolean; payload?: Array<{ payload: { ts: number; price: number } }> }) {
  if (!active || !payload || payload.length === 0) return null;
  const point = payload[0].payload;
  const date = new Date(point.ts);
  return (
    <div className="bg-zinc-800 text-white text-[11px] px-2 py-1.5 rounded-lg leading-tight">
      <div>{formatRub(point.price * 100)}</div>
      <div className="text-zinc-400 text-[10px] mt-0.5">
        {date.toLocaleDateString("ru-RU", { day: "numeric", month: "short", year: "numeric" })}
      </div>
    </div>
  );
}

export function PriceChart({ history, addedAtIso, targetKopecks, marketplace = "wildberries" }: Props) {
  if (history.length === 0) {
    return (
      <div className="text-center text-[12px] text-tg-hint py-6">
        Истории цен пока нет — наберём за пару недель.
      </div>
    );
  }

  const data = history
    .map((p) => ({ ts: new Date(p.observed_at).getTime(), price: p.price / 100 }))
    .sort((a, b) => a.ts - b.ts);

  const addedTs = addedAtIso ? new Date(addedAtIso).getTime() : null;
  const targetRub = targetKopecks ? targetKopecks / 100 : null;

  const minPrice = Math.min(...data.map((d) => d.price));
  const maxPrice = Math.max(...data.map((d) => d.price));
  // Расширяем диапазон Y, чтобы целевая линия не вылезла за границу
  const yMin = targetRub !== null ? Math.min(minPrice, targetRub) : minPrice;
  const yMax = Math.max(maxPrice, targetRub ?? 0);
  const padding = Math.max((yMax - yMin) * 0.1, 1);

  return (
    <div className="w-full">
      <div className="w-full h-48">
        <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={data} margin={{ top: 6, right: 6, bottom: 0, left: 0 }}>
          <defs>
            <linearGradient id="priceGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#2481cc" stopOpacity={0.22} />
              <stop offset="100%" stopColor="#2481cc" stopOpacity={0} />
            </linearGradient>
          </defs>
          <XAxis
            dataKey="ts"
            type="number"
            domain={["dataMin", "dataMax"]}
            tickFormatter={(t) =>
              new Date(t).toLocaleDateString("ru-RU", { day: "numeric", month: "short" })
            }
            tick={{ fontSize: 10, fill: TICK_COLOR }}
            axisLine={false}
            tickLine={false}
            minTickGap={40}
          />
          <YAxis
            type="number"
            domain={[yMin - padding, yMax + padding]}
            tickFormatter={(v) => `${Math.round(v / 1000)}k`}
            tick={{ fontSize: 10, fill: TICK_COLOR }}
            axisLine={false}
            tickLine={false}
            width={28}
          />
          <Tooltip content={<CustomTooltip />} cursor={{ stroke: "#2481cc", strokeWidth: 1, opacity: 0.6 }} />

          {/* Линия целевой цены */}
          {targetRub !== null && (
            <ReferenceLine
              y={targetRub}
              stroke="#0f6e56"
              strokeDasharray="4 3"
              strokeWidth={1}
              label={{
                value: `цель ${formatRub(targetKopecks!)}`,
                fill: "#0f6e56",
                fontSize: 9,
                position: "insideTopRight",
              }}
            />
          )}

          {/* Линия начала отслеживания */}
          {addedTs !== null && addedTs >= data[0].ts && addedTs <= data[data.length - 1].ts && (
            <ReferenceLine
              x={addedTs}
              stroke="#888780"
              strokeDasharray="2 3"
              strokeWidth={1}
              opacity={0.6}
            />
          )}

          <Area
            type="monotone"
            dataKey="price"
            stroke="#2481cc"
            strokeWidth={2}
            fill="url(#priceGrad)"
            isAnimationActive={false}
            activeDot={{ r: 4, fill: "#2481cc", stroke: "#fff", strokeWidth: 2 }}
          />
        </ComposedChart>
        </ResponsiveContainer>
      </div>

      <div className="flex flex-wrap gap-3 mt-3 px-1 text-[10px] text-tg-hint">
        <span className="flex items-center gap-1.5">
          <span className="inline-block w-1.5 h-1.5 rounded-full bg-[#2481cc]" />
          цена {marketplace === "ozon" ? "Ozon" : "WB"}
        </span>
        {targetRub !== null && (
          <span className="flex items-center gap-1.5 text-[#0f6e56]">
            <span className="inline-block w-3 h-0 border-t border-dashed border-current" />
            целевая цена
          </span>
        )}
        {addedTs !== null && (
          <span className="flex items-center gap-1.5">
            <span className="inline-block w-3 h-0 border-t border-dashed border-zinc-400" />
            начало отслеживания
          </span>
        )}
      </div>
    </div>
  );
}
