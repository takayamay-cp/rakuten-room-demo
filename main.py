"""
楽天ROOM自動投稿アシスタント - メインスクリプト（デモ版）

使い方:
  python main.py draft     # 下書き生成 → Slack通知
  python main.py           # 現在時刻から自動判定
"""

import sys
import logging
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

from logger import get_logger

log = get_logger("main")


def run_draft_generation():
    """下書き生成パイプラインを実行する"""
    log.info("=== [下書き生成] 開始 ===")
    try:
        from pipeline import run_pipeline
        run_pipeline()
    except Exception as e:
        log.exception(f"下書き生成 失敗: {e}")
    log.info("=== [下書き生成] 完了 ===")


TASK_MAP = {
    "draft": run_draft_generation,
}


def detect_task_by_time() -> str:
    """現在時刻から実行タスクを判定する"""
    now  = datetime.now()
    hhmm = now.hour * 100 + now.minute

    # 10:25〜10:35 / 14:25〜14:35 / 20:25〜20:35 → 下書き生成
    if (1025 <= hhmm <= 1035) or (1425 <= hhmm <= 1435) or (2025 <= hhmm <= 2035):
        return "draft"

    return ""


def main():
    if len(sys.argv) > 1:
        task = sys.argv[1].lower()
    else:
        task = detect_task_by_time()

    if not task:
        log.info(f"実行対象タスクなし（現在時刻: {datetime.now().strftime('%H:%M')}）")
        print("使い方: python main.py draft")
        sys.exit(0)

    if task not in TASK_MAP:
        log.error(f"不明なタスク: {task}")
        print(f"不明なタスク: {task}  使用可能: {list(TASK_MAP.keys())}")
        sys.exit(1)

    log.info(f"タスク実行: {task}")
    TASK_MAP[task]()


if __name__ == "__main__":
    main()
