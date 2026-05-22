import { useQuery } from "@tanstack/react-query";
import { useParams } from "react-router-dom";
import {
  Area,
  AreaChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { api } from "@/api/client";

function formatRub(kopecks: number) {
  return (kopecks / 100).toLocaleString("ru-RU", { maximumFractionDigits: 0 });
}

export function ProductDetail() {
  const { article } = useParams<{ article: string }>();
  const numericArticle = Number(article);

  const { data, isLoading } = useQuery({
    queryKey: ["history", numericArticle],
    queryFn: () => api.getProductHistory(numericArticle, 365),
    enabled: !Number.isNaN(numericArticle),
  });

  if (isLoading) return <div className="text-tg-hint">Загружаем график…</div>;
  if (!data || data.length === 0)
    return <div className="text-tg-hint">Истории цен пока нет</div>;

  const chartData = data.map((p) => ({
    date: new Date(p.observed_at).getTime(),
    price: p.price / 100,
  }));

  return (
    <div className="space-y-4">
      <h1 className="text-lg font-semibold">Товар {article}</h1>
      <div className="h-64">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={chartData}>
            <defs>
              <linearGradient id="price" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#2481cc" stopOpacity={0.4} />
                <stop offset="100%" stopColor="#2481cc" stopOpacity={0} />
              </linearGradient>
            </defs>
            <XAxis
              dataKey="date"
              tickFormatter={(t) =>
                new Date(t).toLocaleDateString("ru-RU", {
                  day: "2-digit",
                  month: "short",
                })
              }
              fontSize={10}
            />
            <YAxis
              tickFormatter={(v) => `${(v / 1000).toFixed(0)}k`}
              fontSize={10}
            />
            <Tooltip
              labelFormatter={(t) =>
                new Date(t as number).toLocaleDateString("ru-RU")
              }
              formatter={(v) => `${formatRub((v as number) * 100)} ₽`}
            />
            <Area
              type="monotone"
              dataKey="price"
              stroke="#2481cc"
              fill="url(#price)"
              strokeWidth={2}
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
