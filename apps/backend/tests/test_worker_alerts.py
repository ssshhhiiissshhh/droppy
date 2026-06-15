from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from marketmon.config import settings
from marketmon.db.models import AlertLog, Base, PriceHistory, Product, Subscription, User
from marketmon.worker import jobs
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

    sent = await _send_alert(
        bot=bot,
        session=session,
        sub=sub,
        product=product,
        alert_type="price_drop",
        triggered_price=90000,
    )

    assert sent is True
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


async def test_repeat_price_drop_alert_includes_local_range(monkeypatch) -> None:
    monkeypatch.setattr(settings, "miniapp_url", "https://droppy.example/app")
    bot = SimpleNamespace(send_message=AsyncMock())
    session = RecordingSession()
    sub = Subscription(user_id=1001, product_id=321, added_price=500000)
    product = Product(id=321, external_id="123", name="Джинсы багги", last_price=350000)

    await _send_alert(
        bot=bot,
        session=session,
        sub=sub,
        product=product,
        alert_type="price_drop",
        triggered_price=350000,
        reason="repeat_drop",
        reference_price=400000,
    )

    text = bot.send_message.await_args.args[1]

    assert "Цена снова снизилась: <b>4 000 ₽</b> → <b>3 500 ₽</b>" in text
    assert "От цены добавления: дешевле на <b>1 500 ₽ (−30%)</b>" in text


async def test_target_alert_uses_target_reached_copy(monkeypatch) -> None:
    monkeypatch.setattr(settings, "miniapp_url", "https://droppy.example/app")
    bot = SimpleNamespace(send_message=AsyncMock())
    session = RecordingSession()
    sub = Subscription(user_id=1001, product_id=321, added_price=500000, target_price=350000)
    product = Product(id=321, external_id="123", name="Джинсы багги", last_price=350000)

    await _send_alert(
        bot=bot,
        session=session,
        sub=sub,
        product=product,
        alert_type="price_drop",
        triggered_price=350000,
        reason="target_reached",
        reference_price=350000,
    )

    text = bot.send_message.await_args.args[1]

    assert "Цена достигла цели: <b>3 500 ₽</b>" in text
    assert "Цель: <b>3 500 ₽</b>" in text
    assert "От цены добавления: дешевле на <b>1 500 ₽ (−30%)</b>" in text


async def test_back_in_stock_alert_includes_product_button(monkeypatch) -> None:
    monkeypatch.setattr(settings, "miniapp_url", "https://droppy.example/app/")
    bot = SimpleNamespace(send_message=AsyncMock())
    session = RecordingSession()
    sub = Subscription(user_id=1001, product_id=321, added_price=100000)
    product = Product(id=321, external_id="123", name="Джинсы багги")

    sent = await _send_alert(
        bot=bot,
        session=session,
        sub=sub,
        product=product,
        alert_type="back_in_stock",
        triggered_price=100000,
    )

    assert sent is True
    reply_markup = bot.send_message.await_args.kwargs["reply_markup"]

    assert "снова в наличии" in bot.send_message.await_args.args[1]
    assert (
        reply_markup.inline_keyboard[0][0].web_app.url == "https://droppy.example/app/products/321"
    )


