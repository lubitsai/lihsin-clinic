#!/usr/bin/env python3
"""官網「線上小幫手」資料檔產生器：AI 客服知識庫正本＋首頁門診時間 → /clinic-assistant/knowledge.json。

線上小幫手（2026-09-24 起取代 Chatbase）是純前端的規則分流＋常見問題檢索，
不連任何語言模型，所以它能說的每一句話都必須來自這支工具產出的 JSON：

    internal/AI客服知識庫_立欣診所_正本_*.md（最新一份）
        ├── 二、開場白＋建議問題（逐字）
        ├── 三、急症腳本／次級紅旗（逐字）
        ├── 四、診所基本事實、現場掛號、網路預約規則、⏰ 目前官網公告
        ├── 五、Q&A 本體（官網 FAQ 結構化資料鏡像，逐字）
        └── 六、補充問答（⏰ 12 月後整節刪）
    index.html
        └── 可見門診時間表＋JS 的 SCHEDULE/EXCEPTIONS（沿用 sync_schedule.py 的解析與交叉核對）
    internal/AI客服_自費價目.json
        └── 自費價目比對規則＋官網版回覆（院長 2026-10-05；§4-12 例外擴充）
                    │
                    ▼
    clinic-assistant/knowledge.json（產生檔，勿手改）

知識庫正本在 internal/（_redirects 擋成 404），公開部署的只有這份 JSON，
所以系統指示、合規自檢、維護規則這些內部段落刻意不輸出。

用法：
    python3 internal/tools/build_assistant_kb.py            # 產生／更新 knowledge.json
    python3 internal/tools/build_assistant_kb.py --check    # 不寫檔；與現況不一致即 exit 1

什麼時候要重跑（validate_site.py 會以 ERROR 擋下漏跑）：
- 重產知識庫正本（build_chatbot_kb.py）之後
- 改首頁門診時間表或 EXCEPTIONS（門診異動公告）之後——與 sync_schedule.py 同批
- 首頁公告上架／下架之後（第四節 ⏰ 公告表由 build_chatbot_kb.py 從首頁產生，先跑它再跑本工具）
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sync_schedule  # noqa: E402

SITE = 'https://lhpedclinic.com.tw'
OUT_REL = 'clinic-assistant/knowledge.json'
KB_GLOB = 'AI客服知識庫_立欣診所_正本_*.md'
PRICES_REL = 'internal/AI客服_自費價目.json'
# 公開 JSON 的護欄：官網不提優惠與藥物俗名（院長 2026-10-05 裁示；LINE 版優惠文字只放 LINE 程式包）
PRICE_FORBIDDEN = re.compile(r'原價|推廣|優惠|同行|折抵|每人折|瘦瘦筆|瘦瘦針|猛健樂|週纖達|胰妥讚|Mounjaro|Wegovy')


class KbError(RuntimeError):
    pass


def section(text: str, start: str, end: str) -> str:
    try:
        return text.split(start, 1)[1].split(end, 1)[0]
    except IndexError:
        raise KbError(f'找不到段落 {start!r}…{end!r}')


def code_blocks(text: str) -> list[str]:
    return [b.strip('\n') for b in re.findall(r'```\n(.*?)```', text, re.S)]


def plain(md: str) -> str:
    """Markdown 粗體／行內碼去標記；答案本身是純文字，這裡只處理第四、六節的手寫段落。"""
    md = re.sub(r'\*\*(.+?)\*\*', r'\1', md)
    md = re.sub(r'`([^`]+)`', r'\1', md)
    return md.strip()


def page_titles(root: Path, paths: set[str]) -> dict[str, str]:
    out = {}
    for p in sorted(paths):
        f = root / (p.lstrip('/') + ('index.html' if p.endswith('/') else ''))
        if not f.exists():
            raise KbError(f'知識庫來源頁不存在：{p}（先重產知識庫正本）')
        m = re.search(r'<title>(.*?)</title>', f.read_text(encoding='utf-8'), re.S)
        title = re.sub(r'\s+', ' ', m.group(1)).strip() if m else p
        # 「主題｜立欣診所…」只留主題，卡片上當「出自」標籤
        out[p] = re.split(r'\s*[｜|]\s*', title)[0].replace('&amp;', '&')
    return out


def extract_qa(text: str, prefix: str) -> list[dict]:
    rows = []
    pattern = re.compile(r'^\*\*(' + prefix + r'\d+)\s*(⏰)?｜(.*?)\*\*\s*\n', re.M)
    for m in pattern.finditer(text):
        tail = text[m.end():]
        end = re.search(r'^\*\*[QS]\d+|^#{2,3} |^---\s*$', tail, re.M)
        answer = tail[:end.start() if end else len(tail)].strip()
        pages = re.findall(r'^### 來源頁：`([^`]+)`', text[:m.start()], re.M)
        rows.append({
            'id': m.group(1),
            # 只認開頭的「★ 」為核心題標記；標題內文的 ★（如量表題號標記）保留（2026-11-26j）
            'title': re.sub(r'^★\s*', '', m.group(3)).strip(),
            'answer': answer,
            'path': pages[-1] if pages else '/',
            'core': m.group(3).startswith('★'),
            'seasonal': bool(m.group(2)),
        })
    return rows


def load_prices(root: Path) -> dict:
    path = root / PRICES_REL
    if not path.exists():
        raise KbError(f'找不到 {PRICES_REL}')
    src = json.loads(path.read_text(encoding='utf-8'))
    rules, seen = [], set()
    for r in src['rules']:
        if r['id'] in seen:
            raise KbError(f'自費價目 ID 重複：{r["id"]}')
        seen.add(r['id'])
        if r.get('kind') not in ('vaccine', 'test', 'weight', 'other', 'ask') or not r.get('all') or not r.get('reply'):
            raise KbError(f'自費價目 {r["id"]} 缺 kind／all／reply')
        for rx in r['all'] + ([r['not']] if r.get('not') else []):
            try:
                re.compile(rx)
            except re.error as e:
                raise KbError(f'自費價目 {r["id"]} 規則無法編譯：{rx}（{e}）')
        bad = PRICE_FORBIDDEN.search(r['reply'])
        if bad:
            raise KbError(f'自費價目 {r["id"]} 的官網回覆含「{bad.group(0)}」（官網不提優惠與藥物俗名）')
        extra = set(r) - {'id', 'kind', 'all', 'not', 'reply'}
        if extra:
            raise KbError(f'自費價目 {r["id"]} 有未知欄位 {sorted(extra)}（LINE 專用文字不得進公開 JSON）')
        rules.append({k: r[k] for k in ('id', 'kind', 'all', 'not', 'reply') if k in r})
    # 價目回覆後的相關題目（院長 2026-11-30）：以 FAQ 標題指定，標題是否存在在 build() 檢查
    by_id = {r['id']: r for r in rules}
    for g in src.get('related', []):
        for rid in g['ids']:
            if rid not in by_id:
                raise KbError(f'自費價目 related 指到不存在的規則：{rid}')
            if 'related' in by_id[rid]:
                raise KbError(f'自費價目 {rid} 出現在兩組 related')
            by_id[rid]['related'] = list(g['titles'])
    return {'reviewed_at': src['reviewed_at'], 'no_data': src['no_data'], 'rules': rules}


def build(root: Path, kb_path: Path) -> dict:
    kb = kb_path.read_text(encoding='utf-8')
    m = re.search(r'_(\d{8})\.md$', kb_path.name)
    if not m:
        raise KbError(f'知識庫檔名缺日期：{kb_path.name}')
    reviewed = f'{m.group(1)[:4]}-{m.group(1)[4:6]}-{m.group(1)[6:]}'

    # ── 二、開場白＋建議問題；三、急症腳本（逐字，院長核可過的 Chatbase 文字） ──
    greet_blocks = code_blocks(section(kb, '## 二、', '## 三、'))
    if len(greet_blocks) != 2:
        raise KbError(f'第二節應有開場白與建議問題兩個程式碼區塊，實得 {len(greet_blocks)}')
    urgent_blocks = code_blocks(section(kb, '## 三、', '## 四、'))
    if len(urgent_blocks) != 3:
        raise KbError(f'第三節應有急症、次級紅旗、自傷急症三段固定回覆，實得 {len(urgent_blocks)}')

    # ── 四、診所基本事實 ──
    ops = section(kb, '## 四、', '## 五、')
    facts = {}
    for k, v in re.findall(r'^\| (\S[^|]*?) \| (.*?) \|$', ops.split('### ')[0], re.M):
        if k in ('項目', '---'):
            continue
        # 括號內指向系統指示的維護註記不對外
        facts[k] = plain(re.sub(r'；[^；）]*系統指示[^）]*', '', v))
    for need in ('名稱', '地址', '電話', 'LINE', '網路預約', '看診進度查詢', 'Email', '醫師'):
        if need not in facts:
            raise KbError(f'第四節基本事實缺「{need}」')

    guides = []
    walkin = re.search(r'### 現場掛號\n(.*?)(?=^### )', ops, re.S | re.M)
    if not walkin:
        raise KbError('第四節缺「現場掛號」')
    # 每個條目一則；第一則固定 G1＝掛號時間（search.js 以 G1 回答「幾點開始掛號」），其餘以粗體小標當標題
    for i, item in enumerate(re.findall(r'^- (.*(?:\n  .*)*)', walkin.group(1), re.M)):
        item = re.sub(r'（來源：[^）]*）', '', item.replace('\n  ', ''))
        head = re.match(r'\*\*(.+?)\*\*[：:]?(.*)', item)
        guides.append({'id': f'G{len(guides) + 1}', 'title': '現場掛號' + (f'：{head.group(1)}' if i and head else ''),
                       'answer': plain(item if not i else (head.group(2) if head else item)),
                       'path': '/visit-guide.html'})
    # 門診收費標準：系統指示第 5 條的唯一例外（院長 2026-09-24 核可），整張表逐字輸出
    fee_sec = re.search(r'### 門診收費標準[^\n]*\n(.*?)(?=^### )', ops, re.S | re.M)
    if not fee_sec:
        raise KbError('第四節缺「門診收費標準」')
    fee_rows = [[c.strip() for c in ln.strip().strip('|').split('|')]
                for ln in fee_sec.group(1).splitlines() if ln.startswith('|')]
    fee_rows = [r for r in fee_rows if not set(''.join(r)) <= set('-')]
    fees = {'header': fee_rows[0], 'rows': fee_rows[1:],
            'notes': [plain(re.sub(r'（來源：[^）]*）', '', x)) for x in re.findall(r'^- (.*)$', fee_sec.group(1), re.M)]}
    if len(fees['header']) != 3 or not fees['rows'] or any(len(r) != 3 for r in fees['rows']):
        raise KbError('門診收費標準表格格式不符（應為 身分｜掛號費｜部分負擔 三欄）')
    guides.append({'id': f'G{len(guides) + 1}', 'title': '門診收費標準：掛號費與健保部分負擔', 'fee': True,
                   'answer': '\n'.join([f'{r[0]}：掛號費 {r[1]}、健保部分負擔 {r[2]}' for r in fees['rows']] + fees['notes']),
                   'path': '/visit-guide.html'})
    quota = re.search(r'### 預約名額[^\n]*\n(.*?)(?=^### )', ops, re.S | re.M)
    for item in re.findall(r'^- (.*(?:\n  .*)*)', quota.group(1) if quota else '', re.M):
        head = re.match(r'\*\*(.+?)\*\*[：:]?(.*)', item.replace('\n  ', ''))
        guides.append({'id': f'G{len(guides) + 1}', 'title': '預約名額' + (f'：{head.group(1)}' if head else ''),
                       'answer': plain(head.group(2) if head else item), 'path': '/visit-guide.html'})
    rules = re.search(r'### 網路預約規則[^\n]*\n(.*?)(?=^> |^### )', ops, re.S | re.M)
    if not rules:
        raise KbError('第四節缺「網路預約規則」')
    for item in re.findall(r'^- (.*)$', rules.group(1), re.M):
        head = re.match(r'\*\*(.+?)\*\*[：:]?(.*)', item)
        # 無粗體小標的條目以第一個子句當標題（逐字，不自編）
        title = head.group(1) if head else re.split(r'[，；。]', item, 1)[0]
        guides.append({'id': f'G{len(guides) + 1}', 'title': '網路預約規則：' + title,
                       'answer': plain(head.group(2) if head else item),
                       'path': '/visit-guide.html'})
    # 流感疫苗預購規則（院長 2026-09-27；官網可見層不刊登，只在有人問「預購」時由 search.js 帶出）
    pre = re.search(r'### 流感疫苗預購規則[^\n]*\n(.*?)(?=^### |^> |^---)', ops, re.S | re.M)
    for item in re.findall(r'^- (.*(?:\n  .*)*)', pre.group(1) if pre else '', re.M):
        item = re.sub(r'（院長[^）]*）', '', item.replace('\n  ', ''))
        head = re.match(r'\*\*(.+?)\*\*[：:]?(.*)', item)
        guides.append({'id': f'G{len(guides) + 1}', 'title': '流感疫苗預購規則' + (f'：{head.group(1)}' if head else ''),
                       'answer': plain(head.group(2) if head else item), 'path': '/news/flu-vaccine-2026.html'})
    late = re.search(r'^> \*\*預約遲到 vs 現場號過號[^*]*\*\*[：:](.*?)(?=^### )', ops, re.S | re.M)
    if late:
        guides.append({'id': f'G{len(guides) + 1}', 'title': '預約遲到 vs 現場號過號',
                       'answer': plain(re.sub(r'\n> ?', '', late.group(1))
                                       .replace('第五節 Q&A「過號」題與\n', '').replace('第五節 Q&A「過號」題與', '')
                                       .replace('`visit-guide.html#missed-number`', f' {SITE}/visit-guide.html#missed-number ')),
                       'path': '/visit-guide.html'})

    notices = []
    table = re.search(r'### ⏰ 目前官網公告[^\n]*\n(.*?)(?=^> |^---|\Z)', ops, re.S | re.M)
    for line in (table.group(1) if table else '').splitlines():
        cells = [c.strip() for c in line.strip().strip('|').split('|')]
        if len(cells) not in (3, 4) or cells[0] in ('公告', '---') or set(cells[0]) <= set('-'):
            continue
        # 4 欄（2026-09-28e 起，build_chatbot_kb.py 從首頁公告產生）：公告｜類別｜官網逐字｜下架日；
        # 類別＝門診異動 即為門診公告（颱風、停診等標題不一定含「門診」）。3 欄為舊手寫格式。
        kind = cells[1] if len(cells) == 4 else ''
        text, until_cell = cells[-2], cells[-1]
        until = re.search(r'\d{4}-\d{2}-\d{2}', until_cell)
        if not until:
            raise KbError(f'公告「{cells[0]}」缺下架日：{until_cell}')
        notices.append({'id': f'N{len(notices) + 1}', 'title': cells[0], 'answer': plain(text),
                        'valid_until': until.group(0),
                        'schedule': kind == '門診異動' if kind else '門診' in cells[0]})

    # 門診公告涵蓋的起日：取自 notices/notices.json（與首頁 #clinic-notice 一一對應，check_visit_facts 比對），
    # 依 end＝下架日配對；日期查詢據此在「該日」附上公告（代診時段不變、EXCEPTIONS 無條目時也看得到）。
    nj = root / 'notices' / 'notices.json'
    spans = json.loads(nj.read_text(encoding='utf-8')).get('notices', []) if nj.exists() else []
    for r in notices:
        starts = [x['start'] for x in spans if r['schedule'] and x.get('end') == r['valid_until'] and x.get('start')]
        if starts:
            r['start'] = min(starts)

    # ── 五、Q&A 本體 ──
    faqs = extract_qa(section(kb, '<!-- KB:QA:BEGIN -->', '<!-- KB:QA:END -->'), 'Q')
    stats = re.search(r'題目總數[^|]*\|\s*\**(\d+)', section(kb, '<!-- KB:STATS:BEGIN -->', '<!-- KB:STATS:END -->'))
    if stats and int(stats.group(1)) != len(faqs):
        raise KbError(f'Q&A 本體解析 {len(faqs)} 題，與規模表 {stats.group(1)} 題不符（格式變了？）')
    ids = [r['id'] for r in faqs]
    if ids != [f'Q{i:03}' for i in range(1, len(faqs) + 1)]:
        raise KbError('Q&A 編號不連續，可能漏題')

    # ── 六、補充問答（⏰ 12 月後整節刪 → 到期日 12-31） ──
    supp_text = section(kb, '## 六、', '## 七、')
    supp = extract_qa(supp_text, 'S')
    supp_until = f'{reviewed[:4]}-12-31' if re.search(r'12 ?月後整節刪', supp_text) else None
    for r in supp:
        r['path'] = '/'
        r['valid_until'] = supp_until

    ids_all = [r['id'] for r in faqs + supp + guides + notices]
    if len(ids_all) != len(set(ids_all)):
        raise KbError('產出的題目 ID 重複')
    for r in faqs + supp + guides + notices:
        if not r['answer']:
            raise KbError(f'{r["id"]} 答案為空')

    titles = page_titles(root, {r['path'] for r in faqs + supp + guides})
    for r in faqs + supp + guides:
        r['page'] = titles[r['path']]

    html = (root / 'index.html').read_text(encoding='utf-8')
    try:
        sched = sync_schedule.build(html)
    except sync_schedule.ScheduleError as e:
        raise KbError(f'首頁門診時間表解析失敗：{e}')

    data = {
        '_comment': '由 internal/tools/build_assistant_kb.py 從 AI 客服知識庫正本與 index.html 產生，請勿手動編輯',
        'source': {'kb': kb_path.name, 'kb_sha256': hashlib.sha256(kb.encode()).hexdigest()},
        'reviewed_at': reviewed,
        'site': SITE,
        'greeting': greet_blocks[0],
        'suggestions': [s.strip() for s in greet_blocks[1].splitlines() if s.strip()],
        'urgent_reply': urgent_blocks[0],
        'soon_reply': urgent_blocks[1],
        'selfharm_reply': urgent_blocks[2],
        'facts': facts,
        'fees': fees,
        'prices': load_prices(root),
        'schedule': {'weekly': sched['weekly'], 'exceptions': sched['exceptions']},
        'notices': notices,
        'faqs': faqs + supp + guides,
    }
    known = {r['title'] for r in data['faqs']}
    for r in data['prices']['rules']:
        for t in r.get('related', []):
            if t not in known:
                raise KbError(f'自費價目 {r["id"]} 的相關題目找不到（標題改了？）：{t}')
    return data


def latest_kb(root: Path) -> Path:
    found = sorted((root / 'internal').glob(KB_GLOB))
    if not found:
        raise KbError(f'internal/ 下找不到 {KB_GLOB}')
    return found[-1]


def main() -> int:
    ap = argparse.ArgumentParser(description='AI 客服知識庫正本 → 線上小幫手 knowledge.json')
    ap.add_argument('--root', default='.')
    ap.add_argument('--kb', help='知識庫正本路徑（預設取 internal/ 下日期最新的一份）')
    ap.add_argument('--check', action='store_true', help='只檢查，不寫檔；不一致 exit 1')
    args = ap.parse_args()

    root = Path(args.root).resolve()
    try:
        kb_path = Path(args.kb).resolve() if args.kb else latest_kb(root)
        data = build(root, kb_path)
    except KbError as e:
        print(f'✗ {e}', file=sys.stderr)
        return 2

    rendered = json.dumps(data, ensure_ascii=False, separators=(',', ':')) + '\n'
    target = root / OUT_REL
    summary = (f"FAQ {sum(r['id'][0] == 'Q' for r in data['faqs'])}＋補充 {sum(r['id'][0] == 'S' for r in data['faqs'])}"
               f"＋預約掛號 {sum(r['id'][0] == 'G' for r in data['faqs'])}｜公告 {len(data['notices'])}"
               f"｜門診特例 {len(data['schedule']['exceptions'])} 日｜來源 {kb_path.name}")
    if args.check:
        current = target.read_text(encoding='utf-8') if target.exists() else ''
        if current != rendered:
            print(f'✗ {OUT_REL} 與知識庫正本／首頁門診時間不一致，請執行 '
                  'python3 internal/tools/build_assistant_kb.py', file=sys.stderr)
            return 1
        print(f'✓ {OUT_REL} 已同步（{summary}）')
        return 0
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(rendered, encoding='utf-8')
    print(f'✓ 已寫入 {OUT_REL}（{len(rendered.encode()) // 1024} KB；{summary}）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
