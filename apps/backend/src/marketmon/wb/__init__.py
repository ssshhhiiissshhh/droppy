"""Клиент к публичным endpoints Wildberries."""

from marketmon.wb.client import WBClient, WBUnavailableError
from marketmon.wb.parser import extract_article_from_input

__all__ = ["WBClient", "WBUnavailableError", "extract_article_from_input"]