async def test_worker_persists_smart_alert_state_for_repeat_drops(monkeypatch) -> None:
    monkeypatch.setattr(settings, "miniapp_url", "https://droppy.example/app")
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False)

    async with Session() as session:
        session.add_all(
            [
                User(telegram_id=1001),
                Product(
                    id=321,
                    marketplace="wildberries",
                    external_id="123",
                    name="Джинсы багги",
                    last_price=500000,
                    last_in_stock=True,
                ),
                Subscription(
                    user_id=1001,
                    product_id=321,
                    added_price=500000,
                    notify_on="any_drop",
                ),
            ]
        )
        await session.commit()

    @asynccontextmanager
    async def test_session():
        async with Session() as session:
            yield session
            await session.commit()

    monkeypatch.setattr(jobs, "get_session", test_session)
    bot = SimpleNamespace(send_message=AsyncMock())

    async with Session() as session:
        product = await session.get(Product, 321)
    await jobs._update_product_state(bot=bot, product=product, price=300000, in_stock=True)

    async with Session() as session:
        sub = await session.get(Subscription, {"user_id": 1001, "product_id": 321})
        product = await session.get(Product, 321)
        alerts = (await session.execute(select(AlertLog))).scalars().all()
    assert sub is not None
    assert sub.last_price_alert_price == 300000
    assert sub.max_price_since_alert == 300000
    assert len(alerts) == 1

    await jobs._update_product_state(bot=bot, product=product, price=400000, in_stock=True)

    async with Session() as session:
        sub = await session.get(Subscription, {"user_id": 1001, "product_id": 321})
        product = await session.get(Product, 321)
    assert sub is not None
    assert sub.last_price_alert_price == 300000
    assert sub.max_price_since_alert == 400000
    assert bot.send_message.await_count == 1

    await jobs._update_product_state(bot=bot, product=product, price=350000, in_stock=True)

    async with Session() as session:
        sub = await session.get(Subscription, {"user_id": 1001, "product_id": 321})
        alerts = (await session.execute(select(AlertLog))).scalars().all()
    assert sub is not None
    assert sub.last_price_alert_price == 350000
    assert sub.max_price_since_alert == 350000
    assert len(alerts) == 2
    assert bot.send_message.await_count == 2
    assert "Цена снова снизилась" in bot.send_message.await_args.args[1]

    await engine.dispose()


async def test_wb_missing_card_marks_out_of_stock_and_return_sends_alert(monkeypatch) -> None:
    monkeypatch.setattr(settings, "miniapp_url", "https://droppy.example/app")
    monkeypatch.setattr(settings, "wb_batch_size", 10)
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False)

    async with Session() as session:
        session.add_all(
            [
                User(telegram_id=1001, notify_back_in_stock=True),
                Product(
                    id=321,
                    marketplace="wildberries",
                    external_id="123",
                    name="iPhone",
                    last_price=100000,
                    last_in_stock=True,
                ),
                Subscription(
                    user_id=1001,
                    product_id=321,
                    added_price=100000,
                    notify_on="any_drop",
                ),
            ]
        )
        await session.commit()

    @asynccontextmanager
    async def test_session():
        async with Session() as session:
            yield session
            await session.commit()

    responses = [
        [],
        [SimpleNamespace(article=123, price=100000, in_stock=True)],
    ]

    class FakeWBClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

        async def fetch_cards(self, articles):
            assert articles == [123]
            return responses.pop(0)

    monkeypatch.setattr(jobs, "get_session", test_session)
    monkeypatch.setattr(jobs, "WBClient", FakeWBClient)
    bot = SimpleNamespace(send_message=AsyncMock())

    await jobs._poll_wb_prices(bot)

    async with Session() as session:
        product = await session.get(Product, 321)
        history = (await session.execute(select(PriceHistory))).scalars().all()
    assert product is not None
    assert product.last_price == 100000
    assert product.last_in_stock is False
    assert history == []
    bot.send_message.assert_not_awaited()

    await jobs._poll_wb_prices(bot)

    async with Session() as session:
        product = await session.get(Product, 321)
        history = (await session.execute(select(PriceHistory))).scalars().all()
        alerts = (await session.execute(select(AlertLog))).scalars().all()

    assert product is not None
    assert product.last_price == 100000
    assert product.last_in_stock is True
    assert len(history) == 1
    assert history[0].price == 100000
    assert history[0].in_stock is True
    assert len(alerts) == 1
    assert alerts[0].alert_type == "back_in_stock"
    bot.send_message.assert_awaited_once()
    assert "снова в наличии" in bot.send_message.await_args.args[1]

    await engine.dispose()
