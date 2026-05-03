"""
紹介文生成モジュール（デモ版）

実運用版では Claude API を使用して薬機法準拠の紹介文（180〜220字）を生成しますが、
デモ版では「[商品略称]、これはオススメ！」のみを返します。
"""

from logger import get_logger

log = get_logger("generator")


def generate_draft(
    item: dict,
    collected: dict,
    price_info: dict,
    reviews: list,
    allergy_text: str,
    set_deal: dict | None = None,
) -> str:
    """
    デモ版: 「[商品略称]、これはオススメ！」を返す。
    本番版では Claude API で 180〜220字の紹介文を生成する。
    """
    item_name  = item.get("itemName", "商品")
    short_name = item_name[:15].rstrip()

    draft = f"{short_name}、これはオススメ！"
    log.info(f"下書き生成完了（デモ版）: {draft}")
    return draft
