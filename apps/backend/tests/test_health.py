from marketmon.api.routes.health import live


async def test_live_returns_ok() -> None:
    assert await live() == {"status": "ok"}
