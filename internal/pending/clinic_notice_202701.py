#!/usr/bin/env python3
"""2027 年 1 月門診醫師異動：三則純文字公告，分三個週日 21:10 上線（院長 2026-12-27「分三則」「FINISH」）。

用法（在 lihsin-clinic repo 根目錄、最新 main 上）：python3 clinic_notice_202701.py <1|2|3>
  stage 1 → 2027-01-03（日）21:10：上 1/5 公告；清掉已過期的 12/17、12/29 兩則（卡、圖、A4、notices.json、EXCEPTIONS）
  stage 2 → 2027-01-10（日）21:10：上 1/15～1/18 公告；清掉已過期的 1/5 那則
  stage 3 → 2027-01-17（日）21:10：上 1/22、1/29 公告，排在 1/15～1/18 那則之後
公告區若出現本腳本不認得的公告（別的 session 新加的），一律中止，改人工處理。
"""
import json, re, sys, os, subprocess

CARDS = {
 '20270105': dict(start='2027-01-05', end='2027-01-05', title='1 月門診醫師異動（1/5）',
   kb='1/5 晚診醫師異動', applies='<time datetime="2027-01-05">2027 年 1 月 5 日（二）</time>',
   dates='1 月 5 日（二）', summary='1/5（二）晚診改由李醫師看診。',
   body='1 月 5 日（二）晚診（18:30–21:30）改由李醫師看診。<br>有疑問請來電 06-2516086 或 LINE @lhpedclinic。',
   note='1/5（二）晚診改李醫師（原蔡醫師）。院長 2026-12-27 定稿；依 11-17e 於 1/3（日）21:10 上線。',
   exc={'2027-01-05': "[[480,720,'早診','蔡'],[870,1080,'午診','蔡'],[1110,1290,'晚診','李']], // 1/5（二）晚診改李醫師（原蔡醫師）；早、午診照常"}),
 '20270115': dict(start='2027-01-15', end='2027-01-18', title='1 月門診醫師異動（1/15～1/18）',
   kb='1/15～1/18 李醫師出國進修門診異動', applies='<time datetime="2027-01-15">2027 年 1 月 15 日（五）</time>至 <time datetime="2027-01-18">1 月 18 日（一）</time>',
   dates='1 月 15 日（五）至 1 月 18 日（一）',
   summary='1/15（五）至 1/18（一）李醫師出國進修：1/16（六）午診、1/17（日）早診、1/18（一）晚診由蔡醫師看診。',
   body='1 月 15 日（五）至 1 月 18 日（一）李醫師出國進修：<br>1 月 16 日（六）午診（14:30–18:00）改由蔡醫師看診。<br>1 月 17 日（日）早診（08:00–11:30）由蔡醫師看診，晚診照常。<br>1 月 18 日（一）晚診（18:30–21:30）由蔡醫師看診。<br>其餘門診時間與醫師照常。有疑問請來電 06-2516086 或 LINE @lhpedclinic。',
   note='1/15–1/18 李醫師出國進修：1/16 午診蔡、1/17 早診蔡（延長至 11:30）、1/18 晚診蔡（延長至 21:30）。院長 2026-12-27 定稿；依 11-17e 於 1/10（日）21:10 上線。',
   exc={'2027-01-16': "[[480,690,'早診','蔡'],[870,1080,'午診','蔡']], // 1/16（六）李醫師出國進修，午診改蔡醫師；早診照常",
        '2027-01-17': "[[480,690,'早診','蔡'],[1110,1260,'晚診','蔡']], // 1/17（日）李醫師出國進修，早診只蔡醫師（看到 11:30）；晚診照常",
        '2027-01-18': "[[480,720,'早診','蔡'],[870,1080,'午診','蔡'],[1110,1290,'晚診','蔡']], // 1/18（一）李醫師出國進修，晚診只蔡醫師（看到 21:30）；早、午診照常"}),
 '20270122': dict(start='2027-01-22', end='2027-01-29', title='1 月門診醫師異動（1/22、1/29）',
   kb='1/22 早診、1/29 晚診醫師異動', applies='<time datetime="2027-01-22">2027 年 1 月 22 日（五）</time>、<time datetime="2027-01-29">1 月 29 日（五）</time>',
   dates='1 月 22 日（五）、1 月 29 日（五）', summary='1/22（五）早診、1/29（五）晚診改由李醫師看診。',
   body='1 月 22 日（五）早診（08:00–12:00）改由李醫師看診。<br>1 月 29 日（五）晚診（18:30–21:30）改由李醫師看診。<br>有疑問請來電 06-2516086 或 LINE @lhpedclinic。',
   note='1/22（五）早診改李醫師、1/29（五）晚診改李醫師（原蔡醫師）。院長 2026-12-27 定稿「分三則」；兩天合一則於 1/17（日）21:10 上線。',
   exc={'2027-01-22': "[[480,720,'早診','李'],[870,1080,'午診','蔡'],[1110,1290,'晚診','蔡']], // 1/22（五）早診改李醫師（原蔡醫師）；午、晚診照常",
        '2027-01-29': "[[480,720,'早診','蔡'],[870,1080,'午診','蔡'],[1110,1290,'晚診','李']], // 1/29（五）晚診改李醫師（原蔡醫師）；早、午診照常"}),
}
STAGES = {'1': ('2027-01-03', ['20270105']), '2': ('2027-01-10', ['20270115']), '3': ('2027-01-17', ['20270115', '20270122'])}
OLD_OK = {'20261217', '20261229', '20270105', '20270115'}

