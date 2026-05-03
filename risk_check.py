"""炎上リスクチェック"""

import json
import re
from pathlib import Path

from logger import get_logger

log = get_logger("risk_check")

_BLACKLIST_PATH = Path(__file__).parent / "blacklist.json"
_cache: dict | None = None


def _load_blacklist() -> dict:
    global _cache
    if _cache is None:
        try:
            _cache = json.loads(_BLACKLIST_PATH.read_text(encoding="utf-8"))
        except Exception as e:
            log.warning(f"blacklist.json 読み込み失敗: {e} → 空リストで継続")
            _cache = {}
    return _cache


def _item_text(item: dict) -> str:
    parts = [
        item.get("itemName", ""),
        item.get("catchcopy", ""),
        item.get("itemCaption", ""),
    ]
    return " ".join(p for p in parts if p)


def is_safe(item: dict) -> bool:
    """blacklist.json のワードが1つでも含まれていれば False を返す"""
    try:
        bl = _load_blacklist()
        text = _item_text(item)
        name = item.get("itemName", "")[:30]

        for word in bl.get("exact_words", []):
            if word in text:
                log.info(f"  NG商品（exact_words: '{word}'）: {name}")
                return False

        for pattern in bl.get("pattern_words", []):
            if pattern in text:
                log.info(f"  NG商品（pattern_words: '{pattern}'）: {name}")
                return False

        for ingredient in bl.get("sensitive_ingredients", []):
            if ingredient in text:
                log.info(f"  NG商品（sensitive_ingredients: '{ingredient}'）: {name}")
                return False

        return True
    except Exception as e:
        log.warning(f"リスクチェック中に例外発生（安全とみなして継続）: {e}")
        return True


def reload_blacklist() -> None:
    global _cache
    _cache = None
    _load_blacklist()
    log.info("blacklist.json を再ロードしました")


def filter_safe(items: list[dict]) -> list[dict]:
    """リストから安全な商品のみを返す"""
    safe = [it for it in items if is_safe(it)]
    removed = len(items) - len(safe)
    if removed:
        log.info(f"炎上リスクチェック: {removed}件除外 → {len(safe)}件通過")
    else:
        log.info(f"炎上リスクチェック: 全{len(safe)}件通過")
    return safe
