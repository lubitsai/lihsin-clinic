"""Cloud Run Functions entry point: linebot. No generative medical advice."""
import base64
import hashlib
import hmac
import json
import logging
import math
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from zoneinfo import ZoneInfo

from google.cloud import firestore
from core import Catalog, NONTEXT, RESUME_WORDS, decide, detect_lang, norm

ROOT = Path(__file__).parent
CATALOG = Catalog(json.loads((ROOT / 'faq.json').read_text(encoding='utf-8')))
LEGACY = json.loads((ROOT / 'legacy_messages.json').read_text(encoding='utf-8'))
REPLIES = CATALOG.replies
TAIPEI = ZoneInfo('Asia/Taipei')
STAFF_BUTTON = {'type':'action','action':{'type':'message','label':'請專人協助','text':'專人服務'}}
# 外語轉專人按鈕：標籤與送出文字都是核可的關鍵字（staff／スタッフ；院長 2026-12-12）
STAFF_BUTTONS = {'zh': STAFF_BUTTON, **{lang: {'type':'action','action':{'type':'message','label':r['staff_word'],
                 'text':r['staff_word']}} for lang, r in CATALOG.replies_intl.items()}}
DEFAULT_PASSTHROUGH = ('流感疫苗資訊', '過敏氣喘諮詢', '減重營養諮詢')
LATEST_NOTICE_BUTTON = '最新門診異動'   # 「診所資訊」卡片按鈕；2.37 起由程式回答，後台該組關鍵字回應關閉
DB = None

def database():
    global DB
    if DB is None:
        DB = firestore.Client(database=os.getenv('FIRESTORE_DATABASE', '(default)'))
    return DB

def collection(name):
    return database().collection(os.getenv('FIRESTORE_PREFIX', 'lh_helpdesk_') + name)

def now():
    return datetime.now(timezone.utc)

def line_api(path, payload):
    req = Request('https://api.line.me/v2/bot/' + path,
        data=json.dumps(payload, ensure_ascii=False).encode(),
        headers={'Authorization': 'Bearer ' + os.environ['LINE_CHANNEL_ACCESS_TOKEN'],
                 'Content-Type': 'application/json'}, method='POST')
    with urlopen(req, timeout=12) as response:
        return response.status

def reply(token, messages):
    if messages and token:
        line_api('message/reply', {'replyToken':token, 'messages':messages})

def message(text):
    return {'type':'text','text':text}

def with_staff_button(msg, extra=(), lang='zh'):
    return dict(msg, quickReply={'items':[*extra, STAFF_BUTTONS.get(lang, STAFF_BUTTON)]})

def intl(lang, key):
    """英日固定回覆；中文或沒有該語言時用原本的中文。"""
    return CATALOG.replies_intl.get(lang, {}).get(key) if lang != 'zh' else None

def utf16_clip(text, limit):
    return text.encode('utf-16-le')[:limit*2].decode('utf-16-le', errors='ignore')

def suggestion_message(items, lang='zh'):
    lines = [intl(lang, 'suggest_head') or REPLIES['suggest_head']] + [f"{i}. {item['title']}" for i, item in enumerate(items, 1)]
    buttons = [{'type':'action','action':{'type':'message',
                'label':utf16_clip(f"{i}. {item['title']}", 20), 'text':item['title']}}
               for i, item in enumerate(items, 1)]
    return with_staff_button(message('\n'.join(lines)), buttons, lang)

def question_buttons(texts):
    """Quick-reply buttons that send a follow-up question (or a rich-menu keyword) as the user."""
    return [{'type':'action','action':{'type':'message','label':utf16_clip(t, 20),'text':t}} for t in texts]

def auto_handoff():
    """AUTO_HANDOFF=on (default): questions the bot cannot answer at all, and images/files, open a staff case."""
    return os.getenv('AUTO_HANDOFF', 'on').strip().lower() not in ('off', '0', 'false', 'no')

