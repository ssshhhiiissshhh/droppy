from types import SimpleNamespace
from unittest.mock import AsyncMock

from marketmon.config import settings
from marketmon.db.models import AlertLog, Product, Subscription
from marketmon.worker.jobs import _send_alert


class RecordingSession:
    def __init__(self) -> None:
        self.added: list[object] = []

    def add(self, obj: object) -> None:
        self.added.append(obj)


async def test_price_drop_alert_includes_delta_and_product_button(monkeypatch) -> None:
    monkeypatch.setattr(settings, "miniapp_url", "https://droppy.example/app")
    bot = SimpleNamespace(send_message=AsyncMock())
    session = RecordingSession()
    sub = Subscription(user_id=1001, product_id=321, added_price=100000)
    product = Product(id=321, external_id="123", name="Джинсы багги", last_price=90000)

    await _send_alert(
        bot=bot,
        session=session,
        sub=sub,
        product=product,
        alert_type="price_drop",
        triggered_price=90000,
    )

    bot.send_message.assert_awaited_once()
    user_id, text = bot.send_message.await_args.args
    reply_markup = bot.send_message.await_args.kwargs["reply_markup"]

    assert user_id == 1001
    assert "Джинсы багги" in text
    assert "Цена упала до <b>900 ₽</b>" in text
    assert "дешевле на <b>100 ₽ (−10%)</b>" in text
    assert reply_markup.inline_keyboard[0][0].text == "Открыть карточку в Droppy"
    assert (
        reply_markup.inline_keyboard[0][0].web_app.url == "https://droppy.example/app/products/321"
    )
    assert len(session.added) == 1
    assert isinstance(session.added[0], AlertLog)


async def test_back_in_stock_alert_includes_product_button(monkeypatch) -> None:
    monkeypatch.setattr(settings, "miniapp_url", "https://droppy.example/app/")
    bot = SimpleNamespace(send_message=AsyncMock())
    session = RecordingSession()
    sub = Subscription(user_id=1001, product_id=321, added_price=100000)
    product = Product(id=321, external_id="123", name="Джинсы багги")

    await _send_alert(
        bot=bot,
        session=session,
        sub=sub,
        product=product,
        alert_type="back_in_stock",
        triggered_price=100000,
    )

    reply_markup = bot.send_message.await_args.kwargs["reply_markup"]

    assert "снова в наличии" in bot.send_message.await_args.args[1]
    assert (
        reply_markup.inline_keyboard[0][0].web_app.url == "https://droppy.example/app/products/321"
    )
