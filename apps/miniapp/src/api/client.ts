import { getInitData } from "@/lib/telegram";

const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const initData = getInitData();
  const response = await fetch(`${BASE_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      Authorization: `tma ${initData}`,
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
  image_url: string | null;
  last_price: number | null;
  added_price: number;
  target_price: number | null;
  notify_on: string;
  paused: boolean;
}

export interface PricePoint {
  observed_at: string;
  price: number;
  in_stock: boolean;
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
};