def pending_hours():
    try:
        value = float(os.getenv('PENDING_HOURS', '24'))
        return value if math.isfinite(value) and 0 <= value <= 8760 else 24.0
    except ValueError:
        return 24.0

def pending_active(state):
    """A case silences the bot only until staff close it or PENDING_HOURS pass (0 = never auto-resume)."""
    if state.get('status') != 'pending':
        return False
    hours = pending_hours()
    since = state.get('pending_since') or state.get('created_at')
    if hours <= 0 or since is None:
        return True
    if not isinstance(since, datetime):
        return True  # malformed stored date: preserve human ownership
    if since.tzinfo is None:
        since = since.replace(tzinfo=timezone.utc)
    return now() - since < timedelta(hours=hours)

def passthrough_keywords():
    """Rich-menu keywords answered by the LINE backend. A malformed env value must not break every message."""
    raw = os.getenv('OA_PASSTHROUGH_KEYWORDS')
    if not raw:
        return set(DEFAULT_PASSTHROUGH)
    try:
        value = json.loads(raw)
        if isinstance(value, list) and all(isinstance(x, str) for x in value):
            return set(value)
    except ValueError:
        pass
    logging.error('helpdesk_bad_passthrough_env')
    return set(DEFAULT_PASSTHROUGH)

def admin_ids():
    return {x.strip() for x in os.getenv('ADMIN_USER_IDS','').split(',') if x.strip()}

def enabled_for(uid):
    mode = os.getenv('BOT_MODE','pilot')
    if mode == 'off':
        return False
    if mode == 'live':
        return True
    return uid in admin_ids() | {x.strip() for x in os.getenv('PILOT_USER_IDS','').split(',') if x.strip()}

# 使用統計（院長 2026-11-30）：每則訊息只在月份文件把「日_分類」計數 +1，不記問句、不記使用者 ID。
# 分類取 decide() 的原始結果（自動轉專人之前），所以「查無答案」即使轉給櫃檯也算缺口。
STAT_KEYS = {'answer':'answered', 'passthrough':'answered', 'suggest':'suggest', 'unknown':'unknown',
             'nontext':'nontext', 'handoff':'handoff', 'urgent':'urgent', 'soon':'soon'}
STAT_LABELS = [('answered','直接回答'), ('suggest','只給相關題目'), ('unknown','查無答案'), ('nontext','非文字（語音、圖片、檔案）'),
               ('handoff','主動要求專人'), ('urgent','急症'), ('soon','次級紅旗')]

def stats_ref(day):
    return collection('stats').document(day.strftime('%Y-%m'))

def count_usage(tx, ref, day, action):
    kind = STAT_KEYS.get(action)
    if ref is None or not kind:
        return   # silent (waiting for staff, ack) and resume are not questions
    tx.set(ref, {f'{day.day:02d}_{kind}': firestore.Increment(1)}, merge=True)

def usage_report(month):
    data = collection('stats').document(month).get().to_dict() or {}
    totals = {k: 0 for k, _ in STAT_LABELS}
    for key, n in data.items():
        kind = key.split('_', 1)[-1]
        if kind in totals and isinstance(n, int):
            totals[kind] += n
    total = sum(totals.values())
    if not total:
        return month + ' 尚無統計資料。'
    pct = lambda n: f'{n}（{n * 100 / total:.1f}%）'
    lines = [f'{month} LINE 小幫手使用統計（只有次數，不含問句與使用者資料）', f'總計 {total} 則']
    lines += [f'{label} {pct(totals[k])}' for k, label in STAT_LABELS]
    lines.append('「查無答案」已依設定轉給櫃檯；要補哪些常見問答，請參考櫃檯回覆的案件主題。官網小幫手請看 GA4 assistant_query。')
    return '\n'.join(lines)

