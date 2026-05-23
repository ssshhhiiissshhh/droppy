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
    <div className="flex flex-col min-h-screen bg-tg-bg text-tg-text">
      <main className="flex-1 overflow-y-auto">
        <Outlet />
      </main>
      {!hideTabs && <BottomTabs />}
    </div>
  );
}
