#!/usr/bin/env python3
"""FAQ schema 的答案，在頁面可見文字裡找不找得到（09-25l 裁示的量測工具）。

用法：python3 internal/tools/check_faq_visible.py [--max 0.6]
做法：答案逐句拆成二字組，算有多少比例出現在可見文字（排除隱藏區與 script），取平均。
      含診所名稱、電話的句子不計。分數低＝答案大致只在 schema 裡，需人工判讀，不是 ERROR。
"""
import argparse, html, json, re, subprocess
from bs4 import BeautifulSoup

def norm(s): return re.sub(r'[\s\W_]+', '', html.unescape(re.sub('<[^>]+>', '', s)))

def walk(o):
    if isinstance(o, dict):
        yield o
        for v in o.values(): yield from walk(v)
    elif isinstance(o, list):
        for v in o: yield from walk(v)

def scan(path):
    d = BeautifulSoup(open(path, encoding='utf-8').read(), 'html.parser')
    nodes = [n for s in d.find_all('script', type='application/ld+json') for n in walk(json.loads(s.string))]
    for t in d(['script', 'style']): t.extract()
    for h in d.find_all(attrs={'aria-hidden': 'true'}):
        if '9999' in (h.get('style') or ''): h.extract()
    v = norm(d.body.get_text()); grams = {v[i:i+2] for i in range(len(v)-1)}
    for q in nodes:
        if q.get('@type') != 'Question': continue
        sc = []
        for x in re.split('[。；！？]', q['acceptedAnswer']['text']):
            z = norm(x)
            if len(z) >= 12 and not re.search('立欣診所|本院|本診所|06-25|@lhped', x):
                sc.append(sum(z[i:i+2] in grams for i in range(len(z)-1)) / (len(z)-1))
        yield q['name'], (sum(sc)/len(sc) if sc else None)

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--max', type=float, default=.6); a = ap.parse_args()
    fs = subprocess.check_output(['git', 'ls-files', '-z', '*.html'], text=True).split('\0')
    fs = [f for f in fs if f.startswith(('health/', 'services/', 'news/')) or f in ('index.html', 'visit-guide.html')]
    tot, low = 0, []
    for f in fs:
        for q, s in scan(f):
            tot += 1
            if s is not None and s < a.max: low.append((s, f, q))
    for s, f, q in sorted(low): print(f'{s:.2f} {f} | {q}')
    print(f'FAQ {tot} 題，低於 {a.max} 的 {len(low)} 題')
