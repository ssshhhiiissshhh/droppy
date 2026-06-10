# Ozon monitoring: implementation boundary

Checked on 2026-06-10.

## Confirmed facts

- Ozon documents a Seller API at <https://docs.ozon.ru/api/seller/>.
- A live `POST https://api-seller.ozon.ru/v5/product/info/prices` request without
  seller credentials returns HTTP 401:
  `Client-Id and Api-Key headers are required`.
- Plain `httpx` requests to the public product page and storefront JSON endpoint
  return HTTP 403 with an Ozon anti-bot incident ID after redirect from the
  current development network:
  - `https://www.ozon.ru/product/<sku>/`
  - `https://api.ozon.ru/composer-api.bx/page/json/v2?url=/product/<sku>`
- `curl_cffi` with browser impersonation can currently read Ozon storefront JSON
  for a small tested SKU set. Useful fields are nested in `widgetStates`: title,
  cover image, availability, Ozon Card price, regular price and original price.
- Ozon publishes legal documents under <https://docs.ozon.ru/legal/>. Direct
  access from the current development network loops through anti-bot redirects,
  so the full current terms could not be reviewed reliably from this
  environment.

## Product decision

Droppy must not bypass Ozon access controls. The storefront JSON endpoint is an
undocumented internal surface and remains operationally risky even when it can
currently be called with a browser-like transport.

Droppy tries the storefront JSON source first because it provides richer product
card data. The external ImPrice parser API remains a fallback source documented
at <https://docs.google.com/document/d/1TwVeJRDhjR6Q2qhDyjSU-2Sj55rtk4QIL18Nx2zOd7w/edit>.
Polling is still disabled by default because Ozon monitoring consumes paid
checks and storefront access may fail or be blocked.

Storefront JSON provides title, image URL, buyer-facing availability, regular
price, original price and Ozon Card price. Droppy stores Ozon Card price as the
main tracked price when it is present, because it is the lowest buyer-facing
price shown in the storefront. The regular price and original price are stored
in `Product.price_details`. ImPrice provides only the final green storefront
price and product status.

Neither source provides Ozon historical prices. Droppy starts Ozon price history
from the first successful check and then appends its own snapshots.

Seller API is not a substitute: it requires a seller account and does not solve
monitoring arbitrary products selected by buyers.

## Implemented foundation

- Products use an internal Droppy ID plus `(marketplace, external_id)`.
- Existing WB article values remain internal IDs during migration, preserving
  old links, subscriptions and price history.
- Long Ozon product URLs are recognized. Bare numeric input remains WB for
  backwards compatibility.
- Ozon short links (`ozon.ru/t/...`) are resolved through one request to the
  public share redirect endpoint. Droppy does not follow the redirect for short
  link resolution and accepts only an Ozon product URL target.
- Product card hydration uses Ozon storefront JSON through `curl_cffi` browser
  impersonation when `OZON_STOREFRONT_ENABLED=true`.
- If storefront hydration fails for a SKU, `OzonClient` falls back to ImPrice
  when credentials are configured.
- The worker polls WB and Ozon once per day at `PRICE_POLL_HOUR_UTC`.
- The worker polls Ozon only when `OZON_POLL_ENABLED=true`.

## MVP credits

- A new user starts with 30 Ozon checks.
- Adding a valid Ozon product consumes one check immediately.
- Every active Ozon subscription consumes one check after its daily provider
  result is received. A paused subscription does not consume checks.
- A tracked Ozon product remains in the list after the balance reaches zero,
  but its guaranteed updates and alerts stop until the balance is replenished.
- When an invited user adds the first valid product, the inviter receives 30
  additional Ozon checks. The existing referral slot bonus remains unchanged.
- Telegram Stars packages: 30 checks for 10 Stars, 100 checks for 30 Stars,
  and 300 checks for 90 Stars.
- Shared product rows are an MVP optimization: if another funded subscriber
  triggers a provider refresh for the same Ozon SKU, an unfunded subscriber may
  see the cached product price change, but does not receive a guaranteed poll
  or an alert.

## Telegram Stars operations

- Digital goods inside Telegram are invoiced in `XTR` with one labeled price,
  following <https://core.telegram.org/bots/payments-stars> and
  <https://core.telegram.org/bots/api#sendinvoice>.
- The bot exposes `/terms` and `/paysupport`. The shop links the terms before
  package buttons and states that clicking a purchase button confirms consent.
- Successful payments are stored by Telegram payment charge ID before credits
  are added. Replayed updates therefore do not add the same package twice.
- For a supported refund request, use the stored Telegram payment charge ID
  with the Bot API `refundStarPayment` method:
  <https://core.telegram.org/bots/api#refundstarpayment>.

## Next adapter contract

The selected Ozon source should provide:

- SKU or another stable external ID;
- canonical product URL;
- title, brand and image URL;
- Ozon Card price in kopecks when available;
- regular buyer-facing price in kopecks separately;
- availability and the region used for the check;
- documented rate limits and allowed caching period.
