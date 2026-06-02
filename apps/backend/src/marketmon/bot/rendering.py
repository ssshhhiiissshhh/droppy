"""Рендер сообщений бота. Pure-функции, чтобы покрывать тестами без TG/БД."""

from dataclasses import dataclass
from html import escape


@dataclass(frozen=True, slots=True)
class SubscriptionView:
    """Минимум данных о подписке для рендера в /list."""

    product_id: int
    marketplace: str
    name: str
    current_price: int | None  # копейки
    added_price: int  # копейки
    in_stock: bool


def _fmt_price(kop: int | None) -> str:
    if kop is None:
        return "—"
    return f"{kop / 100:,.0f} ₽".replace(",", " ")


def _delta_line(view: SubscriptionView) -> str:
    """Дельта от цены добавления: 'сэкономил X' или 'подорожал на X' или нейтрально."""
    if view.current_price is None or view.added_price <= 0:
        return ""
    diff = view.current_price - view.added_price
    if diff == 0:
        return "цена не менялась"
    abs_diff_str = _fmt_price(abs(diff))
    pct = abs(diff) * 100 // view.added_price
    if diff < 0:
        return f"✓ дешевле на {abs_diff_str} (−{pct}%)"
    return f"⬆ дороже на {abs_diff_str} (+{pct}%)"


def render_subscription_list(views: list[SubscriptionView]) -> str:
    """Собрать HTML-сообщение со списком подписок."""
    if not views:
        return (
            "У тебя пока нет подписок.\n\n"
            "Пришли ссылку на товар Wildberries или Ozon — и я начну следить за ценой."
        )

    lines = [f"📋 <b>Твои подписки ({len(views)})</b>", ""]
    for i, v in enumerate(views, start=1):
        name = v.name if len(v.name) <= 60 else v.name[:57] + "…"
        name = escape(name)
        price = _fmt_price(v.current_price)
        stock = "" if v.in_stock else " <i>нет в наличии</i>"
        lines.append(f"{i}. <b>{name}</b>")
        lines.append(f"   [{v.marketplace.upper()}] {price}{stock}")
        delta = _delta_line(v)
        if delta:
            lines.append(f"   <i>{delta}</i>")
        lines.append("")

    lines.append("Нажми ❌ чтобы перестать следить.")
    return "\n".join(lines).rstrip()


def short_name_for_button(name: str, max_len: int = 24) -> str:
    """Сокращённое имя для inline-кнопки (длина callback'а не растёт от этого, но кнопка обрезается TG)."""
    if len(name) <= max_len:
        return name
    return name[: max_len - 1] + "…"
