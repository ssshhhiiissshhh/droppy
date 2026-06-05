"""Клиент к публичным endpoints Wildberries для текущих и исторических цен."""

import asyncio
import json
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import httpx
import structlog

from marketmon.config import settings
from marketmon.outbound import wb_outbound_gate

logger = structlog.get_logger(__name__)

CARD_DETAIL_URL = "https://card.wb.ru/cards/v4/detail"
# История цен. Первый рабочий из двух вариантов — используем basket-NN.wbbasket.ru,
# fallback на старый wbx-content-v2.
# Префикс basket вычисляется детерминированно из артикула.
HISTORY_URL_NEW = (
    "https://basket-{basket:02d}.wbbasket.ru/vol{vol}/part{part}/{article}/info/price-history.json"
)
HISTORY_URL_FALLBACK = "https://wbx-content-v2.wbstatic.net/price-history/{article}.json"

# Картинка товара. c246x328 — для списка, c516x688 — для деталей. /1.webp = первое фото.
IMAGE_URL_TEMPLATE = (
    "https://basket-{basket:02d}.wbbasket.ru/vol{vol}/part{part}/{article}/images/c516x688/1.webp"
)
USER_AGENT = "Mozilla/5.0 (Droppy price tracker)"


class WBUnavailableError(RuntimeError):
    """WB card API is temporarily unavailable."""


@dataclass(frozen=True, slots=True)
class CardInfo:
    """Текущее состояние товара с card.wb.ru."""

    article: int
    name: str
    brand: str | None
    price: int | None  # копейки
    in_stock: bool
    image_url: str | None
    rating: float | None
    reviews_count: int | None


@dataclass(frozen=True, slots=True)
class PricePoint:
    """Одна точка истории цен."""

    timestamp_unix: int
    price: int  # копейки


# Эмпирическая таблица vol → basket. Каждый шаг ≈ 312/216/144 vol'ов в зависимости от диапазона.
# WB регулярно добавляет новые баскеты — если попали в "хвост" таблицы и не угадали, есть
# fallback-скан соседних баскетов в find_image_url.
_BASKET_RANGES: tuple[tuple[int, int], ...] = (
    (143, 1),
    (287, 2),
    (431, 3),
    (719, 4),
    (1007, 5),
    (1061, 6),
    (1115, 7),
    (1169, 8),
    (1313, 9),
    (1601, 10),
    (1655, 11),
    (1919, 12),
    (2045, 13),
    (2189, 14),
    (2405, 15),
    (2621, 16),
    (2837, 17),
    (3053, 18),
    (3269, 19),
    (3485, 20),
    (3701, 21),
    (3917, 22),
    (4133, 23),
    (4349, 24),
    (4565, 25),
    (4877, 26),
    (5189, 27),
    (5501, 28),
    (5813, 29),
    (6125, 30),
    (6437, 31),
    (6749, 32),
    (7061, 33),
    (7373, 34),
    (7685, 35),
    (7997, 36),
    (8309, 37),
    (8621, 38),
    (8933, 39),
    (9245, 40),
    (9557, 41),
    (9869, 42),
    (10181, 43),
    (10493, 44),
    (10805, 45),
    (11117, 46),
    (11429, 47),
    (11741, 48),
    (12053, 49),
    (12365, 50),
    (12677, 51),
    (12989, 52),
    (13301, 53),
    (13613, 54),
    (13925, 55),
    (14237, 56),
    (14549, 57),
    (14861, 58),
    (15173, 59),
    (15485, 60),
)


def _basket_for_article(article: int) -> tuple[int, int, int]:
    """По артикулу WB вычисляем (vol, part, basket_number)."""
    vol = article // 100_000
    part = article // 1_000
    for upper, basket in _BASKET_RANGES:
        if vol <= upper:
            return vol, part, basket
    # Артикул за хвостом таблицы — приблизительно: дальше каждые ~312 vol = +1 basket
    extrapolated = 60 + (vol - 15485) // 312
    return vol, part, max(extrapolated, 60)


def image_url_for_article(article: int) -> str:
    """Быстро построить вероятный URL первой картинки товара."""
    vol, part, basket = _basket_for_article(article)
    return IMAGE_URL_TEMPLATE.format(basket=basket, vol=vol, part=part, article=article)


