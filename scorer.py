"""楽天API商品取得・スコアリング（openapi.rakuten.co.jp 対応）"""

import os
import time
import requests
from datetime import datetime, timedelta

from logger import get_logger

log = get_logger("scorer")

# 楽天ウェブサービス新エンドポイント
RANKING_URL = "https://openapi.rakuten.co.jp/ichibaranking/api/IchibaItem/Ranking/20220601"
SEARCH_URL  = "https://openapi.rakuten.co.jp/ichibams/api/IchibaItem/Search/20260401"

API_HEADERS = {
    "Referer": "https://webservice.rakuten.co.jp/",
    "Origin":  "https://webservice.rakuten.co.jp/",
}

# 取得対象ジャンル（ジャンルIDは楽天市場ジャンル一覧で確認）
# 例: スキンケア・コスメ系カテゴリ
TARGET_GENRES: dict[int, str] = {
    100944: "スキンケア",
    204233: "ベースメイク・メイクアップ",
    100984: "ダイエット",
}

# キーワード検索で取得するカテゴリ（ジャンルIDが不明な場合に使用）
TARGET_KEYWORDS: dict[str, str] = {
    "シャンプー": "シャンプー",
    "石鹸":       "石鹸 ボディソープ",
}

# スコア重み（合計1.0）
W_POINT_RATE = 0.40
W_RANK       = 0.30
W_REVIEW     = 0.20
W_NEW        = 0.10

NEW_ITEM_DAYS = 30
API_SLEEP_SEC = 1.5


def _app_id() -> str:
    v = os.environ.get("RAKUTEN_APP_ID", "")
    if not v:
        raise ValueError("RAKUTEN_APP_ID が未設定です")
    return v


def _access_key() -> str:
    v = os.environ.get("RAKUTEN_ACCESS_KEY", "")
    if not v:
        raise ValueError("RAKUTEN_ACCESS_KEY が未設定です")
    return v


def _affiliate_id() -> str:
    return os.environ.get("RAKUTEN_AFFILIATE_ID", "")


def _base_params() -> dict:
    return {
        "applicationId": _app_id(),
        "accessKey":     _access_key(),
        "affiliateId":   _affiliate_id(),
        "formatVersion": 2,
    }