# 提醒訂閱（分眾標籤，院長 2026-12-10「直接做第 0＋1 期、6 個標籤照用」）
# 只記家長自己勾選的主題，不連結病歷、不由程式推測；家長封鎖帳號即刪除。
SEGMENTS = [   # (key, 卡片按鈕文字, 員工指令簡稱)
    ('age_0_1', '孩子 0～1 歲', '0-1歲'), ('age_1_6', '孩子 1～6 歲', '1-6歲'), ('age_school', '孩子學齡', '學齡'),
    ('vaccine', '疫苗與流感提醒', '疫苗'), ('allergy', '過敏氣喘', '過敏'), ('weight', '減重營養', '減重')]
SEGMENT_LABEL = {k: label for k, label, _ in SEGMENTS}
SEGMENT_ALIAS = {**{k: k for k, _, _ in SEGMENTS}, **{a: k for k, _, a in SEGMENTS}, **{l.replace(' ', ''): k for k, l, _ in SEGMENTS}}
SUBSCRIBE_WORDS = {'提醒訂閱', '訂閱提醒', '我的提醒', '取消提醒', '取消訂閱'}
SEG_COLOR = '#7C9A6E'

def subscribe_enabled(uid):
    """SUBSCRIBE_MODE: bot（預設，跟 BOT_MODE／測試名單走）、all（測試模式期間也開放所有人訂閱）、off。"""
    mode = os.getenv('SUBSCRIBE_MODE', 'bot').strip().lower()
    if mode == 'off':
        return False
    return mode == 'all' or enabled_for(uid)

def subscription_ref(uid):
    return collection('subscriptions').document(uid)

def subscribed_tags(uid):
    tags = (subscription_ref(uid).get().to_dict() or {}).get('tags') or []
    return [k for k, _, _ in SEGMENTS if k in tags]   # 固定順序，忽略已停用的標籤

def apply_segment(uid, data):
    """Postback data 帶「要變成的狀態」（seg:on:x／seg:off:x／seg:clear），重送同一事件結果相同。"""
    parts = data.split(':')
    ref = subscription_ref(uid)
    if parts[1:] == ['clear']:
        ref.delete()
    elif len(parts) == 3 and parts[1] in ('on', 'off') and parts[2] in SEGMENT_LABEL:
        op = firestore.ArrayUnion if parts[1] == 'on' else firestore.ArrayRemove
        ref.set({'tags': op([parts[2]]), 'updated_at': now()}, merge=True)
    return subscribed_tags(uid)

def segment_card(tags):
    def button(key):
        on = key in tags
        return {'type':'button', 'height':'sm', 'style':'primary' if on else 'secondary',
                'color':SEG_COLOR if on else '#EEF2EC',
                'action':{'type':'postback', 'label':('✓ ' if on else '') + SEGMENT_LABEL[key],
                          'data':'seg:' + ('off' if on else 'on') + ':' + key}}
    def section(title, keys):
        return [{'type':'text','text':title,'size':'sm','weight':'bold','color':'#4d6b43','margin':'lg'},
                {'type':'box','layout':'vertical','spacing':'sm','margin':'sm','contents':[button(k) for k in keys]}]
    status = ('目前訂閱：' + '、'.join(SEGMENT_LABEL[k] for k in tags)) if tags else '目前尚未訂閱任何提醒'
    body = [{'type':'text','text':'◆ 提醒訂閱','weight':'bold','color':'#4d6b43','size':'lg'},
            {'type':'text','text':'點選想收到的提醒，可以複選，隨時可以回來修改。','size':'sm','wrap':True,'margin':'md','color':'#555555'},
            *section('孩子年齡', ['age_0_1', 'age_1_6', 'age_school']),
            *section('想收到的主題', ['vaccine', 'allergy', 'weight']),
            {'type':'text','text':status,'size':'sm','wrap':True,'margin':'lg','weight':'bold'},
            {'type':'text','text':'這裡只記錄您點選的項目，不連結病歷或看診紀錄；封鎖本帳號時一併刪除。門診異動等重要公告仍會傳給所有好友。',
             'size':'xs','wrap':True,'margin':'md','color':'#888888'}]
    footer = [{'type':'button','height':'sm','style':'link','color':'#888888',
               'action':{'type':'postback','label':'全部取消','data':'seg:clear'}}] if tags else []
    bubble = {'type':'bubble','body':{'type':'box','layout':'vertical','contents':body}}
    if footer:
        bubble['footer'] = {'type':'box','layout':'vertical','contents':footer}
    return {'type':'flex','altText':'提醒訂閱：' + status,'contents':bubble}