class WBClient:
    """Тонкая обёртка над публичными endpoints WB."""

    def __init__(self, timeout: float = 10.0):
        self._timeout = timeout
        self._client = httpx.AsyncClient(
            timeout=timeout,
            headers={"User-Agent": USER_AGENT},
        )

    async def close(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> "WBClient":
        return self

    async def __aexit__(self, *_: Any) -> None:
        await self.close()

    async def fetch_cards(self, articles: list[int]) -> list[CardInfo]:
        """Получить текущее состояние до 100 товаров за один запрос."""
        if not articles:
            return []
        if len(articles) > 100:
            raise ValueError("Не больше 100 артикулов за раз")

        params = {
            "appType": "1",
            "curr": "rub",
            "dest": "-1257786",
            "nm": ";".join(str(a) for a in articles),
        }
        url = f"{CARD_DETAIL_URL}?{urlencode(params)}"
        payload = None
        for attempt in range(settings.wb_transient_retries + 1):
            await wb_outbound_gate.wait(min_interval_seconds=settings.wb_request_delay_seconds)
            try:
                # WB currently blocks httpx from some datacenter networks with 403,
                # while the same request through Python's standard HTTP client works.
                payload = await asyncio.to_thread(self._fetch_json_with_urllib, url)
                break
            except HTTPError as exc:
                if (
                    exc.code in {429, 500, 502, 503, 504}
                    and attempt < settings.wb_transient_retries
                ):
                    await asyncio.sleep(2**attempt)
                    continue
                logger.warning("wb_cards_failed", count=len(articles), status=exc.code)
                raise WBUnavailableError("Wildberries card API is unavailable") from exc
            except (OSError, ValueError) as exc:
                logger.warning("wb_cards_failed", count=len(articles), error=str(exc))
                raise WBUnavailableError("Wildberries card API is unavailable") from exc

        if payload is None:
            raise WBUnavailableError("Wildberries card API is unavailable")

        # v4 кладёт products в корень, у v1/v2 раньше было payload["data"]["products"].
        # На всякий случай поддерживаем оба варианта, если WB снова поменяют формат.
        products = payload.get("products") or payload.get("data", {}).get("products", [])
        return [self._parse_card(p) for p in products]

    def _fetch_json_with_urllib(self, url: str) -> Any:
        request = Request(url, headers={"User-Agent": USER_AGENT})
        with urlopen(request, timeout=self._timeout) as response:
            return json.load(response)

    async def fetch_price_history(self, article: int) -> list[PricePoint]:
        """Получить полную историю цен товара. Пробуем basket, затем wbx fallback."""
        vol, part, basket = _basket_for_article(article)
        urls = [
            HISTORY_URL_NEW.format(basket=basket, vol=vol, part=part, article=article),
            HISTORY_URL_FALLBACK.format(article=article),
        ]
        for url in urls:
            try:
                await wb_outbound_gate.wait(min_interval_seconds=settings.wb_request_delay_seconds)
                response = await self._client.get(url)
                if response.status_code == 404:
                    continue
                response.raise_for_status()
                payload = response.json()
                return self._parse_history(payload)
            except httpx.HTTPError as exc:
                logger.warning("wb_history_failed", url=url, error=str(exc))
                continue

        # Истории нет — у нового товара ещё может не быть точек
        return []

    async def find_image_url(self, article: int) -> str | None:
        """Найти URL первой фотки товара.

        Сначала пробуем basket по таблице. Если 404 — сканируем ±5 баскетов вокруг.
        WB периодически добавляет новые баскеты, поэтому эмпирическая таблица может промазать.
        """
        vol, part, primary_basket = _basket_for_article(article)
        # Кандидаты: основной угаданный, потом ±1, ±2, ..., ±5
        offsets = [0, 1, -1, 2, -2, 3, -3, 4, -4, 5, -5]
        await wb_outbound_gate.wait(min_interval_seconds=settings.wb_request_delay_seconds)
        for offset in offsets:
            basket = primary_basket + offset
            if basket < 1 or basket > 110:
                continue
            url = IMAGE_URL_TEMPLATE.format(basket=basket, vol=vol, part=part, article=article)
            try:
                response = await self._client.head(url)
                if response.status_code == 200:
                    return url
            except httpx.HTTPError as exc:
                logger.warning("wb_image_head_failed", url=url, error=str(exc))
                continue
        return None

    async def sleep_rate_limit(self) -> None:
        """Усыпиться между батчами для соблюдения rate limit."""
        await asyncio.sleep(settings.wb_request_delay_seconds)

    @staticmethod
    def _parse_card(raw: dict[str, Any]) -> CardInfo:
        sizes = raw.get("sizes") or []
        # Цена в копейках. В v4 актуальная цена — sizes[N].price.product (то что платит покупатель).
        # basic — цена до скидки. Старые версии API использовали price.total — поддерживаем как fallback.
        price: int | None = None
        in_stock = False
        for size in sizes:
            size_price_block = size.get("price") or {}
            size_price = (
                size_price_block.get("product")
                or size_price_block.get("total")
                or size_price_block.get("RUB")
            )
            if size_price:
                price = int(size_price) if price is None else min(price, int(size_price))
            for stock in size.get("stocks") or []:
                if int(stock.get("qty", 0)) > 0:
                    in_stock = True

        return CardInfo(
            article=int(raw["id"]),
            name=str(raw.get("name") or ""),
            brand=raw.get("brand"),
            price=price,
            in_stock=in_stock,
            image_url=None,  # формируется по basket-NN, добавим позже
            rating=float(raw["reviewRating"]) if raw.get("reviewRating") is not None else None,
            reviews_count=int(raw["feedbacks"]) if raw.get("feedbacks") is not None else None,
        )

    @staticmethod
    def _parse_history(raw: Any) -> list[PricePoint]:
        if not isinstance(raw, list):
            return []
        points: list[PricePoint] = []
        for item in raw:
            try:
                dt = int(item["dt"])
                price_block = item.get("price") or {}
                rub = price_block.get("RUB")
                if rub is None:
                    continue
                points.append(PricePoint(timestamp_unix=dt, price=int(rub)))
            except (KeyError, ValueError, TypeError):
                continue
        return points
