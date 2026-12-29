#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gsc_genai_report.py — GSC 生成式 AI 成效月報（03 §十；2026-12-29 新增）

把 GSC「生成式 AI」成效與「整體」成效放在一起，算 AI 點擊占比、頁面 CTR 對照、
國家與裝置分布。**數字全部來自匯出檔，本工具不推估**；缺資料就印「—」。

用法（二擇一）：
  自動版：gsc_genai_sheet.gs 產生的試算表分頁「GSC_AI月資料」下載成 CSV
      python3 internal/tools/gsc_genai_report.py 月資料.csv [--month 2026-12] [--site 資源字串]
  手動版：GSC 後台兩份匯出（.zip 或 .csv），日期範圍必須相同
      python3 internal/tools/gsc_genai_report.py --ai AI匯出.zip --all 整體匯出.zip
  自測：  python3 internal/tools/gsc_genai_report.py --selftest

三個口徑（Google 官方定義，不可改）：
  1. AI 點擊與曝光**已包含在**整體數字內 → 只算占比，不可相加。
  2. 這份報表沒有查詢字詞、沒有平均排名，也分不出 AI 總覽與 AI 模式。
  3. 曝光只能並列，不能用「整體 − AI」推算非 AI 曝光（同一次搜尋可能兩邊都出現）。