def line_api_json(path, payload, method='POST'):
    req = Request('https://api.line.me/v2/bot/' + path,
        data=json.dumps(payload, ensure_ascii=False).encode(),
        headers={'Authorization': 'Bearer ' + os.environ['LINE_CHANNEL_ACCESS_TOKEN'],
                 'Content-Type': 'application/json'}, method=method)
    with urlopen(req, timeout=30) as response:
        return json.loads(response.read() or b'{}')

AUDIENCE_CHUNK = 10000   # Messaging API：JSON 上傳每次最多 10,000 個 ID

def segment_counts():
    counts = {k: 0 for k, _, _ in SEGMENTS}
    people = 0
    for row in collection('subscriptions').stream():
        tags = (row.to_dict() or {}).get('tags') or []
        people += bool(tags)
        for t in tags:
            if t in counts:
                counts[t] += 1
    return people, counts

def build_audience(key):
    ids = [row.id for row in collection('subscriptions').where(
        filter=firestore.FieldFilter('tags', 'array_contains', key)).stream()]
    if not ids:
        return None, 0
    name = '小幫手訂閱_' + SEGMENT_LABEL[key].replace(' ', '') + '_' + now().astimezone(TAIPEI).strftime('%Y%m%d_%H%M')
    first = line_api_json('audienceGroup/upload', {'description':name, 'isIfaAudience':False,
                          'audiences':[{'id':u} for u in ids[:AUDIENCE_CHUNK]]})
    gid = first['audienceGroupId']
    for i in range(AUDIENCE_CHUNK, len(ids), AUDIENCE_CHUNK):
        line_api_json('audienceGroup/upload', {'audienceGroupId':gid,
                      'audiences':[{'id':u} for u in ids[i:i+AUDIENCE_CHUNK]]}, method='PUT')
    return name, len(ids)

def segment_command(args):
    if len(args) == 2:
        people, counts = segment_counts()
        lines = [f'提醒訂閱人數（只有人數；共 {people} 人至少訂閱一項）']
        lines += [f'{alias}｜{label}：{counts[k]} 人' for k, label, alias in SEGMENTS]
        lines.append('建立受眾：/客服 分眾 受眾 疫苗（簡稱：' + '、'.join(a for _, _, a in SEGMENTS) + '）')
        return '\n'.join(lines)
    if len(args) == 4 and args[2] == '受眾' and args[3] in SEGMENT_ALIAS:
        key = SEGMENT_ALIAS[args[3]]
        try:
            name, n = build_audience(key)
        except HTTPError as exc:
            logging.error('helpdesk_audience_failed status=%s', exc.code)
            return f'建立受眾失敗（LINE 回應 {exc.code}），名單未上傳。請稍後再試或改用官方帳號後台手動處理。'
        if not name:
            return SEGMENT_LABEL[key] + '目前沒有人訂閱，未建立受眾。'
        return (f'已建立受眾「{name}」，共 {n} 人。\n約 10～30 分鐘後可在官方帳號後台「群發訊息 → 篩選 → 受眾」選用。'
                '\n名單是此刻的快照：之後新訂閱或取消的人不會自動更新，下次推播前請重新建立。'
                '\n人數太少時 LINE 可能不會送出。')
    return '用法：/客服 分眾（看人數）或 /客服 分眾 受眾 疫苗'

def handoff_message(case, lang='zh'):
    if intl(lang, 'handoff'):
        return message(intl(lang, 'handoff').format(case=case))
    return message('您好，我是立欣診所小鹿客服。這個問題需要由專人確認，已登記待處理（案件編號：' + case + '）。\n機器人將暫停回覆，請留下您的問題，由診所人員於服務時間查看後回覆；此處非即時醫療諮詢。\n若需即時聯繫，請致電 06-2516086；不需要專人協助了，可輸入「結束專人服務」。')