def _to_int(v) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def _to_float(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def fetch_ranking(genre_id: int, hits: int = 30) -> list[dict]:
    """ランキングAPIからhits件を取得して返す"""
    params = {**_base_params(), "genreId": genre_id, "hits": min(hits, 30)}
    try:
        resp = requests.get(RANKING_URL, params=params, headers=API_HEADERS, timeout=15)
        resp.raise_for_status()
        items = resp.json().get("Items", [])
        log.info(f"ランキング取得 genreId={genre_id} ({TARGET_GENRES.get(genre_id,'?')}): {len(items)}件")
        return items
    except Exception as e:
        log.warning(f"ランキング取得失敗 genreId={genre_id}: {e}")
        return []


def fetch_search(genre_id: int, hits: int = 30, sort: str = "-reviewCount") -> list[dict]:
    """商品検索APIで補完取得する（ランキングで取得不足の場合に使用）"""
    params = {**_base_params(), "genreId": genre_id, "hits": min(hits, 30), "sort": sort}
    try:
        resp = requests.get(SEARCH_URL, params=params, headers=API_HEADERS, timeout=15)
        resp.raise_for_status()
        items = resp.json().get("Items", [])
        log.info(f"検索取得 genreId={genre_id}: {len(items)}件")
        return items
    except Exception as e:
        log.warning(f"検索取得失敗 genreId={genre_id}: {e}")
        return []


def fetch_search_by_keyword(keyword: str, hits: int = 30, sort: str = "-reviewCount") -> list[dict]:
    """キーワード検索APIで商品取得する"""
    params = {**_base_params(), "keyword": keyword, "hits": min(hits, 30), "sort": sort}
    try:
        resp = requests.get(SEARCH_URL, params=params, headers=API_HEADERS, timeout=15)
        resp.raise_for_status()
        items = resp.json().get("Items", [])
        log.info(f"キーワード検索 keyword='{keyword}': {len(items)}件")
        return items
    except Exception as e:
        log.warning(f"キーワード検索失敗 keyword='{keyword}': {e}")
        return []


def _is_new_item(item: dict) -> bool:
    s = item.get("startTime", "")
    if not s:
        return False
    try:
        dt = datetime.strptime(s, "%Y-%m-%d %H:%M")
        return (datetime.now() - dt) <= timedelta(days=NEW_ITEM_DAYS)
    except ValueError:
        return False


def _calc_score(item: dict, rank: int, total: int) -> float:
    """
    スコア計算 (0.0〜1.0)
      ポイント還元率 40% + ランキング順位 30% + レビュー 20% + 新発売 10%
    """
    point_rate  = _to_float(item.get("pointRate", 1))
    point_score = min(point_rate / 10.0, 1.0)

    rank_score = 1.0 - (rank - 1) / max(total - 1, 1)

    avg = _to_float(item.get("reviewAverage", 0))
    cnt = _to_int(item.get("reviewCount", 0))
    if avg >= 4.0 and cnt >= 100:
        review_score = ((avg - 4.0) / 1.0) * min(cnt / 500.0, 1.0)
    else:
        review_score = 0.0

    new_score = 1.0 if _is_new_item(item) else 0.0

    return (
        W_POINT_RATE * point_score
        + W_RANK     * rank_score
        + W_REVIEW   * review_score
        + W_NEW      * new_score
    )


def fetch_and_score_all() -> list[dict]:
    """全対象カテゴリからランキング取得・スコア計算してスコア降順のリストを返す"""
    all_scored: list[dict] = []

    for genre_id, genre_name in TARGET_GENRES.items():
        log.info(f"カテゴリ取得中: {genre_name}")
        items = fetch_ranking(genre_id, hits=30)
        time.sleep(API_SLEEP_SEC)

        if len(items) < 10:
            log.info(f"  ランキング件数不足（{len(items)}件）→ 検索APIで補完")
            items = fetch_search(genre_id, hits=30)
            time.sleep(API_SLEEP_SEC)

        for rank_idx, item in enumerate(items, start=1):
            rank = _to_int(item.get("rank", rank_idx)) or rank_idx
            item["_genre_id"]   = genre_id
            item["_genre_name"] = genre_name
            item["_rank"]       = rank
            item["_score"]      = _calc_score(item, rank, max(len(items), 1))
            all_scored.append(item)

    for genre_name, keyword in TARGET_KEYWORDS.items():
        log.info(f"カテゴリ取得中: {genre_name}（キーワード検索）")
        items = fetch_search_by_keyword(keyword, hits=30)
        time.sleep(API_SLEEP_SEC)

        for rank_idx, item in enumerate(items, start=1):
            item["_genre_id"]   = 0
            item["_genre_name"] = genre_name
            item["_rank"]       = rank_idx
            item["_score"]      = _calc_score(item, rank_idx, max(len(items), 1))
            all_scored.append(item)

    all_scored.sort(key=lambda x: x["_score"], reverse=True)
    return all_scored


def get_top_items(
    top_n: int = 5,
    pre_filtered: list[dict] | None = None,
    max_per_genre: int = 1,
) -> list[dict]:
    """スコア上位 top_n 件をジャンル分散して返す"""
    items = pre_filtered if pre_filtered is not None else fetch_and_score_all()

    selected: list[dict] = []
    genre_count: dict[str, int] = {}
    for item in items:
        genre = item.get("_genre_name", "")
        if genre_count.get(genre, 0) < max_per_genre:
            selected.append(item)
            genre_count[genre] = genre_count.get(genre, 0) + 1
        if len(selected) >= top_n:
            break

    log.info(f"スコアリング結果: 上位{len(selected)}件（ジャンル上限{max_per_genre}件/ジャンル）")
    for i, it in enumerate(selected, 1):
        name  = it.get("itemName", "")[:40]
        score = it["_score"]
        genre = it.get("_genre_name", "")
        pr    = _to_float(it.get("pointRate", 0))
        rev   = f"{_to_float(it.get('reviewAverage',0)):.1f}★/{_to_int(it.get('reviewCount',0))}件"
        log.info(f"  {i}. [{genre}] {name} … score={score:.3f} point={pr}% review={rev}")

    return selected