退出碼：0 成功／1 輸入無法解析／2 自測失敗
"""
import argparse
import csv
import io
import pathlib
import re
import sys
import tempfile
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from gsc_core_queries import METRIC_KEYS, PREV_RE, norm_page, to_num  # noqa: E402

MIN_IMPR = 100      # 沿用 03 §9-5 的 28 天樣本門檻：曝光低於此數不解讀 CTR
TIDY = ['資源', '月份', '範圍', '維度', '項目', '點擊', '曝光']
DIM_RX = [('網頁', r'網頁|頁面|page'), ('國家', r'國家|countr'), ('裝置', r'裝置|device'), ('日期', r'日期|date')]


def add(data, scope, dim, key, clicks, impr):
    if dim == '網頁' and key.startswith('http'):
        key = norm_page(key) if 'lhpedclinic.com.tw' in key else key
    e = data.setdefault((scope, dim), {}).setdefault(key, [0, 0])
    e[0] += clicks or 0
    e[1] += impr or 0


def read_texts(path):
    p = pathlib.Path(path)
    if p.suffix.lower() == '.zip':
        with zipfile.ZipFile(p) as z:
            return [z.read(n).decode('utf-8-sig', 'replace') for n in z.namelist() if n.lower().endswith('.csv')]
    return [p.read_text(encoding='utf-8-sig', errors='replace')]


def load_tidy(path):
    """回傳 {資源: {月份: data}}"""
    rows = list(csv.reader(io.StringIO(read_texts(path)[0])))
    if not rows or rows[0][:7] != TIDY:
        raise ValueError(f'欄位不是 {TIDY}（請下載「GSC_AI月資料」分頁）')
    out = {}
    for r in rows[1:]:
        if len(r) >= 7 and r[0]:
            add(out.setdefault(r[0], {}).setdefault(r[1], {}), r[2], r[3], r[4], to_num(r[5]), to_num(r[6]))
    return out


def load_manual(data, scope, path):
    found = False
    for text in read_texts(path):
        rows = list(csv.reader(io.StringIO(text)))
        if not rows:
            continue
        dim = next((d for d, rx in DIM_RX if re.search(rx, rows[0][0], re.I)), None)
        idx = {}
        for i, h in enumerate(rows[0][1:], 1):
            if PREV_RE.search(h):
                continue                       # 比較匯出只取本期
            for m, rx in METRIC_KEYS:
                if rx.search(h):
                    idx.setdefault(m, i)
                    break
        if not dim or 'clicks' not in idx or 'impr' not in idx:
            continue
        found = True
        for r in rows[1:]:
            if len(r) > max(idx.values()) and r[0].strip():
                add(data, scope, dim, r[0].strip(), to_num(r[idx['clicks']]), to_num(r[idx['impr']]))
    if not found:
        raise ValueError(f'{path} 找不到含點擊與曝光的網頁／國家／裝置／日期表')


def total(data, scope):
    if (scope, '總計') in data:
        return data[(scope, '總計')]['總計']
    for dim in ('日期', '裝置'):                # 這兩張表不會被 1,000 列上限截斷
        if (scope, dim) in data:
            v = data[(scope, dim)].values()
            return [sum(x[0] for x in v), sum(x[1] for x in v)]
    return None


def rate(a, b):
    return a / b * 100 if b else None


def pc(v, digits=2):
    return '—' if v is None else f'{v:.{digits}f}%'


def share_row(label, data):
    ai, al = total(data, 'AI'), total(data, '整體')
    if al is None:
        return f'| {label} | — | — | — | — | — | — |'
    ai = ai or [0, 0]                          # 官方：期間內沒有 AI 曝光時不回傳任何列
    return (f'| {label} | {ai[0]:,.0f} | {al[0]:,.0f} | **{pc(rate(ai[0], al[0]), 1)}** | '
            f'{ai[1]:,.0f} | {pc(rate(*ai))} | {pc(rate(*al))} |')


def render(months, pick, site=''):
    d = months[pick]
    L = [f'# GSC 生成式 AI 成效｜{pick}', '',
         f'> 由 `internal/tools/gsc_genai_report.py` 自匯出檔合成{"；資源 `" + site + "`" if site else ""}。數字不推估。',
         '> AI 點擊已包含在整體點擊內，只看占比、不可相加。本報表沒有查詢字詞與平均排名。', '',
         '## 一、AI 點擊占比', '',
         '| 期間 | AI 點擊 | 整體點擊 | AI 占比 | AI 曝光 | AI CTR | 整體 CTR |', '|---|---|---|---|---|---|---|']
    L += [share_row(m + ('（18 日起）' if m == '2026-05' else ''), months[m]) for m in sorted(months)]
    ai, al = d.get(('AI', '網頁'), {}), d.get(('整體', '網頁'), {})
    site_ctr = rate(*(total(d, 'AI') or [0, 0]))

    def rows(keys):
        out = ['| 頁面 | AI 點擊 | AI 曝光 | AI CTR | 整體 CTR | 備註 |', '|---|---|---|---|---|---|']
        for k in keys:
            c, i = ai[k]
            out.append(f'| `{k}` | {c:,.0f} | {i:,.0f} | {pc(rate(c, i))} | {pc(rate(*al[k])) if k in al else "—"} | '
                       f'{"樣本少，CTR 不解讀" if i < MIN_IMPR else ""} |')
        return out if len(out) > 2 else ['（無資料）']
    L += ['', '## 二、已從 AI 搜尋得到點擊的頁面（前 20）', '']
    L += rows(sorted((k for k in ai if ai[k][0] > 0), key=lambda k: (-ai[k][0], -ai[k][1]))[:20])
    low = [k for k in ai if ai[k][1] >= MIN_IMPR and site_ctr and rate(*ai[k]) < site_ctr / 2]
    L += ['', '## 三、AI 曝光高、點擊低的頁面（前 20）', '',
          f'> 條件：AI 曝光 ≥ {MIN_IMPR}，且 AI CTR 低於全站 AI CTR（{pc(site_ctr)}）的一半。',
          '> **列在這裡只代表值得看，不代表要改**：答案已在 AI 摘要講完時，點擊低是正常的。', '']
    L += rows(sorted(low, key=lambda k: -ai[k][1])[:20])
    for n, dim in (('四', '國家'), ('五', '裝置')):
        a, b = d.get(('AI', dim), {}), d.get(('整體', dim), {})
        ta, tb = sum(v[0] for v in a.values()), sum(v[0] for v in b.values())
        L += ['', f'## {n}、{dim}', '']
        if not a:
            L.append('（無資料）')
            continue
        L += [f'| {dim} | AI 點擊 | 占 AI 點擊 | 占整體點擊 | AI 曝光 |', '|---|---|---|---|---|']
        for k in sorted(a, key=lambda k: (-a[k][0], -a[k][1]))[:10]:
            L.append(f'| {k} | {a[k][0]:,.0f} | {pc(rate(a[k][0], ta), 1)} | '
                     f'{pc(rate(b[k][0], tb), 1) if k in b else "—"} | {a[k][1]:,.0f} |')
    return '\n'.join(L) + '\n'


def selftest():
    s = 'sc-domain:lhpedclinic.com.tw'
    u = 'https://lhpedclinic.com.tw/health/'
    rows = [TIDY,
            [s, '2026-11', '整體', '總計', '總計', '900', '20000'],
            [s, '2026-12', 'AI', '總計', '總計', '50', '1,000'], [s, '2026-12', '整體', '總計', '總計', '1000', '30000'],
            [s, '2026-12', 'AI', '網頁', u + 'a', '20', '100'], [s, '2026-12', 'AI', '網頁', u + 'a.html', '25', '200'],
            [s, '2026-12', 'AI', '網頁', u + 'b.html', '1', '600'], [s, '2026-12', 'AI', '網頁', u + 'c.html', '0', '50'],
            [s, '2026-12', '整體', '網頁', u + 'a.html', '100', '1000'],
            [s, '2026-12', 'AI', '裝置', 'MOBILE', '40', '800'], [s, '2026-12', 'AI', '裝置', 'DESKTOP', '10', '200'],
            [s, '2026-12', '整體', '裝置', 'MOBILE', '900', '1']]
    with tempfile.TemporaryDirectory() as t:
        t = pathlib.Path(t)
        with open(t / 'm.csv', 'w', newline='', encoding='utf-8-sig') as f:
            csv.writer(f).writerows(rows)
        months = load_tidy(t / 'm.csv')[s]
        out = render(months, '2026-12', s)
        assert '| 2026-12 | 50 | 1,000 | **5.0%** | 1,000 | 5.00% | 3.33% |' in out, out
        assert '| 2026-11 | 0 | 900 | **0.0%** | 0 | — | 4.50% |' in out, out     # 沒有 AI 列＝0，不是缺資料
        assert '| `/health/a.html` | 45 | 300 | 15.00% | 10.00% |  |' in out, out  # 有無 .html 合併
        sec3 = out.split('## 三')[1].split('## 四')[0]
        assert '/health/b.html' in sec3 and '/health/c.html' not in sec3 and '/health/a.html' not in sec3
        assert '| MOBILE | 40 | 80.0% |' in out
        for name, c in (('ai', '5'), ('all', '50')):
            with zipfile.ZipFile(t / f'{name}.zip', 'w') as z:
                z.writestr('圖表.csv', f'日期,點擊,曝光,點閱率\n2026-12-01,{c},100,5%\n')
                z.writestr('網頁.csv', f'熱門網頁,過去 28 天點擊,前 28 天點擊,過去 28 天曝光,前 28 天曝光\n{u}a,{c},99,100,99\n')
                z.writestr('篩選器.csv', '篩選器,值\n搜尋類型,網頁\n')
        d = {}
        load_manual(d, 'AI', t / 'ai.zip')
        load_manual(d, '整體', t / 'all.zip')
        out = render({'手動匯出': d}, '手動匯出')
        assert '| 手動匯出 | 5 | 50 | **10.0%** |' in out, out
        assert '| `/health/a.html` | 5 | 100 | 5.00% | 50.00% |' in out, out
    print('selftest OK')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('tidy', nargs='?')
    ap.add_argument('--month')
    ap.add_argument('--site', help='試算表含多個資源時，指定資源名稱的一部分')
    ap.add_argument('--ai')
    ap.add_argument('--all', dest='overall')
    ap.add_argument('--out')
    ap.add_argument('--selftest', action='store_true')
    a = ap.parse_args()
    if a.selftest:
        try:
            selftest()
        except AssertionError as e:
            print(f'selftest FAIL: {e}', file=sys.stderr)
            return 2
        return 0
    try:
        if a.ai and a.overall:
            d, site, pick = {}, '', '手動匯出'
            load_manual(d, 'AI', a.ai)
            load_manual(d, '整體', a.overall)
            months = {pick: d}
        elif a.tidy:
            sites = load_tidy(a.tidy)
            hits = [s for s in sites if (a.site or 'lhpedclinic.com.tw') in s]
            if not hits:
                raise ValueError(f'找不到資源；檔案內有：{list(sites)}')
            site = hits[0]
            months = sites[site]
            pick = a.month or max(months)
            if pick not in months:
                raise ValueError(f'沒有 {pick}；檔案內有：{sorted(months)}')
        else:
            ap.print_help()
            return 1
    except (OSError, ValueError, zipfile.BadZipFile) as e:
        print(f'無法讀取輸入：{e}', file=sys.stderr)
        return 1
    md = render(months, pick, site)
    if a.out:
        pathlib.Path(a.out).write_text(md, encoding='utf-8')
        print(f'已寫入 {a.out}')
    else:
        print(md)
    return 0


if __name__ == '__main__':
    sys.exit(main())