def card(k, last):
    c = CARDS[k]; mb = '' if last else ' mb-14'
    return (f'<!-- 公告：門診異動 {c["note"]}\n     純文字公告卡（院長 2026-12-21「非必要不出圖」；比照 11-02s 純文字卡，必帶 data-kb-title）。 -->\n'
      f'<div class="notice-item max-w-3xl mx-auto fade-in-up{mb}" data-expires="{c["end"]}" data-kb-title="{c["kb"]}">\n'
      f'<p class="text-gray-600 font-chinese text-center mb-4">適用日期：{c["applies"]}</p>\n'
      f'<div class="rounded-3xl shadow-md border-2 border-[#A8C69F] bg-[#f8faf7] p-6 md:p-8 text-left">\n'
      f'<h3 class="text-lg md:text-xl font-bold text-[#587449] font-chinese mb-3">{c["title"]}</h3>\n'
      f'<p class="text-sm md:text-base text-gray-600 font-chinese leading-relaxed">{c["body"]}</p>\n'
      f'</div>\n</div>\n\n')

def main(stage):
    pub, keys = STAGES[stage]
    h = open('index.html', encoding='utf-8').read()
    a = h.index('作法與五處必改見 internal/SOP_門診異動與時間更新.md'); a = h.index('-->', a) + 3
    b = h.index('<div class="text-center mt-8">', a)
    region = h[a:b]
    ids = {k for k in OLD_OK if (f'clinic-notice-{k}' in region) or (k in CARDS and CARDS[k]['kb'] in region)}
    n_items = region.count('class="notice-item')
    if n_items != len(ids):
        sys.exit(f'ABORT：公告區有 {n_items} 則，本腳本只認得 {sorted(ids)}，請人工處理')
    new_region = '\n\n' + ''.join(card(k, i == len(keys) - 1) for i, k in enumerate(keys)) + ' '
    h = h[:a] + new_region + h[b:]
    # EXCEPTIONS：清掉早於上線日的，加入本則
    s = h.index('var EXCEPTIONS = {'); e = h.index('};', s)
    blk = h[s:e]
    lines = blk.split('\n')
    keep = [l for l in lines if not (m := re.match(r"\s*'(\d{4}-\d{2}-\d{2})':", l)) or m.group(1) >= pub]
    have = {re.match(r"\s*'(\d{4}-\d{2}-\d{2})':", l).group(1) for l in keep if re.match(r"\s*'(\d{4}-\d{2}-\d{2})':", l)}
    add = {d: v for k in keys for d, v in CARDS[k]['exc'].items() if d not in have}
    dated = [l for l in keep[1:] if re.match(r"\s*'\d{4}", l)] + [f" '{d}': {v}" for d, v in add.items()]
    dated.sort()
    rest = [l for l in keep[1:] if not re.match(r"\s*'\d{4}", l)]
    removed = sorted(set(re.findall(r"'(\d{4}-\d{2}-\d{2})':", blk)) - have)
    if removed:
        rng = removed[0] if len(removed) == 1 else f'{removed[0]}～{removed[-1]}'
        rest.insert(0, f" // （{rng} 特例已過期，{pub} 隨新公告清除。）")
    rest = [l for l in rest if l.strip()]
    h = h[:s] + '\n'.join([lines[0]] + dated + rest) + '\n ' + h[e:]
    # dateModified（WebPage，營運資訊；lastReviewed 不跳）
    pat = re.compile(r'^( "datePublished": "2024-07-01",\n "dateModified": ")[^"]+(",)$', re.M)
    h, n = pat.subn(lambda m: m.group(1) + pub + 'T21:10:00+08:00' + m.group(2), h)
    assert n == 1, 'dateModified 定位失敗'
    open('index.html', 'w', encoding='utf-8').write(h)
    sm = open('sitemap.xml', encoding='utf-8').read()
    sm = re.sub(r'(<loc>https://lhpedclinic.com.tw/</loc>\s*<lastmod>)[^<]+', r'\g<1>' + pub, sm, count=1)
    open('sitemap.xml', 'w', encoding='utf-8').write(sm)
    # notices.json
    nj = json.load(open('notices/notices.json', encoding='utf-8'))
    nj['notices'] = [n for n in nj['notices'] if n['end'] >= pub and n['id'] not in {f'clinic-notice-{k}' for k in CARDS}]
    for k in keys:
        c = CARDS[k]
        nj['notices'].append({'id': f'clinic-notice-{k}', 'start': c['start'], 'end': c['end'], 'dates': c['dates'], 'summary': c['summary']})
    nj['notices'].sort(key=lambda n: n['start'])
    open('notices/notices.json', 'w', encoding='utf-8').write(json.dumps(nj, ensure_ascii=False, indent=2) + '\n')
    # 過期門診公告的圖與 A4（零引用才刪）
    for old in ('20261217', '20261229'):
        fs = [f'images/notice/clinic-notice-{old}.jpg', f'images/notice/clinic-notice-{old}.webp', f'internal/print/clinic-notice-{old}-A4.pdf']
        if any(os.path.exists(f) for f in fs):
            refs = subprocess.run(['git', 'grep', '-l', f'clinic-notice-{old}', '--', '*.html', '*.txt', '*.xml', '*.json', '*.js'], capture_output=True, text=True).stdout.split()
            refs = [r for r in refs if 'node_modules' not in r]
            if refs: sys.exit(f'ABORT：clinic-notice-{old} 仍被引用：{refs}')
            for f in fs:
                if os.path.exists(f): subprocess.run(['git', 'rm', '-q', f], check=True)
    print('stage', stage, 'OK', keys, 'EXCEPTIONS 清除', removed)

if __name__ == '__main__':
    main(sys.argv[1])
