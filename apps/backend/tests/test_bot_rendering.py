"""Тесты на рендер сообщений бота — без TG, без БД."""

from marketmon.bot.rendering import (
    SubscriptionView,
    render_subscription_list,
    short_name_for_button,
)


def _view(article=1, name="Test", current=10000, added=10000, in_stock=True):
    return SubscriptionView(
        product_id=article,
        marketplace="wildberries",
        name=name,
        current_price=current,
        added_price=added,
        in_stock=in_stock,
    )


def test_empty_list_has_hint() -> None:
    text = render_subscription_list([])
    assert "нет подписок" in text
    assert "ссылку" in text


def test_list_shows_count_and_items() -> None:
    views = [
        _view(article=111, name="Айфон", current=100000, added=100000),
        _view(article=222, name="Чайник", current=500000, added=500000),
    ]
    text = render_subscription_list(views)
    assert "(2)" in text
    assert "Айфон" in text
    assert "Чайник" in text
    assert "1 000 ₽" in text
    assert "5 000 ₽" in text


def test_list_shows_delta_when_cheaper() -> None:
    view = _view(current=80000, added=100000)  # 800₽ vs 1000₽ → -20%
    text = render_subscription_list([view])
    assert "дешевле" in text
    assert "−20%" in text
    assert "200 ₽" in text


def test_list_shows_delta_when_more_expensive() -> None:
    view = _view(current=120000, added=100000)  # +20%
    text = render_subscription_list([view])
    assert "дороже" in text
    assert "+20%" in text


def test_list_shows_no_change() -> None:
    view = _view(current=100000, added=100000)
    text = render_subscription_list([view])
    assert "не менялась" in text


def test_list_handles_out_of_stock() -> None:
    view = _view(in_stock=False)
    text = render_subscription_list([view])
    assert "нет в наличии" in text


def test_list_handles_missing_current_price() -> None:
    """Если ещё не было ни одного poll'а — current_price=None, не падаем."""
    view = _view(current=None, added=10000)
    text = render_subscription_list([view])
    assert "—" in text  # placeholder для цены
    # Дельты не должно быть
    assert "дешевле" not in text
    assert "дороже" not in text


def test_long_name_gets_truncated() -> None:
    long_name = "Очень длинное название товара которое больше шестидесяти символов точно"
    view = _view(name=long_name)
    text = render_subscription_list([view])
    # Полное имя обрезано до 60 символов + …
    assert long_name not in text
    assert "…" in text


def test_short_name_for_button() -> None:
    assert short_name_for_button("Короткое") == "Короткое"
    assert short_name_for_button("a" * 30, max_len=24).endswith("…")
    assert len(short_name_for_button("a" * 30, max_len=24)) == 24


def test_subscription_name_is_html_escaped() -> None:
    text = render_subscription_list([_view(name="<b>Unsafe & title</b>")])

    assert "&lt;b&gt;Unsafe &amp; title&lt;/b&gt;" in text
