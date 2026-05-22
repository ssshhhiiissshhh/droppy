import { Route, Routes, Link } from "react-router-dom";

import { Dashboard } from "./pages/Dashboard";
import { ProductList } from "./pages/ProductList";
import { ProductDetail } from "./pages/ProductDetail";

export default function App() {
  return (
    <div className="min-h-screen flex flex-col">
      <header className="px-4 py-3 border-b border-tg-secondary-bg sticky top-0 bg-tg-bg">
        <nav className="flex gap-4 text-sm">
          <Link to="/" className="font-semibold">
            Droppy
          </Link>
          <Link to="/products" className="text-tg-hint hover:text-tg-link">
            Список
          </Link>
        </nav>
      </header>
      <main className="flex-1 p-4">
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/products" element={<ProductList />} />
          <Route path="/products/:article" element={<ProductDetail />} />
        </Routes>
      </main>
    </div>
  );
}
