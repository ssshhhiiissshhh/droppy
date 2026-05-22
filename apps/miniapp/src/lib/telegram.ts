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

export function getInitData(): string {
  return getTelegram()?.initData ?? "";
}

export function getCurrentUser() {
  return getTelegram()?.initDataUnsafe?.user;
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
