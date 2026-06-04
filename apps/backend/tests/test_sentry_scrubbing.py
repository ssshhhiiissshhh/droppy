from marketmon.app import scrub_sentry_event


def test_scrub_sentry_event_filters_sensitive_request_headers() -> None:
    event = {
        "request": {
            "headers": {
                "Authorization": "tma secret",
                "Cookie": "session=secret",
                "User-Agent": "pytest",
            }
        },
        "extra": {
            "bot_token": "123:secret",
            "safe": "value",
        },
    }

    scrubbed = scrub_sentry_event(event, {})

    assert scrubbed["request"]["headers"]["Authorization"] == "[Filtered]"
    assert scrubbed["request"]["headers"]["Cookie"] == "[Filtered]"
    assert scrubbed["request"]["headers"]["User-Agent"] == "pytest"
    assert scrubbed["extra"]["bot_token"] == "[Filtered]"
    assert scrubbed["extra"]["safe"] == "value"
