"""Проверка, что create_bot подцепляет прокси из настроек."""

from unittest.mock import patch

from marketmon.bot.main import create_bot


def test_no_proxy_creates_bot_without_session() -> None:
    """Без BOT_PROXY бот стартует со стандартной сессией aiogram."""
    with patch("marketmon.bot.main.settings") as mock_settings:
        mock_settings.bot_token = "1:dummy"
        mock_settings.bot_proxy = None
        bot = create_bot()
        # У aiogram при session=None подставляется дефолтная AiohttpSession.
        # Главное — что не упало и токен прокинулся.
        assert bot.token == "1:dummy"


def test_proxy_url_is_wired_into_session() -> None:
    """С BOT_PROXY бот должен получить AiohttpSession с этим прокси."""
    with patch("marketmon.bot.main.settings") as mock_settings:
        mock_settings.bot_token = "1:dummy"
        mock_settings.bot_proxy = "http://localhost:8888"
        bot = create_bot()
        # AiohttpSession хранит прокси в _proxy
        assert getattr(bot.session, "_proxy", None) == "http://localhost:8888"
