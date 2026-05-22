"""Клиент к публичным endpoints Wildberries."""

from marketmon.wb.client import WBClient
from marketmon.wb.parser import extract_article_from_input

__all__ = ["WBClient", "extract_article_from_input"]
