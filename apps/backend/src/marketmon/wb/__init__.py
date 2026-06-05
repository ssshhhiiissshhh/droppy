"""Клиент к публичным endpoints Wildberries."""

from marketmon.wb.client import WBClient, WBUnavailableError, image_url_for_article
from marketmon.wb.parser import extract_article_from_input

__all__ = ["WBClient", "WBUnavailableError", "extract_article_from_input", "image_url_for_article"]
