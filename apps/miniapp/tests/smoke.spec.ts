import { expect, test } from "@playwright/test";

const products = Array.from({ length: 24 }, (_, index) => ({
  id: index + 1,
  marketplace: "wildberries",
  external_id: String(1000000 + index),
  canonical_url: null,
  name: `Smoke product ${index + 1}`,
  brand: "WB",
  image_url: null,
  last_price: 500000 + index * 10000,
  last_in_stock: true,
  added_price: 520000 + index * 10000,
  added_at: new Date(Date.UTC(2026, 0, 1, 12, index)).toISOString(),
  target_price: null,
  notify_on: "any_drop",
  paused: false,
}));

test.beforeEach(async ({ page }) => {
  await page.route("**/api/v1/me", async (route) => {
    await route.fulfill({
      contentType: "application/json",
      json: {
        telegram_id: 1,
        username: "smoke",
        notifications_enabled: true,
        notify_back_in_stock: true,
        default_notify_on: "any_drop",
        ozon_checks_balance: 0,
      },
    });
  });

  await page.route("**/api/v1/dashboard", async (route) => {
    await route.fulfill({
      contentType: "application/json",
      json: {
        tracked_count: products.length,
        saved_kopecks: 0,
        referrals_count: 0,
        slot_limit: 50,
        slot_used: products.length,
        ozon_checks_balance: 0,
      },
    });
  });

  await page.route("**/api/v1/subscriptions", async (route) => {
    await route.fulfill({
      contentType: "application/json",
      json: products,
    });
  });
});

test("keeps bottom tabs visible while product list scrolls", async ({ page }) => {
  await page.goto("/?dev_user=1");

  await expect(page.getByRole("heading", { name: "Droppy" })).toBeVisible();
  await expect(page.getByText("Smoke product 1", { exact: true })).toBeVisible();

  const main = page.locator("main");
  const nav = page.locator("nav");

  await main.evaluate((element) => {
    element.scrollTop = element.scrollHeight;
  });

  await expect(page.getByText("Smoke product 24", { exact: true })).toBeVisible();
  await expect(nav.getByText("Профиль")).toBeVisible();
  await expect(nav.getByText("Уведомления")).toBeVisible();

  const navBox = await nav.boundingBox();
  const viewport = page.viewportSize();
  expect(navBox).not.toBeNull();
  expect(viewport).not.toBeNull();
  expect(navBox!.y + navBox!.height).toBeLessThanOrEqual(viewport!.height);
});