@firestore.transactional
def plan_event(tx, event_ref, session_ref, uid, text, event, stats=None):
    """stats: (stats document ref, Taipei datetime) for the usage counter, or None to skip counting."""
    prior = event_ref.get(transaction=tx)
    session = session_ref.get(transaction=tx)
    state = session.to_dict() or {}
    if prior.exists:
        old = prior.to_dict()
        if old.get('done'):
            return []
        if pending_active(state) and old.get('action') not in ('urgent','soon','handoff'):
            tx.update(event_ref, {'done':True,'messages':[], 'delivery':'suppressed_during_human'})
            return []
        return old.get('messages', [])
    passthrough = passthrough_keywords()
    pending = pending_active(state)
    if text == '我的案件編號' and state.get('status') == 'pending':
        action, answer = 'answer', message('您的待處理案件編號：' + state['case_id'])
    elif norm(text) in RESUME_WORDS and state.get('status') == 'pending':
        action, answer = 'resume', None
    else:
        action, answer = decide(text, pending, CATALOG, LEGACY, passthrough, now().astimezone(TAIPEI).date())
    # 外語（院長 2026-12-12）：decide() 對 handoff／resume／unknown 回傳語言；圖片、語音看不出語言，沿用上一則外語訊息
    lang = answer if action in ('handoff', 'resume', 'unknown') and answer else detect_lang(text)
    if action == 'nontext':
        lang = state.get('lang', 'zh')
    if action == 'suggest' and isinstance(answer, dict):
        lang, answer = answer['lang'], answer['items']
    remember = {'lang': lang, 'intl_welcome': True} if lang != 'zh' and action not in ('silent',) else {}
    welcome = [message(intl(lang, 'welcome'))] if remember and not state.get('intl_welcome') and action != 'urgent' else []
    stat_action = action
    if action in ('unknown', 'nontext') and auto_handoff():
        # Nothing approved to say, not even a related question: hand over instead of a dead end.
        action = 'handoff'
    messages = []
    if pending and action in ('urgent', 'soon', 'silent'):
        # Store only a bounded recent question, not a transcript.
        tx.update(session_ref, {'latest_question':text[:500], 'updated_at':now()})
    if action == 'handoff':
        if state.get('status') == 'pending':
            # Past the auto-resume window and asking again: same case, waiting again.
            case = state['case_id']
            tx.update(session_ref, {'pending_since':now(), 'updated_at':now(), 'latest_question':text[:500], **remember})
        else:
            case = hashlib.sha256((uid + event['webhookEventId']).encode()).hexdigest()[:16].upper()
            tx.set(session_ref, {'status':'pending','case_id':case,'created_at':now(),'pending_since':now(),
                'updated_at':now(),'question':text[:500], 'latest_question':text[:500], **remember})
        messages = [handoff_message(case, lang)]
        remember = {}
    elif action == 'resume':
        tx.update(session_ref, {'status':'bot','closed_at':now(),'closed_by':'user',
                                'question':firestore.DELETE_FIELD,'latest_question':firestore.DELETE_FIELD, **remember})
        messages = [message(intl(lang, 'resumed') or REPLIES['resumed'])]
        remember = {}
    elif action in ('urgent', 'soon'):
        messages = [message(answer)]
    elif action == 'suggest':
        messages = [suggestion_message(answer, lang)]
    elif action in ('unknown', 'nontext'):
        messages = [with_staff_button(message(intl(lang, action) or REPLIES[action]), (), lang)]
    elif action == 'answer':
        if answer.get('type') == 'text':
            body = {k: v for k, v in answer.items() if k != 'buttons'}
            messages = [with_staff_button(body, question_buttons(answer.get('buttons', ())), lang)]
        else:
            messages = [answer]
    if messages and welcome:
        messages = welcome + messages
    if remember:
        tx.set(session_ref, {**remember, 'updated_at': now()}, merge=True)
    tx.set(event_ref, {'done':not bool(messages),'messages':messages,'action':action,
                       'expires_at':now()+timedelta(days=7)})
    if stats:
        count_usage(tx, stats[0], stats[1], stat_action)   # same transaction: a redelivered event is never counted twice
    return messages

