import { getDevUserId, getInitData, isInTelegram } from "@/lib/telegram";

const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

function authHeader(): string {
  // В TG — нормальный initData с HMAC; вне TG (dev в браузере) — простой dev-токен с user id
  if (isInTelegram()) {
    return `tma ${getInitData()}`;
  }
  const devId = getDevUserId();
  if (devId !== null) return `dev ${devId}`;
  return "tma "; // ничего разумного предложить не можем; бэкенд отдаст 401
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(`${BASE_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      Authorization: authHeader(),
      ...(init.headers ?? {}),
    },
  });
  if (!response.ok) {
    const text = await response.text();
    throw new ApiError(response.status, text || response.statusText);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export interface DashboardData {
  tracked_count: number;
  saved_kopecks: number;
  referrals_count: number;
  slot_limit: number;
  slot_used: number;
}

export interface SubscriptionItem {
  article: number;
  name: string;
  brand: string | null;
  image_url: string | null;
  last_price: number | null;
  last_in_stock: boolean | null;
  added_price: number;
  added_at: string;
  target_price: number | null;
  notify_on: string;
  paused: boolean;
}

export const NOTIFY_OPTIONS = [
  { value: "any_drop", label: "любое" },
  { value: "drop_5pct", label: "−5%" },
  { value: "drop_10pct", label: "−10%" },
  { value: "below_target", label: "цель" },
] as const;

export function wildberriesProductUrl(article: number): string {
  return `https://www.wildberries.ru/catalog/${article}/detail.aspx`;
}

export interface PricePoint {
  observed_at: string;
  price: number;
  in_stock: boolean;
}

export interface MeData {
  telegram_id: number;
  username: string | null;
  notifications_enabled: boolean;
  notify_back_in_stock: boolean;
  default_notify_on: string;
}

export const api = {
  getDashboard: () => request<DashboardData>("/dashboard"),
  listSubscriptions: () => request<SubscriptionItem[]>("/subscriptions"),
  addSubscription: (article: number) =>
    request<SubscriptionItem>("/subscriptions", {
      method: "POST",
      body: JSON.stringify({ article }),
    }),
  deleteSubscription: (article: number) =>
    request<void>(`/subscriptions/${article}`, { method: "DELETE" }),
  updateSubscription: (
    article: number,
    patch: { target_price?: number | null; notify_on?: string; paused?: boolean },
  ) =>
    request<SubscriptionItem>(`/subscriptions/${article}`, {
      method: "PATCH",
      body: JSON.stringify(patch),
    }),
  getProductHistory: (article: number, rangeDays = 90) =>
    request<PricePoint[]>(`/products/${article}/history?range_days=${rangeDays}`),
  getMe: () => request<MeData>("/me"),
  updateMe: (patch: Partial<Omit<MeData, "telegram_id" | "username">>) =>
    request<MeData>("/me", { method: "PATCH", body: JSON.stringify(patch) }),
  deleteMe: () => request<void>("/me", { method: "DELETE" }),
};
