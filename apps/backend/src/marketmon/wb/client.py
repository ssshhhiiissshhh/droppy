"""Клиент к публичным endpoints Wildberries для текущих и исторических цен."""

import asyncio
from dataclasses import dataclass
from typing import Any

import httpx
import structlog

from marketmon.config import settings

logger = structlog.get_logger(__name__)

CARD_DETAIL_URL = "https://card.wb.ru/cards/v4/detail"
# История цен. Первый рабочий из двух вариантов — используем basket-NN.wbbasket.ru,
# fallback на старый wbx-content-v2.
# Префикс basket вычисляется детерминированно из артикула.
HISTORY_URL_NEW = (
    "https://basket-{basket}.wbbasket.ru/vol{vol}/part{part}/{article}/info/price-history.json"
)
HISTORY_URL_FALLBACK = "https://wbx-content-v2.wbstatic.net/price-history/{article}.json"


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


def _basket_for_article(article: int) -> tuple[int, int, str]:
    """По артикулу WB вычисляем (vol, part, basket-NN)."""
    vol = article // 100_000
    part = article // 1_000

    # Маппинг vol → basket. Эмпирический; WB периодически добавляет новые баскеты.
    if vol <= 143:
        basket = "01"
    elif vol <= 287:
        basket = "02"
    elif vol <= 431:
        basket = "03"
    elif vol <= 719:
        basket = "04"
    elif vol <= 1007:
        basket = "05"
    elif vol <= 1061:
        basket = "06"
    elif vol <= 1115:
        basket = "07"
    elif vol <= 1169:
        basket = "08"
    elif vol <= 1313:
        basket = "09"
    elif vol <= 1601:
        basket = "10"
    elif vol <= 1655:
        basket = "11"
    elif vol <= 1919:
        basket = "12"
    elif vol <= 2045:
        basket = "13"
    elif vol <= 2189:
        basket = "14"
    elif vol <= 2405:
        basket = "15"
    elif vol <= 2621:
        basket = "16"
    elif vol <= 2837:
        basket = "17"
    elif vol <= 3053:
        basket = "18"
    elif vol <= 3269:
        basket = "19"
    else:
        basket = "20"

    return vol, part, basket


class WBClient:
    """Тонкая обёртка над публичными endpoints WB."""

    def __init__(self, timeout: float = 10.0):
        self._client = httpx.AsyncClient(
            timeout=timeout,
            headers={"User-Agent": "Mozilla/5.0 (Droppy price tracker)"},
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
        response = await self._client.get(CARD_DETAIL_URL, params=params)
        response.raise_for_status()
        payload = response.json()

        # v4 кладёт products в корень, у v1/v2 раньше было payload["data"]["products"].
        # На всякий случай поддерживаем оба варианта, если WB снова поменяют формат.
        products = payload.get("products") or payload.get("data", {}).get("products", [])
        return [self._parse_card(p) for p in products]

    async def fetch_price_history(self, article: int) -> list[PricePoint]:
        """Получить полную историю цен товара. Пробуем basket, затем wbx fallback."""
        vol, part, basket = _basket_for_article(article)
        urls = [
            HISTORY_URL_NEW.format(basket=basket, vol=vol, part=part, article=article),
            HISTORY_URL_FALLBACK.format(article=article),
        ]
        for url in urls:
            try:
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