@firestore.transactional
def close_case(tx, ref, expected_case, uid):
    snap = ref.get(transaction=tx)
    data = snap.to_dict() or {}
    if data.get('status') != 'pending' or data.get('case_id') != expected_case:
        return False
    tx.update(ref, {'status':'bot','closed_at':now(),'closed_by':uid,
                    'question':firestore.DELETE_FIELD,'latest_question':firestore.DELETE_FIELD})
    return True

def admin_command(uid, text):
    if uid not in admin_ids():
        return '此指令僅供已授權員工使用。'
    args = text.split()
    if len(args) >= 2 and args[1] == '待處理':
        cursor = args[2] if len(args) == 3 else None
        if len(args) > 3 or (cursor and not re.fullmatch(r'U[0-9a-f]{32}', cursor)):
            return '用法：/客服 待處理（下一頁請複製提供的指令）'
        query = collection('sessions').where(filter=firestore.FieldFilter('status','==','pending')).order_by('__name__')
        if cursor:
            query = query.start_after({'__name__': collection('sessions').document(cursor)})
        rows = list(query.limit(11).stream())
        if not rows:
            return '目前沒有待處理案件。'
        parts = ['待處理案件（每頁最多10筆）：']
        for row in rows[:10]:
            d = row.to_dict()
            since = d.get('pending_since') or d.get('created_at')
            when = since.replace(tzinfo=since.tzinfo or timezone.utc).astimezone(TAIPEI).strftime('%m/%d %H:%M') if isinstance(since, datetime) else ''
            note = '' if pending_active(d) else '（已逾時，小幫手已恢復回答，仍請回覆）'
            parts.append(d['case_id'] + ' ' + when + note + '\n' + d.get('question','')[:80] + '\n最近：' + d.get('latest_question','')[:80])
        if len(rows)>10:
            parts.append('下一頁：/客服 待處理 ' + rows[9].id)
        parts.append('請先在官方帳號聊天室回覆民眾，完成後輸入：/客服 結案 案件編號')
        return '\n\n'.join(parts)
    if len(args) >= 2 and args[1] == '分眾':
        return segment_command(args)
    if len(args) in (2, 3) and args[1] == '統計':
        month = args[2] if len(args) == 3 else now().astimezone(TAIPEI).strftime('%Y-%m')
        if not re.fullmatch(r'20\d\d-(0[1-9]|1[0-2])', month):
            return '用法：/客服 統計（本月）或 /客服 統計 2026-12'
        return usage_report(month)
    if len(args) == 3 and args[1] == '結案' and re.fullmatch(r'[A-Fa-f0-9]{16}', args[2]):
        case = args[2].upper()
        rows = list(collection('sessions').where(filter=firestore.FieldFilter('case_id','==',case)).limit(2).stream())
        if len(rows) != 1:
            return '找不到唯一案件，未變更。請核對案件編號。'
        ok = close_case(database().transaction(), rows[0].reference, case, uid)
        return '已結案；此民眾的下一則訊息恢復機器人回答。' if ok else '案件已結案或已變更，未再次修改。'
    return '員工指令：\n/客服 待處理\n/客服 結案 案件編號\n/客服 統計（本月）或 /客服 統計 2026-12\n/客服 分眾（提醒訂閱人數）\n/客服 分眾 受眾 疫苗（建立群發受眾）\n請先在官方帳號後台人工回答，再結案。'

