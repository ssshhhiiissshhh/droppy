type MetrikaOptions = {
  accurateTrackBounce: boolean;
  clickmap: boolean;
  defer: boolean;
  ecommerce?: string;
  referrer: string;
  ssr: boolean;
  trackLinks: boolean;
  url: string;
  webvisor: boolean;
};

type YmFunction = (
  counterId: number,
  method: "init" | "hit" | "reachGoal",
  ...args: unknown[]
) => void;

declare global {
  interface Window {
    dataLayer?: unknown[];
    ym?: YmFunction & { a?: unknown[]; l?: number };
  }
}

const counterId = Number(import.meta.env.VITE_YANDEX_METRIKA_ID);
const isEnabled = Number.isInteger(counterId) && counterId > 0;

let initialized = false;

export function initYandexMetrika() {
  if (!isEnabled || initialized || typeof window === "undefined") return;
  initialized = true;

  window.ym =
    window.ym ||
    (function ymStub(...args: unknown[]) {
      (window.ym!.a = window.ym!.a || []).push(args);
    } as YmFunction);
  window.ym.l = Date.now();
  window.dataLayer = window.dataLayer || [];

  const script = document.createElement("script");
  const firstScript = document.getElementsByTagName("script")[0];
  script.async = true;
  script.src = `https://mc.yandex.ru/metrika/tag.js?id=${counterId}`;
  firstScript.parentNode?.insertBefore(script, firstScript);

  const options: MetrikaOptions = {
    accurateTrackBounce: true,
    clickmap: true,
    defer: true,
    ecommerce: "dataLayer",
    referrer: document.referrer,
    ssr: true,
    trackLinks: true,
    url: window.location.href,
    webvisor: true,
  };

  window.ym(counterId, "init", options);
}

export function trackPageView(path: string) {
  if (!isEnabled || typeof window === "undefined") return;
  initYandexMetrika();
  window.ym?.(counterId, "hit", path, { title: document.title });
}

export function trackGoal(goal: string, params?: Record<string, unknown>) {
  if (!isEnabled || typeof window === "undefined") return;
  initYandexMetrika();
  window.ym?.(counterId, "reachGoal", goal, params);
}
