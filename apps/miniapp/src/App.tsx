import { Route, Routes } from "react-router-dom";

import { AppAccessGate } from "./components/AppAccessGate";
import { Layout } from "./components/Layout";
import { ProductDetail } from "./pages/ProductDetail";
import { ProductList } from "./pages/ProductList";
import { Profile } from "./pages/Profile";
import { Settings } from "./pages/Settings";

export default function App() {
  return (
    <AppAccessGate>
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
