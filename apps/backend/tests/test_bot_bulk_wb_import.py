"""Bot bulk Wildberries import behavior."""

from marketmon.bot.handlers.add_product import (
    BulkWbImportSummary,
    _format_bulk_wb_import_reply,
)


def test_bulk_wb_import_reply_reports_partial_add() -> None:
    text = _format_bulk_wb_import_reply(
        BulkWbImportSummary(
            requested_count=8,
            considered_count=8,
            added_count=3,
            already_tracked_count=2,
            not_found_count=1,
            skipped_limit_count=2,
            skipped_cap_count=0,
            slot_limit=20,
        )
    )

    assert "Добавил товаров: <b>3</b>" in text
    assert "уже были в отслеживании: 2" in text
    assert "не нашёл на Wildberries: 1" in text
    assert "не поместилось из-за лимита (20 товаров): 2" in text
    assert "Открой «Мои товары»" in text
