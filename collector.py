"""
Web情報収集モジュール

設計方針:
  - 楽天API の itemCaption をメインソースとして使用（既取得済みのため追加リクエスト不要）
  - メーカーHP・PRTIMES・@cosme は DuckDuckGo HTML検索 + requests で補完
  - 各ソースの取得失敗は全てスキップして処理継続
  - リクエスト間隔は最低 SLEEP_SEC 秒
"""

import re
import time
import requests
from bs4 import BeautifulSoup

from logger import get_logger

log = get_logger("collector")

SLEEP_SEC = 3.0
DDG_URL   = "https://html.duckduckgo.com/html/"

SKIP_DOMAINS = [
    "rakuten.co.jp", "rakuten.ne.jp", "amazon.co.jp", "yahoo.co.jp",
    "qoo10.jp", "au.com", "mercari.com", "zozotown.com",
    "cosme.net", "lips.com", "lipscosme.com",
    "prtimes.jp", "wikipedia.org", "twitter.com", "instagram.com",
    "tiktok.com", "youtube.com",
]

_SESSION = requests.Session()
_SESSION.headers.update({
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "ja-JP,ja;q=0.9",
})


def _ddg_search(query: str, max_results: int = 5) -> list[dict]:
    """DuckDuckGo HTML検索。{'title':..., 'url':...} のリストを返す"""
    try:
        r = _SESSION.post(
            DDG_URL,
            data={"q": query, "kl": "jp-jp"},
            timeout=15,
        )
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")
        results = []
        for a in soup.select(".result__a")[:max_results]:
            href = a.get("href", "")
            title = a.get_text(strip=True)
            if href:
                results.append({"title": title, "url": href})
        return results
    except Exception as e:
        log.debug(f"DDG検索失敗 q='{query[:40]}': {e}")
        return []


def _fetch_page(url: str, timeout: int = 12) -> str:
    try:
        r = _SESSION.get(url, timeout=timeout, allow_redirects=True)
        r.raise_for_status()
        encoding = r.apparent_encoding or "utf-8"
        return r.content.decode(encoding, errors="replace")
    except Exception as e:
        log.debug(f"ページ取得失敗 {url[:60]}: {e}")
        return ""


