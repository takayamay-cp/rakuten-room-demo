"""
Slack通知モジュール

楽天ROOM投稿用の下書きを Slack Incoming Webhook で送信する。
Block Kit を使い「手動投稿しやすいレイアウト」に整形する。
"""

import os
import json
import requests
from datetime import datetime

from logger import get_logger

log = get_logger("notifier")

TIMEOUT_SEC  = 10
MAX_TEXT_LEN = 2800


def _webhook_url() -> str:
    url = os.environ.get("SLACK_WEBHOOK_URL", "")
    if not url:
        raise ValueError("SLACK_WEBHOOK_URL が未設定です")
    return url


def _item_url(item: dict) -> str:
    direct = item.get("itemUrl", "")
    if direct and "item.rakuten.co.jp" in direct:
        return direct

    shop      = item.get("shopCode", "")
    item_code = item.get("itemCode", "")
    if ":" in item_code:
        item_code = item_code.split(":", 1)[1]
    if shop and item_code:
        return f"https://item.rakuten.co.jp/{shop}/{item_code}/"

    return item.get("affiliateUrl", "")


def _build_blocks(draft_text: str, item: dict) -> list:
    """
    Slack Block Kit のブロックリストを生成する。

    レイアウト:
    ─────────────────────────────
    🛍 [商品名]
    カテゴリ: XX | 価格: ¥XX | ★X.X（XX件）
    ─────────────────────────────
    [下書きテキスト]
    ─────────────────────────────
    [商品URLリンク] | 生成時刻
    """
    item_name  = item.get("itemName", "（商品名なし）")[:60]
    genre_name = item.get("_genre_name", "")
    price      = float(item.get("itemPrice", 0) or 0)
    point_rate = float(item.get("pointRate", 0) or 0)
    rev_avg    = float(item.get("reviewAverage", 0) or 0)
    rev_cnt    = int(item.get("reviewCount", 0) or 0)
    score      = float(item.get("_score", 0) or 0)
    url        = _item_url(item)

    now = datetime.now()
    timestamp = f"{now.year}/{now.month}/{now.day} {now.hour:02d}:{now.minute:02d}"

    meta_parts = []
    if genre_name:
        meta_parts.append(f"カテゴリ: {genre_name}")
    if price:
        meta_parts.append(f"価格: ¥{price:,.0f}（ポイント{point_rate:.0f}%）")
    if rev_avg and rev_cnt:
        meta_parts.append(f"★{rev_avg:.1f}（{rev_cnt}件）")
    if score:
        meta_parts.append(f"スコア: {score:.3f}")
    meta_str = "  |  ".join(meta_parts)

    body = draft_text[:MAX_TEXT_LEN]

    blocks = [
        {"type": "header", "text": {"type": "plain_text", "text": f"\U0001f6cd {item_name}"}},
    ]

    if meta_str:
        blocks.append({
            "type": "section",
            "text": {"type": "mrkdwn", "text": f"_{meta_str}_"},
        })

    blocks.append({"type": "divider"})

    blocks.append({
        "type": "section",
        "text": {"type": "mrkdwn", "text": f"```\n{body}\n```"},
    })

    blocks.append({"type": "divider"})

    footer_parts = [f"_{timestamp} 生成_"]
    if url:
        footer_parts.append(f"<{url}|\U0001f517 楽天商品ページ>")

    blocks.append({
        "type": "context",
        "elements": [{"type": "mrkdwn", "text": "  |  ".join(footer_parts)}],
    })

    return blocks


def notify_draft(
    draft_text: str,
    item_name: str = "",
    item: dict | None = None,
    price_info: dict | None = None,
) -> bool:
    """
    下書きテキストを Slack に送信する。

    Returns:
        True = 送信成功、False = 失敗
    """
    try:
        url = _webhook_url()
    except ValueError as e:
        log.error(str(e))
        return False

    item = item or {}
    if item_name and not item.get("itemName"):
        item = {**item, "itemName": item_name}

    try:
        blocks = _build_blocks(draft_text, item)
        payload = {
            "text": f":shopping_bags: {item.get('itemName', item_name)[:60]} の下書き",
            "blocks": blocks,
        }

        resp = requests.post(
            url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json; charset=utf-8"},
            timeout=TIMEOUT_SEC,
        )
        resp.raise_for_status()

        label = item.get("itemName", item_name)[:40]
        log.info(f"Slack送信成功: {label}")
        return True

    except requests.HTTPError as e:
        log.warning(f"Slack送信失敗 (HTTP {e.response.status_code}): {e}")
    except Exception as e:
        log.warning(f"Slack送信失敗: {e}")

    return False
