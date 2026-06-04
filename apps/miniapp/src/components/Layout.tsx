import { Outlet, useLocation } from "react-router-dom";

import { BottomTabs } from "./BottomTabs";

/**
 * Главный layout: контент + bottom tab bar.
 * На детальной странице товара tab bar скрываем — это push поверх главных вкладок.
 */
export function Layout() {
  const location = useLocation();
  const hideTabs = location.pathname.startsWith("/products/");

  return (
    <div className="flex h-screen h-dvh flex-col overflow-hidden bg-tg-bg text-tg-text">
      <main className="min-h-0 flex-1 overflow-y-auto overscroll-contain">
        <Outlet />
      </main>
      {!hideTabs && <BottomTabs />}
    </div>
  );
}
