"""Реферальная механика."""

import re

# Формат deep link стартового параметра: ref_<userid>
_REF_RE = re.compile(r"^ref_(\d+)$")
# Формат шеринга товара: p_<article>_ref_<userid>
_SHARE_PRODUCT_RE = re.compile(r"^p_(\d+)(?:_ref_(\d+))?$")

# Бонус за каждого реферала (количество слотов)
SLOT_BONUS_PER_REFERRAL = 5


def parse_start_param(start_param: str | None) -> dict[str, int | None]:
    """Разобрать start_param из /start или startapp.

    Возвращает dict с ключами:
        article — артикул, если был передан (через шеринг товара)
        referrer_id — id инвайтера, если был передан
    """
    if not start_param:
        return {"article": None, "referrer_id": None}

    ref_match = _REF_RE.match(start_param)
    if ref_match:
        return {"article": None, "referrer_id": int(ref_match.group(1))}

    share_match = _SHARE_PRODUCT_RE.match(start_param)
    if share_match:
        return {
            "article": int(share_match.group(1)),
            "referrer_id": int(share_match.group(2)) if share_match.group(2) else None,
        }

    return {"article": None, "referrer_id": None}
