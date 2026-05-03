"""下書き生成パイプライン（デモ版）"""

import json
from datetime import datetime
from pathlib import Path

from logger import get_logger

log = get_logger("pipeline")

DATA_DIR     = Path(__file__).parent / "data"
HISTORY_FILE = DATA_DIR / "posted_history.json"


def _load_posted_codes() -> set[str]:
    """投稿済み itemCode をセットで返す"""
    try:
        records = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        return {r["item_code"] for r in records if r.get("item_code")}
    except (FileNotFoundError, json.JSONDecodeError):
        return set()


def _save_posted(item: dict) -> None:
    """Slack送信成功した商品を履歴ファイルへ追記する"""
    DATA_DIR.mkdir(exist_ok=True)
    try:
        records = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        records = []
    records.append({
        "item_code": item.get("itemCode", ""),
        "item_name": item.get("itemName", "")[:60],
        "posted_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    })
    HISTORY_FILE.write_text(
        json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def run_pipeline() -> None:
    """
    下書き生成パイプラインを実行する。

    STEP 1: 楽天API取得・スコアリング
    STEP 2: 炎上リスクチェック（blacklist.json）
    STEP 3: Web情報収集（メーカーHP, PRTIMES, @cosme）
    STEP 4: アレルゲン検出
    STEP 5: 紹介文生成（デモ版: 「[商品略称]、これはオススメ！」）
    STEP 6: Slack通知
    """

    # STEP 1/2: 楽天API取得 + 炎上リスクチェック
    log.info("STEP 1/2: 楽天API取得 + 炎上リスクチェック")
    from scorer import fetch_and_score_all, get_top_items
    from risk_check import filter_safe

    all_items  = fetch_and_score_all()
    safe_items = filter_safe(all_items)

    posted_codes = _load_posted_codes()
    fresh_items  = [it for it in safe_items if it.get("itemCode", "") not in posted_codes]
    skipped      = len(safe_items) - len(fresh_items)
    if skipped:
        log.info(f"投稿済み除外: {skipped}件スキップ → 残{len(fresh_items)}件から選出")

    top_items = get_top_items(top_n=5, pre_filtered=fresh_items, max_per_genre=1)

    if not top_items:
        log.warning("選出商品が0件のため処理を中断します")
        return

    results: list[dict] = []

    for item in top_items:
        item_name = item.get("itemName", "")[:40]
        log.info(f"--- 商品処理開始: {item_name} ---")

        collected: dict = {}
        allergy_text: str = "※アレルギーをお持ちの方は成分表示をご確認ください"

        # STEP 3: Web情報収集
        try:
            from collector import collect_product_info
            collected = collect_product_info(item)
        except Exception as e:
            log.warning(f"Web情報収集 失敗（スキップ）: {e}")

        # STEP 4: アレルゲン検出
        try:
            from allergy_checker import check_allergy
            allergy_text = check_allergy(collected)
        except Exception as e:
            log.warning(f"アレルギーチェック 失敗（デフォルトで継続）: {e}")

        # STEP 5: 紹介文生成
        draft_text: str = ""
        try:
            from generator import generate_draft
            draft_text = generate_draft(item, collected, {}, [], allergy_text)
        except Exception as e:
            log.warning(f"紹介文生成 失敗（スキップ）: {e}")
            draft_text = f"【生成失敗】{item_name}"

        # STEP 6: Slack通知
        success = False
        try:
            from notifier import notify_draft
            success = notify_draft(draft_text, item_name=item_name, item=item)
        except Exception as e:
            log.warning(f"Slack通知 失敗（スキップ）: {e}")

        if success:
            _save_posted(item)

        results.append({"item": item, "draft": draft_text})

    log.info(f"パイプライン完了: {len(results)}件処理")
