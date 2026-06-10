import { getDevUserId, getInitData, isInTelegram } from "@/lib/telegram";
import { trackGoal } from "@/lib/yandexMetrika";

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
  ozon_checks_balance: number;
}

export interface SubscriptionItem {
  id: number;
  marketplace: "wildberries" | "ozon";
  external_id: string;
  canonical_url: string | null;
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

export function marketplaceProductUrl(sub: SubscriptionItem): string {
  if (sub.canonical_url) return sub.canonical_url;
  if (sub.marketplace === "ozon") return `https://www.ozon.ru/product/${sub.external_id}/`;
  return `https://www.wildberries.ru/catalog/${sub.external_id}/detail.aspx`;
}

export function marketplaceLabel(marketplace: SubscriptionItem["marketplace"]): string {
  return marketplace === "ozon" ? "Ozon" : "WB";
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
  ozon_checks_balance: number;
}

export const api = {
  getDashboard: () => request<DashboardData>("/dashboard"),
  listSubscriptions: () => request<SubscriptionItem[]>("/subscriptions"),
  addSubscription: async (article: number) => {
    const subscription = await request<SubscriptionItem>("/subscriptions", {
      method: "POST",
      body: JSON.stringify({ article }),
    });
    trackGoal("product_add");
    return subscription;
  },
  deleteSubscription: (productId: number) =>
    request<void>(`/subscriptions/${productId}`, { method: "DELETE" }).then((result) => {
      trackGoal("product_delete");
      return result;
    }),
  updateSubscription: async (
    productId: number,
    patch: { target_price?: number | null; notify_on?: string; paused?: boolean },
  ) => {
    const subscription = await request<SubscriptionItem>(`/subscriptions/${productId}`, {
      method: "PATCH",
      body: JSON.stringify(patch),
    });
    if ("target_price" in patch) trackGoal("target_set");
    return subscription;
  },
  getProductHistory: (productId: number, rangeDays = 90) =>
    request<PricePoint[]>(`/products/${productId}/history?range_days=${rangeDays}`),
  getMe: () => request<MeData>("/me"),
  updateMe: (patch: Partial<Omit<MeData, "telegram_id" | "username" | "ozon_checks_balance">>) =>
    request<MeData>("/me", { method: "PATCH", body: JSON.stringify(patch) }),
  deleteMe: () => request<void>("/me", { method: "DELETE" }),
};
