import { useEffect } from "react";
import { Route, Routes, useLocation } from "react-router-dom";

import { AppAccessGate } from "./components/AppAccessGate";
import { Layout } from "./components/Layout";
import { trackPageView } from "./lib/yandexMetrika";
import { ProductDetail } from "./pages/ProductDetail";
import { ProductList } from "./pages/ProductList";
import { Profile } from "./pages/Profile";
import { Settings } from "./pages/Settings";

let lastTrackedPath: string | null = null;

function AnalyticsRouteTracker() {
  const location = useLocation();

  useEffect(() => {
    const path = `${location.pathname}${location.search}${location.hash}`;
    if (path === lastTrackedPath) return;
    lastTrackedPath = path;
    trackPageView(path);
  }, [location]);

  return null;
}

export default function App() {
  return (
    <AppAccessGate>
      <AnalyticsRouteTracker />
      <Routes>
        <Route element={<Layout />}>
          <Route path="/" element={<ProductList />} />
          <Route path="/profile" element={<Profile />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="/products/:productId" element={<ProductDetail />} />
        </Route>
      </Routes>
    </AppAccessGate>
  );
}
