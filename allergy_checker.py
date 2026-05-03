"""
アレルゲン検出・注意喚起生成

成分テキストから食物アレルゲン・化粧品旧指定成分を検出し、
投稿に含める注意喚起テキストを生成する。
成分情報がない場合は汎用免責文を返す。
"""

import re
from logger import get_logger

log = get_logger("allergy_checker")

# 食物アレルゲン（消費者庁28品目＋コラーゲン由来）
_FOOD_ALLERGENS: list[tuple[str, str]] = [
    (r'卵|卵黄|卵白|エッグ|egg', "卵"),
    (r'乳|ミルク|カゼイン|ホエイ|ラクトース|milk|dairy', "乳"),
    (r'小麦|グルテン|wheat', "小麦"),
    (r'そば|蕎麦|buckwheat', "そば"),
    (r'落花生|ピーナッツ|peanut', "落花生"),
    (r'えび|エビ|海老|shrimp|prawn', "えび"),
    (r'かに|カニ|蟹|crab', "かに"),
    (r'くるみ|ウォールナッツ|walnut', "くるみ"),
    (r'アーモンド|almond', "アーモンド"),
    (r'カシューナッツ|cashew', "カシューナッツ"),
    (r'大豆|ソイ|soy(?:bean)?', "大豆"),
    (r'ごま|胡麻|sesame', "ごま"),
    (r'豚肉|ポーク|pork', "豚肉"),
    (r'牛肉|ビーフ|beef', "牛肉"),
    (r'鶏肉|チキン|chicken', "鶏肉"),
    (r'さば|鯖|mackerel', "さば"),
    (r'さけ|鮭|salmon', "さけ"),
    (r'いくら|ikura', "いくら"),
    (r'やまいも|山芋|山いも|yam', "やまいも"),
    (r'バナナ|banana', "バナナ"),
    (r'もも|桃|peach', "もも"),
    (r'りんご|リンゴ|apple', "りんご"),
    (r'オレンジ|orange', "オレンジ"),
    (r'キウイ|kiwi', "キウイ"),
    (r'ゼラチン|gelatin', "ゼラチン"),
    (r'コラーゲン|collagen', "コラーゲン（動物由来）"),
    (r'ラクトフェリン|lactoferrin', "乳由来成分"),
]

# 化粧品の主な旧指定成分・刺激成分
_COSMETIC_SENSITIZERS: list[tuple[str, str]] = [
    (r'パラベン|メチルパラベン|プロピルパラベン|エチルパラベン|paraben', "パラベン（防腐剤）"),
    (r'フェノキシエタノール|phenoxyethanol', "フェノキシエタノール"),
    (r'ラノリン|lanolin', "ラノリン（羊毛脂）"),
    (r'プロピレングリコール|propylene glycol|PG', "プロピレングリコール"),
    (r'イソプロパノール|エタノール(?!アミン)|アルコール(?!エキス|抽出)', "アルコール"),
    (r'合成香料|フレグランス(?!フリー)|fragrance', "合成香料"),
    (r'石油由来|鉱物油|ミネラルオイル|mineral oil|パラフィン', "鉱物油"),
    (r'トリクロサン|triclosan', "トリクロサン"),
    (r'BHT|ジブチルヒドロキシトルエン', "BHT"),
    (r'タール色素|赤\d+号|青\d+号|黄\d+号|緑\d+号', "タール色素"),
]

_FALLBACK = "※アレルギーをお持ちの方は成分表示をご確認ください。"


def _search_allergens(text: str, patterns: list[tuple[str, str]]) -> list[str]:
    found = []
    text_lower = text.lower()
    for pattern, label in patterns:
        if re.search(pattern, text_lower, re.IGNORECASE):
            if label not in found:
                found.append(label)
    return found


def _is_supplement_or_food(ingredients: str, description: str) -> bool:
    food_hints = re.compile(
        r'原材料|栄養成分|食品添加物|サプリ|カプセル|粒|タブレット'
        r'|カロリー|脂質|たんぱく質|炭水化物|食物繊維'
    )
    return bool(food_hints.search(ingredients) or food_hints.search(description[:200]))


def check_allergy(collected: dict) -> str:
    """収集情報からアレルゲンを検出して注意喚起テキストを生成する"""
    ingredients  = collected.get("ingredients", "")
    description  = collected.get("rakuten_description", "")

    if not ingredients and not description:
        return _FALLBACK

    search_text = ingredients or description[:500]
    is_food = _is_supplement_or_food(ingredients, description)

    if is_food:
        found = _search_allergens(search_text, _FOOD_ALLERGENS)
        category = "食物アレルギー"
    else:
        found = _search_allergens(search_text, _COSMETIC_SENSITIZERS)
        category = "成分"

    if not found:
        log.info(f"アレルゲン: 特定成分なし（{'食品' if is_food else '化粧品'}）")
        return _FALLBACK

    if len(found) <= 3:
        items_str = "、".join(found)
    else:
        items_str = "、".join(found[:3]) + " など"

    if is_food:
        text = f"※{items_str}を含みます。アレルギーをお持ちの方はご注意ください。"
    else:
        text = f"※{items_str}が含まれています。敏感肌の方はパッチテストをおすすめします。"

    log.info(f"アレルゲン検出: {found} → {'食品' if is_food else '化粧品'}系")
    return text