def _meta_description(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    m = soup.find("meta", attrs={"name": "description"})
    return m.get("content", "").strip()[:400] if m else ""


def _is_skip_domain(url: str) -> bool:
    return any(d in url for d in SKIP_DOMAINS)


def _extract_ingredients(text: str) -> str:
    for marker in ["全成分", "成分:", "成分：", "原材料名", "原材料:", "原材料：", "原材料 ", "成分表"]:
        idx = text.find(marker)
        if idx >= 0:
            return text[idx : idx + 600].strip()
    return ""


def _extract_manufacturer_name(text: str) -> str:
    patterns = [
        r"メーカー名[：:\s]+(.+?)(?:\n|　|  |原産国|区分|全成分)",
        r"ブランド[：:\s]+(.+?)(?:\n|　|  |原産国|区分|全成分)",
        r"製造(?:元|販売元)[：:\s]+(.+?)(?:\n|　|  )",
        r"販売者[：:\s]+(.+?)(?:\n|　|  )",
    ]
    for p in patterns:
        m = re.search(p, text)
        if m:
            v = m.group(1).strip()
            if len(v) >= 2 and not v.startswith(("/", "+", "(")):
                return v[:50]
    return ""


def _extract_jan(text: str) -> str:
    patterns = [
        r"JAN(?:コード)?[：:\s]+(\d{8,13})",
        r"EAN(?:コード)?[：:\s]+(\d{8,13})",
        r'"jan[Cc]ode"\s*:\s*"(\d{8,13})"',
    ]
    for p in patterns:
        m = re.search(p, text, re.IGNORECASE)
        if m:
            return m.group(1)
    return ""


_GENERIC_BRAND_WORDS = {
    "公式", "楽天", "最安値", "送料無料", "ランキング1位", "お得",
    "セール", "限定", "まとめ買い", "ポイント",
}

def _extract_brand_from_name(item_name: str) -> str:
    for m in re.finditer(r"【([^】]{2,20})】", item_name):
        candidate = m.group(1).strip().split()[0]
        if (candidate not in _GENERIC_BRAND_WORDS
                and not re.search(r"\d", candidate)
                and len(candidate) >= 2):
            return candidate

    m2 = re.search(r"(?:【公式】|公式｜)\s*([A-Za-zぁ-ん゠-ヿА-Яa-zA-Z0-9\-:\.]{3,20})", item_name)
    if m2:
        return m2.group(1).strip()

    tokens = [t for t in re.split(r'[【】「」『』\[\]\s]+', item_name) if t]
    generic_starts = ("楽天", "P倍", "セール", "送料", "ポイント", "期間限定", "まとめ",
                      "ランキング", "数量限定", "最大")
    for tok in tokens:
        if (tok
                and not re.match(r'^[\d（P＼／\\!！]', tok)
                and not any(tok.startswith(g) for g in generic_starts)
                and len(tok) >= 2):
            return tok[:20]

    return ""


def _collect_manufacturer_hp(item_name: str, manufacturer_name: str) -> dict:
    result = {"url": "", "description": ""}
    brand = manufacturer_name or _extract_brand_from_name(item_name)
    if not brand:
        return result

    query = f"{brand} 公式サイト"
    results = _ddg_search(query, max_results=8)
    time.sleep(SLEEP_SEC)

    for r in results:
        url = r["url"]
        if _is_skip_domain(url):
            continue
        result["url"] = url
        html = _fetch_page(url)
        if html:
            desc = _meta_description(html)
            result["description"] = desc[:200]
            log.info(f"  メーカーHP取得: {url[:60]}")
        break

    return result


def _collect_prtimes(item_name: str, manufacturer_name: str) -> str:
    brand = manufacturer_name or _extract_brand_from_name(item_name)
    query = f"{brand} {item_name[:20]} site:prtimes.jp"
    results = _ddg_search(query, max_results=3)
    time.sleep(SLEEP_SEC)

    for r in results:
        url = r["url"]
        if "prtimes.jp" not in url:
            continue
        html = _fetch_page(url)
        if html:
            soup = BeautifulSoup(html, "html.parser")
            for sel in [".entry-content", ".common-content p", ".articleContainer"]:
                el = soup.select_one(sel)
                if el:
                    text = el.get_text(separator=" ", strip=True)
                    log.info(f"  PRTIMES取得: {url[:60]}")
                    return text[:300]
        break

    return ""


def _collect_cosme(item_name: str) -> dict:
    result = {"url": "", "summary": ""}
    query = f"{item_name[:30]} site:cosme.net"
    results = _ddg_search(query, max_results=3)
    time.sleep(SLEEP_SEC)

    for r in results:
        url = r["url"]
        if "cosme.net/products/" not in url:
            continue
        html = _fetch_page(url)
        if html:
            soup = BeautifulSoup(html, "html.parser")
            h1 = soup.select_one("h1")
            summary = h1.get_text(strip=True) if h1 else ""
            if not summary:
                summary = _meta_description(html)
            result["url"] = url
            result["summary"] = summary[:200]
            log.info(f"  @cosme取得: {url[:60]}")
        break

    return result


def collect_product_info(item: dict) -> dict:
    """
    商品1件の情報を複数ソースから収集して辞書で返す。

    Returns:
        {
            'rakuten_description': str,
            'ingredients': str,
            'manufacturer_name': str,
            'jan_code': str,
            'manufacturer_url': str,
            'manufacturer_description': str,
            'prtimes_text': str,
            'cosme_url': str,
            'cosme_summary': str,
        }
    """
    item_name = item.get("itemName", "")
    caption   = item.get("itemCaption", "")

    result: dict = {
        "rakuten_description":      caption,
        "ingredients":              _extract_ingredients(caption),
        "manufacturer_name":        _extract_manufacturer_name(caption),
        "jan_code":                 _extract_jan(caption),
        "manufacturer_url":         "",
        "manufacturer_description": "",
        "prtimes_text":             "",
        "cosme_url":                "",
        "cosme_summary":            "",
    }

    log.info(f"情報収集開始: {item_name[:40]}")

    try:
        hp = _collect_manufacturer_hp(item_name, result["manufacturer_name"])
        result["manufacturer_url"]         = hp["url"]
        result["manufacturer_description"] = hp["description"]
    except Exception as e:
        log.warning(f"  メーカーHP取得失敗（スキップ）: {e}")

    try:
        result["prtimes_text"] = _collect_prtimes(item_name, result["manufacturer_name"])
    except Exception as e:
        log.warning(f"  PRTIMES取得失敗（スキップ）: {e}")

    try:
        cosme = _collect_cosme(item_name)
        result["cosme_url"]     = cosme["url"]
        result["cosme_summary"] = cosme["summary"]
    except Exception as e:
        log.warning(f"  @cosme取得失敗（スキップ）: {e}")

    log.info(
        f"情報収集完了: メーカーHP={'あり' if result['manufacturer_url'] else 'なし'} "
        f"PRTIMES={'あり' if result['prtimes_text'] else 'なし'} "
        f"cosme={'あり' if result['cosme_url'] else 'なし'}"
    )
    return result
