/**
 * Тонкая обёртка над window.Telegram.WebApp.
 * Используем стандартный SDK (telegram-web-app.js), без сторонних либ — меньше зависимостей.
 */

interface TelegramWebApp {
  initData: string;
  initDataUnsafe: {
    user?: { id: number; username?: string; first_name?: string };
    start_param?: string;
  };
  themeParams: Record<string, string>;
  colorScheme: "light" | "dark";
  ready: () => void;
  expand: () => void;
  close: () => void;
  MainButton: {
    setText: (text: string) => void;
    show: () => void;
    hide: () => void;
    onClick: (cb: () => void) => void;
  };
  HapticFeedback: {
    impactOccurred: (style: "light" | "medium" | "heavy") => void;
    notificationOccurred: (type: "error" | "success" | "warning") => void;
  };
}

declare global {
  interface Window {
    Telegram?: { WebApp: TelegramWebApp };
  }
}

export function getTelegram(): TelegramWebApp | null {
  return window.Telegram?.WebApp ?? null;
}

export function isInTelegram(): boolean {
  return getTelegram() !== null && Boolean(getTelegram()?.initData);
}

/** ID dev-юзера, который подставляется когда мини-апп открыт в обычном браузере. */
export function getDevUserId(): number | null {
  const raw = import.meta.env.VITE_DEV_USER_ID;
  if (!raw) return null;
  const id = Number(raw);
  return Number.isFinite(id) ? id : null;
}

export function getInitData(): string {
  return getTelegram()?.initData ?? "";
}

export function getCurrentUser() {
  const tgUser = getTelegram()?.initDataUnsafe?.user;
  if (tgUser) return tgUser;
  // Dev fallback — синтетический юзер, чтобы UI мог отрисовать профиль вне TG
  const devId = getDevUserId();
  if (devId !== null) {
    return { id: devId, username: "dev", first_name: "Dev" };
  }
  return undefined;
}

export function getStartParam(): string | undefined {
  return getTelegram()?.initDataUnsafe?.start_param;
}

export function notifyReady() {
  const tg = getTelegram();
  if (tg) {
    tg.ready();
    tg.expand();
  }
}

export function hapticImpact(style: "light" | "medium" | "heavy" = "light") {
  getTelegram()?.HapticFeedback?.impactOccurred(style);
}

export function hapticNotify(type: "success" | "warning" | "error") {
  getTelegram()?.HapticFeedback?.notificationOccurred(type);
}