def process_event(event):
    source = event.get('source', {})
    uid = source.get('userId')
    if event.get('mode') == 'standby':
        return
    if source.get('type') != 'user' or not uid:
        return
    if event.get('type') == 'unfollow':
        subscription_ref(uid).delete()   # 封鎖即刪除訂閱（隱私權政策承諾）；SUBSCRIBE_MODE=off 也照刪
        return
    if event.get('type') == 'postback':
        data = (event.get('postback') or {}).get('data', '')
        if data.startswith('seg:') and subscribe_enabled(uid):
            reply(event.get('replyToken'), [segment_card(apply_segment(uid, data))])
        return
    if event.get('type') != 'message':
        return
    msg = event.get('message', {})
    if msg.get('type') == 'sticker':
        return  # stickers never open a case or get a reply
    text = msg.get('text', '').strip() if msg.get('type') == 'text' else NONTEXT
    if not text:
        return
    token = event.get('replyToken')
    if text == '/我的ID':
        reply(token, [message('您的 LINE 使用者 ID：\n' + uid + '\n此 ID 不代表已取得管理權限。')])
        return
    if text.startswith('/客服'):
        reply(token, [message(admin_command(uid, text))])
        return
    if text in SUBSCRIBE_WORDS and subscribe_enabled(uid):
        reply(token, [segment_card(subscribed_tags(uid))])
        return
    if not enabled_for(uid):
        # Pilot/off preserve original menu behavior for non-pilot users.
        if text in LEGACY:
            reply(token, [LEGACY[text]])
        elif text == LATEST_NOTICE_BUTTON and text not in passthrough_keywords():
            # 後台「最新門診異動」關鍵字回應關掉後，pilot／off 期間一般民眾點卡片按鈕也要看得到公告（唯讀，不碰 Firestore）
            reply(token, [message(CATALOG.notice_answer(text, now().astimezone(TAIPEI).date())['text'])])
        return
    eid = event.get('webhookEventId')
    if not eid:
        raise ValueError('Missing webhook event id')
    ref = collection('events').document(hashlib.sha256(eid.encode()).hexdigest())
    day = now().astimezone(TAIPEI)
    messages = plan_event(database().transaction(), ref,
                          collection('sessions').document(uid), uid, text, event, (stats_ref(day), day))
    if messages:
        if not token:
            ref.update({'done':True,'messages':[], 'delivery':'failed_missing_reply_token'})
            logging.error('helpdesk_reply_missing_token')
            return
        try:
            reply(token, messages)
        except HTTPError as exc:
            if exc.code != 400:
                raise  # auth, throttling and service failures remain visible/retryable
            # Bad/expired/used reply tokens and malformed payloads cannot be fixed by redelivery.
            # Record failure, not successful delivery; never log message bodies or credentials.
            ref.update({'done':True,'messages':[], 'delivery':'failed_http_400'})
            logging.error('helpdesk_reply_rejected status=400')
            return
        ref.update({'done':True,'messages':[], 'delivery':'sent'})

def linebot(request):
    if request.method == 'GET':
        return 'OK', 200
    if request.method != 'POST':
        return 'Method not allowed', 405
    secret = os.getenv('LINE_CHANNEL_SECRET')
    if not secret or not os.getenv('LINE_CHANNEL_ACCESS_TOKEN'):
        return 'Configuration required', 503
    raw = request.get_data()
    signature = request.headers.get('X-Line-Signature','')
    expected = base64.b64encode(hmac.new(secret.encode(),raw,hashlib.sha256).digest()).decode()
    if not hmac.compare_digest(signature,expected):
        return 'Invalid signature', 400
    try:
        payload = json.loads(raw)
        if not isinstance(payload.get('events'), list):
            return 'Invalid payload', 400
    except (ValueError, AttributeError):
        return 'Invalid payload', 400
    failed = False
    for event in payload['events']:
        try:
            process_event(event)
        except Exception as exc:
            # Never log the raw webhook, question, token, user ID or response body.
            logging.error('helpdesk_event_failed type=%s', type(exc).__name__)
            failed = True
    return ('Retry later', 503) if failed else ('OK', 200)
