#!/usr/bin/env python3
"""單篇衛教文章檢查（lihsin-health-article-check Skill 的機器檢查部分）。

補 validate_site.py 沒有逐篇檢查的項目：FAQ 題目是否上可見層、speakable 是否命中 DOM、
日期三件組、危險徵象紅框與非急診段、權威外連、價格數字、疫苗四但書、過敏檢測但書、
GLP-1 品牌、絕對宣稱。禁語表直接沿用 validate_site.py，不另存一份。

用法：
  python3 internal/tools/check_article.py health/xxx.html [更多檔案...]
  python3 internal/tools/check_article.py 草稿.md        # 純文字草稿只跑文字類檢查

輸出 ERROR／WARN／OK；有 ERROR 時 exit 1。WARN 是「要人看」，不是「一定錯」。
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import validate_site as vs  # noqa: E402

ISO_TZ = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?\+08:00$")
AUTHORITY_HOSTS = (
    "cdc.gov.tw", "hpa.gov.tw", "nhi.gov.tw", "mohw.gov.tw", "fda.gov.tw",
    ".org.tw", "who.int", "cdc.gov", "nih.gov", "nhs.uk", "aap.org",
    "healthychildren.org", "pubmed", "ncbi.nlm.nih.gov",
)
PRICE = re.compile(r"(NT\$|新台幣|\d[\d,]*\s*元)")
NON_ARTICLE = ("health/index.html", "health/myths.html")  # 總覽頁，不套單篇模板
PRICE_OK_PAGES = ("nhi-copayment.html",)  # §4-12 健保署法定金額例外
ABSOLUTE = ["100%", "百分之百", "完全不會", "完全不感染", "保證", "根治", "永不復發", "零副作用", "無副作用"]
GLP1 = ["猛健樂", "週纖達", "瘦瘦筆", "Mounjaro", "Wegovy", "Ozempic", "胰妥讚", "善纖達", "Saxenda"]
VACCINE_CAVEATS = {
    "仿單": ["仿單"],
    "醫師評估": ["醫師評估"],
    "來電確認現貨": ["來電", "LINE"],
    "禁忌／停打": ["禁忌", "停打", "暫緩"],
}


class Out:
    def __init__(self, name: str):
        self.name, self.err, self.warn, self.ok = name, [], [], []

    def e(self, m): self.err.append(m)
    def w(self, m): self.warn.append(m)
    def o(self, m): self.ok.append(m)

    def show(self):
        print(f"\n=== {self.name}")
        for m in self.err:
            print(f"  ERROR {m}")
        for m in self.warn:
            print(f"  WARN  {m}")
        for m in self.ok:
            print(f"  OK    {m}")


def forbidden_hits(text: str) -> list[str]:
    """與 validate_site 同一份禁語表與白名單；白名單以禁語 ±40 字脈絡判定。"""
    hits = []
    for term in vs.FORBIDDEN_TERMS:
        for m in re.finditer(re.escape(term), text):
            ctx = text[max(0, m.start() - 40): m.end() + 40]
            if any(a.replace(" ", "") in ctx for a in vs.VISIBLE_ALLOWLIST):
                continue
            hits.append(f"「{term}」…{text[max(0, m.start() - 12): m.end() + 12]}…")
    return hits


def text_checks(text: str, name: str, out: Out, vaccine_page: bool = False):
    for h in forbidden_hits(text):
        out.e(f"可見禁語（§4-1）：{h}")
    if not name.endswith(PRICE_OK_PAGES):
        for m in PRICE.finditer(text):
            out.w(f"疑似價格數字（§4-12）：…{text[max(0, m.start() - 12): m.end() + 8]}…")
    for t in ABSOLUTE:
        if t in text:
            out.w(f"疑似絕對宣稱：「{t}」——確認是否為否定句或醫學事實")
    brands = [b for b in GLP1 if b in text]
    if brands:
        out.w(f"出現 GLP-1 品牌 {brands}：依 §4-2 只能據仿單陳述、不得招攬或新增品牌標題")
    if vaccine_page or text.count("疫苗") >= 3:
        miss = [k for k, kws in VACCINE_CAVEATS.items() if not any(x in text for x in kws)]
        if not miss:
            out.o("疫苗四但書（§4-2）齊備")
        elif vaccine_page:
            out.e(f"疫苗主題頁四但書（§4-2）缺：{'、'.join(miss)}")
        else:
            out.w(f"內文提到疫苗但四但書缺：{'、'.join(miss)}——只是順帶提及可不加，有勸打或講接種細節就要齊")
    if re.search(r"過敏原|IgE|過敏檢測", text) and "數值" in text and not re.search(r"不(能|可|應)?單(以|看)數值", text):
        out.w("提到過敏檢測但找不到「不單以數值忌口」但書（§4-6）")
    elif re.search(r"過敏原檢測|過敏檢測|IgE", text) and "數值" not in text:
        out.w("提到過敏檢測，確認有「不單以數值忌口」但書（§4-6）")


def jsonld_blocks(html: str):
    for raw in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', html, re.S):
        try:
            data = json.loads(raw)
        except Exception as ex:  # validate_site 會報 E-JSONLD，這裡只提示
            yield {"__error__": str(ex)}
            continue
        stack = [data]
        while stack:
            x = stack.pop()
            if isinstance(x, dict):
                yield x
                stack.extend(x.values())
            elif isinstance(x, list):
                stack.extend(x)


def norm(s: str) -> str:
    return re.sub(r"[\s？?！!，,。．.、：:「」『』（）()]", "", s)


def html_checks(html: str, out: Out):
    vis = vs.visible_text(html)
    nodes = list(jsonld_blocks(html))
    if any("__error__" in n for n in nodes):
        out.e("JSON-LD 無法解析（再跑 validate_site 看 E-JSONLD）")
    types = {n.get("@type") for n in nodes if isinstance(n.get("@type"), str)}
    for t in ("BreadcrumbList", "MedicalWebPage", "FAQPage"):
        (out.o if t in types else out.e)(f"Schema {t}{'' if t in types else ' 缺'}")

    # FAQ：≥6 題，且題目要上可見層（2026-09-25l 裁示）
    qs = [n.get("name", "") for n in nodes if n.get("@type") == "Question"]
    if qs:
        (out.o if len(qs) >= 6 else out.e)(f"FAQ {len(qs)} 題（需 ≥6）")
        nv = norm(vis)
        missing = [q for q in qs if norm(q) not in nv]
        if missing:
            more = f"…等 {len(missing)} 題" if len(missing) > 3 else ""
            out.w(f"FAQ 有 {len(missing)}/{len(qs)} 題題目不在可見層（09-25l 起新題要答得出來；舊頁不回溯）："
                  + "／".join(missing[:3]) + more)

    # speakable selector 必須命中 DOM
    classes = vs.html_classes(html)
    for n in nodes:
        if n.get("@type") == "SpeakableSpecification":
            sels = n.get("cssSelector") or []
            for s in ([sels] if isinstance(sels, str) else sels):
                if s.startswith("."):
                    hit = s[1:] in classes
                elif s.startswith("#"):
                    hit = f'id="{s[1:]}"' in html
                else:  # 標籤選擇器，如 h1
                    hit = re.search(rf"<{re.escape(s)}[\s>]", html) is not None
                (out.o if hit else out.e)(f"speakable {s} {'命中 DOM' if hit else '沒有掛在任何元素上'}")

    # 日期三件組＋作者審閱者
    mwp = next((n for n in nodes if n.get("@type") == "MedicalWebPage"), None)
    if mwp:
        for k in ("datePublished", "dateModified", "lastReviewed"):
            v = mwp.get(k)
            if not v:
                out.e(f"MedicalWebPage 缺 {k}")
            elif not ISO_TZ.match(v):
                # datePublished 純日期是既有寫法、待院長決定（§4-9 末段），只提示
                (out.w if k == "datePublished" else out.e)(f"{k}={v} 不是完整 ISO 8601＋08:00")
        for k in ("author", "reviewedBy"):
            if not mwp.get(k):
                out.e(f"MedicalWebPage 缺 {k}")
        if mwp.get("lastReviewed") and mwp.get("dateModified") and mwp["lastReviewed"] != mwp["dateModified"]:
            out.w("lastReviewed ≠ dateModified：只有營運資訊異動才該不同步（R4）")
        if not mwp.get("citation"):
            out.w("MedicalWebPage 沒有 citation")
        lr = (mwp.get("lastReviewed") or "")[:7]
        m = re.search(r"(更新|審閱)[：:]\s*(\d{4})年(\d{1,2})月", vis)
        if lr and m and f"{m.group(2)}-{int(m.group(3)):02d}" != lr:
            out.w(f"byline「{m.group(0)}」與 lastReviewed {lr} 月份不一致（§4-9）")

    # 安全要件
    (out.o if "bg-[#fdeeee]" in html else out.w)("危險徵象紅框" + ("" if "bg-[#fdeeee]" in html else " 沒找到（沿用站內紅框樣式）"))
    if "非急診" in vis:
        out.o("「非急診」定位")
    else:
        where = "只在隱藏層或 schema" if "非急診" in html else "全頁都沒有"
        out.w(f"可見層找不到「非急診」定位（§4-5；{where}）——新文章必備，舊文順手補要院長核可")

    hrefs = re.findall(r'href="(https?://[^"]+)"', vs.strip_noncontent(html))
    auth = [h for h in hrefs if any(a in h for a in AUTHORITY_HOSTS)]
    (out.o if auth else out.w)(f"權威外連 {len(auth)} 個" + ("" if auth else "（需疾管署／國健署／醫學會等）"))
    if not re.search(r'href="/services/', html):
        out.w("沒有內連到 /services/ 服務頁")

    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S)
    title = re.search(r"<title>(.*?)</title>", html, re.S)
    head = (h1.group(1) if h1 else "") + (title.group(1) if title else "")
    text_checks(vis, out.name, out, vaccine_page="疫苗" in head)


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    bad = 0
    for a in argv:
        p = Path(a)
        out = Out(a)
        src = p.read_text(encoding="utf-8")
        if any(str(p).endswith(n) for n in NON_ARTICLE):
            out.w("總覽頁，不套單篇衛教文模板：只跑文字類檢查")
            text_checks(vs.visible_text(src), p.name, out)
        elif p.suffix.lower() in (".html", ".htm"):
            html_checks(src, out)
        else:
            text_checks(re.sub(r"\s+", "", src), p.name, out, vaccine_page="疫苗" in src[:200])
        out.show()
        bad |= bool(out.err)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
