"""Pure routing, no I/O.

Safety first: emergency words are checked on every text message (substring, not whole-question),
even while a case waits for staff. Unknown questions get up to three related approved questions
as buttons; the HTTP layer may automatically open a staff case when nothing relevant is found.

Normalization, triage regexes and the related-question scorer are ported from the clinic website's
assistant (https://lhpedclinic.com.tw/clinic-assistant/search.js, v1 2026-09-24) so the LINE bot and
the website triage the same text the same way. build_faq.py --search-js checks they still match.
Since 2.10 (2026-10-08) every search.js routing step is ported, including dates, holidays, stock and COVID.
No negation handling on purpose (director 2026-10-03): 「沒有呼吸困難」 still gets the 119 reply, same as the website.
"""
import math
import re
import unicodedata
from datetime import date, timedelta

# ── exact-match key (whole question, ignore spaces and common punctuation) ──
def norm(text):
    return re.sub(r'[\s？?！!。．，,]+', '', unicodedata.normalize('NFKC', text)).lower()

# ── website normalize(): full/half width, synonyms, keep letters and digits only ──
SYNONYMS = [
    (r'臺', '台'), (r'星期|禮拜', '週'), (r'週天', '週日'), (r'預防針', '疫苗'),
    (r'小朋友|小孩子|小孩|孩童|兒童|小兒', '孩子'), (r'醫生', '醫師'),
    # 台語／口語問法（院長 2026-11-30 核可；與 search.js SYNONYMS 逐字相同）
    (r'掛號愛按怎', '怎麼預約'), (r'按怎|安怎', '怎麼'), (r'愛?偌濟錢|愛偌濟|幾箍(?:錢|銀)?|外濟錢', '多少錢'),
    (r'足貴|傷貴|真貴|蓋貴', '太貴'), (r'佇(?:佗位|叨位|哪)', '在哪裡'), (r'囡仔|囝仔|細漢仔', '孩子'), (r'紅?嬰仔', '寶寶'),
    (r'今仔日有看無|有開無', '今天有看診嗎'), (r'咧燒', '發燒'), (r'咧嗽', '咳嗽'),
    # 異體寫法（2026-12-07e；與 search.js 逐字相同）
    (r'汗疱疹|汗泡疹', '汗皰疹'),
    # 麻腮風＝MMR（與 search.js 逐字相同）
    (r'麻腮風|麻風腮', 'mmr'),
]
def normalize(text):
    t = unicodedata.normalize('NFKC', str(text or '')).lower()
    for pattern, to in SYNONYMS:
        t = re.sub(pattern, to, t)
    return ''.join(ch for ch in t if unicodedata.category(ch)[0] in 'LN')

# ── website triage regexes, verbatim (matched against normalize()d text) ──
URGENT_SRC = r'呼吸困難|呼吸急促|呼吸很喘|很喘|喘不過氣|一陣一陣大哭|陣發性哭鬧|果醬便|果醬樣血便|果醬(?:色|狀|樣|般|一樣)?的?(?:血|黏液|大便|便便|便(?!利|宜|當))|(?:大便|便便|血便|糞便|排便).{0,6}果醬|綠色嘔吐|吐綠色|膽汁|呼吸很快|呼吸變快|胸口凹陷|胸凹|肋骨凹陷|鼻翼搧動|呻吟|呼吸暫停|嘴唇發紫|嘴唇發黑|臉色發白|臉色發青|發紺|叫不醒|意識不清|意識改變|昏迷|昏倒|抽搐|痙攣|抽筋不停|發燒.{0,8}抽筋|抽筋.{0,8}發燒|眼睛上吊|持續嘔吐|一直吐|脫水|尿不出來|大量出血|血流不止|好喘|超喘|喘得很厲害|喘到|呼吸好快|呼吸太快|呼吸很急|說不出話|說話說不完整|嘴唇.{0,3}紫|嘴唇.{0,3}黑|臉色.{0,3}(?:紫|灰|青)|(?:肋骨|鎖骨|胸口|胸骨).{0,4}凹|臉色蒼白.{0,8}(?:哭|吐)|(?:哭|吐).{0,8}臉色蒼白|吐.{0,3}黃綠|黃綠色.{0,3}吐|呼吸.{0,3}停|停止呼吸|肚子.{0,4}一縮一縮|一縮一縮.{0,8}呼吸|呼吸.{0,4}用力|用力.{0,2}呼吸|呼吸.{0,3}費力|點頭呼吸|小時.{0,4}(?:沒|無)尿|沒有尿(?!布)|(?:3個月以下|三個月以下|未滿3個月|未滿三個月|[123一二三兩]個月大|新生兒|出生.{0,3}[天週]).{0,12}發燒|自殺|想死|不想活|輕生|傷害自己|自殘|自傷|割腕|cantbreathe|cannotbreathe|notbreathing|troublebreathing|difficultybreathing|strugglingtobreathe|bluelips|turningblue|unconscious|unresponsive|wontwakeup|seizure|convulsion|isfitting|havingafit|bleedingheavily|wontstopbleeding|suicide|killmyself|wanttodie|hurtmyself|(?:newborn|[123](?:month|mo)s?old).{0,20}(?:fever|temperature)|息ができない|呼吸が苦しい|息が苦しい|唇が紫|意識がない|意識がおかしい|反応がない|起きない|けいれん|ひきつけ|出血が止まらない|死にたい|自分を傷つけ|(?:新生児|生後[123一二三]か?ヶ?月).{0,12}(?:熱|発熱)'
SOON_SRC = r'高燒持續|高燒不退|燒不退|退燒後.{0,6}(?:活力|精神)|活力.{0,4}變差|精神.{0,4}變差|吃喝.{0,6}減少|喝.{0,4}(?:很少|變少)|尿量.{0,6}減少|尿.{0,2}變少|嗜睡|肌躍|心跳加快'
SELFHARM_SRC = r'自殺|想死|不想活|輕生|傷害自己|自殘|自傷|割腕|suicide|killmyself|wanttodie|hurtmyself|死にたい|自分を傷つけ'
URGENT = re.compile(URGENT_SRC)
SELFHARM = re.compile(SELFHARM_SRC)
SOON = re.compile(SOON_SRC)

def triage(text):
    """'urgent' / 'soon' / None, same rules as the website assistant."""
    q = normalize(text)
    if URGENT.search(q):
        return 'urgent'
    if SOON.search(q):
        return 'soon'
    return None

HANDOFF_WORDS = {norm(x) for x in ['專人服務', '轉人工', '人工客服', '找真人', '請專人回答', '請專人協助']}
RESUME_WORDS = {norm(x) for x in ['結束專人服務', '恢復小幫手', '回到小幫手']}

# ── 外語（院長 2026-12-12 核可：internal/三系統外語介面_三語對照稿_20261212.md §1）── LINE only
# 語言只看「這則訊息」，不記使用者偏好；文字放 faq.json 的 replies_intl（來源 replies_intl.json）。
INTL_HANDOFF = {norm(k): v for k, v in {'staff': 'en', 'human': 'en', 'talk to a person': 'en', 'real person': 'en',
                                        'スタッフ': 'ja', '担当者': 'ja', '人と話したい': 'ja'}.items()}
INTL_RESUME = {norm(k): v for k, v in {'end staff': 'en', 'back to assistant': 'en', 'スタッフ終了': 'ja'}.items()}
HANDOFF_WORDS |= set(INTL_HANDOFF)
RESUME_WORDS |= set(INTL_RESUME)
# 句子裡帶「找真人」的說法也轉專人（例 Can I talk to a person?）；只在判為英日文時用
INTL_HANDOFF_PHRASE = re.compile(r'(?:talk|speak|chat)(?:with|to)(?:a|areal|some)?(?:person|human|staff|someone|nurse)|realperson|humanstaff|担当者|人と話した|スタッフと話')
KANA = re.compile('[\u3041-\u3096\u30a1-\u30fa]')   # 平假名／片假名字母，不含中文也用的「・」「ー」
HAN = re.compile('[\u4e00-\u9fff]')
INTL_TALK = {
    'en': (re.compile(r'(?:thanks?|thank you|thx|ty)(?: so much| a lot)?[.!]*', re.I),
           re.compile(r'(?:hi|hello|hey|good (?:morning|afternoon|evening))[.!]*', re.I)),
    'ja': (re.compile(r'(?:ありがとう(?:ございます|ございました)?|どうも)[。！!]*'),
           re.compile(r'(?:こんにちは|こんばんは|おはようございます|はじめまして)[。！!]*')),
}
INTL_FEE = {'en': re.compile(r'how much|price|cost|\bfees?\b|charge|\bpay\b|payment|insurance cover', re.I),
            'ja': re.compile(r'いくら|料金|費用|値段|支払|お金')}
INTL_INFO = {'en': re.compile(r'address|where|location|directions|\bmap\b|hours|\bopen|closed|what time|phone|contact', re.I),
             'ja': re.compile(r'住所|場所|どこ|地図|行き方|診療時間|何時|開いて|やって|電話|連絡')}
INTL_ACTION = {'en': re.compile(r'\bbook|appointment|reserv|cancel|reschedul|queue|waiting|my number', re.I),
               'ja': re.compile(r'予約|キャンセル|変更|順番|待ち時間|番号')}

def detect_lang(text):
    """'ja' / 'en' / 'zh' for this one message (院長 2026-12-12 §1-1)."""
    t = str(text or '')
    if KANA.search(t):
        return 'ja'
    if HAN.search(t):
        return 'zh'   # 中英混寫（「我要看 Dr. Tsai」）照中文
    stripped = norm(t)
    if stripped in INTL_HANDOFF or stripped in INTL_RESUME:
        return INTL_HANDOFF.get(stripped) or INTL_RESUME.get(stripped)
    if any(rx.fullmatch(t.strip()) for rx in INTL_TALK['en']):
        return 'en'
    words = re.findall(r'[A-Za-z]+', t)
    letters = sum(len(w) for w in words)
    visible = len(re.sub(r'\s', '', t))
    return 'en' if len(words) >= 3 and letters * 2 >= visible else 'zh'

def intl_hours(schedule, lang, r):
    """班表 → 'Mon–Fri 08:00–12:00, …; Sat …'；同樣時段的相鄰星期合併。"""
    weekly = (schedule or {}).get('weekly') or {}
    order = [1, 2, 3, 4, 5, 6, 0]
    spans = {}
    for w in order:
        by = {}
        for s in weekly.get(str(w), []):
            lo, hi = by.get(s['session'], (s['start'], s['end']))
            by[s['session']] = (min(lo, s['start']), max(hi, s['end']))
        spans[w] = r['span_sep'].join(f'{a}–{b}' for a, b in sorted(by.values()))
    groups = []
    for w in order:
        if not spans[w]:
            continue
        if groups and groups[-1][2] == spans[w] and order.index(groups[-1][1]) + 1 == order.index(w):
            groups[-1][1] = w
        else:
            groups.append([w, w, spans[w]])
    days = r['days']
    return r['day_sep'].join((days[a] if a == b else days[a] + r['day_range'] + days[b]) + ' ' + span
                             for a, b, span in groups)

def intl_card(catalog, lang):
    """外語「診所資訊」卡（§1-5）：名稱、說明、地址、門診時間（班表產生）＋三個按鈕。"""
    r = catalog.replies_intl[lang]
    hours = intl_hours(catalog.schedule, lang, r)
    def text(t, **kw):
        return dict({'type': 'text', 'text': t, 'wrap': True, 'size': 'sm', 'color': '#3E3A39'}, **kw)
    def button(label, uri):
        return {'type': 'button', 'style': 'link', 'height': 'sm', 'color': '#587449',
                'action': {'type': 'uri', 'label': label, 'uri': uri}}
    labels = r['card_buttons']
    return {'type': 'flex', 'altText': r['card_title'], 'contents': {
        'type': 'bubble',
        'body': {'type': 'box', 'layout': 'vertical', 'spacing': 'md', 'contents': [
            text(r['card_title'], weight='bold', size='lg', color='#587449'),
            text(r['card_body']), text(r['card_address']), text(hours), text(r['hours_note'], size='xs', color='#6B7280')]},
        'footer': {'type': 'box', 'layout': 'vertical', 'spacing': 'sm', 'contents': [
            button(labels[0], 'https://maps.app.goo.gl/i2yaH7yPD2jLymzP8'),
            button(labels[1], 'tel:+88662516086'),
            button(labels[2], r['card_page'])]}}}

def intl_soon(catalog, lang):
    r = catalog.replies_intl[lang]
    return '\n\n'.join([r['soon_head'], r['soon_hours'].format(hours=intl_hours(catalog.schedule, lang, r)), r['soon_tail']])

def decide_intl(text, lang, catalog, today):
    """英日文訊息（急症、轉專人已在 decide() 先處理）：寒暄 → 費用 → 外語題完全相符 → 診所資訊卡
    → 同語言相關題 → 預約／號次 → 找不到。中文題不推給外語使用者。"""
    r = catalog.replies_intl[lang]
    t = text.strip()
    thanks, greet = INTL_TALK[lang]
    if thanks.fullmatch(t):
        return 'answer', {'type': 'text', 'text': r['thanks']}
    if greet.fullmatch(t):
        return 'answer', {'type': 'text', 'text': r['greet']}
    if INTL_FEE[lang].search(t):
        return 'answer', {'type': 'text', 'text': r['fee']}
    item = catalog.lookup(text, today)
    if item and detect_lang(item['title']) == lang:
        return 'answer', {'type': 'text', 'text': item['answer']}
    if INTL_INFO[lang].search(t):
        return 'answer', intl_card(catalog, lang)
    hits = [h for h in catalog.related(text, today, limit=6) if detect_lang(h['title']) == lang][:3]
    if hits:
        return 'suggest', {'lang': lang, 'items': hits}
    if INTL_ACTION[lang].search(t):
        return 'answer', {'type': 'text', 'text': r['action']}
    return 'unknown', lang
NONTEXT = '[民眾傳送非文字訊息，請於官方帳號查看]'

# Small talk is never "unanswerable": it must not open a staff case (matched on normalize()d text).
_THANKS = r'謝謝|多謝|感謝|感恩|謝啦|謝囉|謝了|thanks|thankyou|thx|3q|辛苦了'
_GREET = r'你好|您好|哈囉|嗨|hi|hello|早安|午安|晚安|請問|在嗎|有人嗎|醫師好|護理師好'
_ACK = r'好的|好喔|好哦|好|ok|okay|收到|了解|瞭解|知道了|嗯|喔|哦|噢|讚|沒問題|是的|對|恩'
_FILL = r'[啊呀喔哦唷耶啦囉嗎呢了的]*'
THANKS = re.compile(rf'(?:(?:{_ACK}|{_GREET}){_FILL})*(?:{_THANKS}){_FILL}(?:(?:{_THANKS}|{_ACK}|您|你|醫師|護理師){_FILL})*')
GREET = re.compile(rf'(?:(?:{_GREET}){_FILL})+')
ACK = re.compile(rf'(?:(?:{_ACK}){_FILL})+')

def small_talk(text):
    """'thanks' / 'greet' / 'pick' / 'ack' (no reply) / None."""
    q = normalize(text)
    if q.isdigit() and len(q) <= 2:
        return 'pick'  # typed "1" after a numbered suggestion list
    if not q:
        return 'ack'   # emoji-only; meaningful single characters must continue routing
    for kind, rx in (('thanks', THANKS), ('greet', GREET), ('ack', ACK)):
        if rx.fullmatch(q):
            return kind
    if re.fullmatch(r'(?:謝謝|感謝)(?:你們|您們|您|你)(?:的)?(?:協助|幫忙|回覆)', q):
        return 'thanks'
    return None

# ── website search(): bigram scorer with title / page / BM25-saturated answer ──
FILLER = re.compile(r'請問|多少|可以|可不可以|能不能|什麼|怎麼|要不要|需要|是不是|會不會|有沒有|一定|還是|如果|你們|立欣診所|[嗎呢啊吧喔嗯的了]')
TOPIC = [
    (r'長不高|太矮|矮小|身高不夠', '身高'), (r'什麼時候|什麼情況|哪些情況|哪種情況|何時', '何時'),
    (r'看醫師|給醫師看|就診', '就醫'), (r'(?:掛|送|看|去|跑)急診', '急診'),
    (r'差在哪裡?|差別在哪裡?|差別|差異|有什麼不同|有何不同|哪裡不同|有什麼不一樣|不一樣', '差異'), (r'針劑', '打針'),
    # parent phrasing -> FAQ wording (search only, never changes reply text)
    (r'有沒有用|有用嗎|有沒有效果?|有效嗎|有效果嗎', '效果'),
    (r'(?:晚上|夜裡|夜間|睡覺|睡前)(?:一直)?咳', '半夜咳'),
    (r'咳嗽(?:很久|好久|不停|不止|都不好|不會好|不好)', '咳嗽久咳'), (r'咳(?:很久|好久|不停|不止|都不好|不會好|不好)|一直咳', '久咳'),
    (r'(?:要|需要)帶(?:健保卡|證件|哪些東西|哪些)', '要帶'),
    (r'(?:打完|打針後|接種後|打疫苗後)(?:疫苗)?(?:發燒|紅腫|腫起來|腫|痛|不舒服)', '疫苗打完注射部位紅腫'),
    (r'(?:感冒|生病|發燒|咳嗽|流鼻水)(?:可以|能|可不可以)?(?:打|接種)(?:疫苗|預防針)?', '不適合延後接種'),
    (r'同時打|同時接種|同一天打|同一天接種|一起打|一起接種', '一起打'),
    (r'打(?:兩|2|二)劑', '打幾劑'),
    (r'(?:試用|試喝)(?:的)?奶粉|奶粉(?:的)?(?:試用|試喝)', '配方奶試用罐'),
    (r'腸病毒疫苗', '腸病毒71型疫苗'),
    (r'子宮頸癌疫苗|子宮頸疫苗|人類乳突病毒疫苗', 'hpv疫苗'),
    (r'流腦', '腦膜炎雙球菌'),
    (r'鼻涕(?:變)?黃(?:綠)?(?:色)?|綠鼻涕', '黃鼻涕'),
    (r'黃鼻涕(?:會)?自己(?:會)?好', '黃鼻涕抗生素才會好'),
    (r'感冒還是過敏|過敏還是感冒', '分辨感冒和過敏性鼻炎'),
    (r'咳(?:嗽)?(?:了)?好幾天', '咳嗽多久沒好'),
    (r'(?i:(?:欣流|萬剋喘|萬克喘|孟魯司特|montelukast)\S{0,4}?(?:長期|一直|每天|天天)(?:吃|用|使用|服用)|(?:長期|一直|每天|天天)(?:吃|用|使用|服用)\S{0,2}?(?:欣流|萬剋喘|萬克喘|孟魯司特|montelukast))', '欣流每天吃來保養'),
    (r'(?i:(?:欣流|萬剋喘|萬克喘|孟魯司特|montelukast)\S{0,6}?(?:幻覺|幻聽|幻視|夢遊|惡夢|噩夢|做夢|作夢|睡不好|失眠|抽動|注意力|情緒|易怒|脾氣|焦慮|憂鬱|自殺|行為改變)|(?:幻覺|幻聽|幻視|夢遊|惡夢|噩夢|做夢|作夢|睡不好|失眠|抽動|注意力|情緒|易怒|脾氣|焦慮|憂鬱|自殺|行為改變)\S{0,6}?(?:欣流|萬剋喘|萬克喘|孟魯司特|montelukast))', '欣流副作用'),
    (r'(?:萬剋喘|萬克喘)(?!\S{0,3}欣流)', '欣流'),
    (r'(?i:(?:瘦瘦針|減肥針|減重打針|減重針劑?|猛健樂|週纖達|glp-?1)\S{0,8}?(?:復胖|胖回來|變胖|又胖)|停(?:藥|針|打)\S{0,4}?(?:復胖|胖回來|變胖|又胖))', '減重會不會復胖'),
    (r'(?i:(?:瘦瘦針|減肥針|減重打針|減重針劑?|猛健樂|週纖達|glp-?1)\S{0,6}?(?:視力|看不清楚?|視線|失明|眼睛|視神經)|(?:視力|看不清楚?|失明|眼睛|視神經)\S{0,6}?(?:瘦瘦針|減肥針|減重打針|減重針劑?|猛健樂|週纖達|glp-?1))', '減重打針可能影響視力'),
    (r'(?:瘦瘦針|減肥針|減重打針|減重針劑?|猛健樂|週纖達)(?:要|需要|可以|能|該|會)?(?:不要)?(?:停藥|停針|停掉|停打|停(?=嗎|呢|$))(?!\S{0,4}胖)', '減重打針正在用藥要停'),
    (r'瘦瘦針|減肥針|減重針(?!劑)|猛健樂', 'glp1減重針劑'),
    (r'擦類固醇(?!藥膏)', '類固醇藥膏'),
    (r'吃雞蛋', '吃蛋'),
    (r'講話', '說話'),
    (r'太胖|過胖|很胖|體重太重|體重過重|過重', '肥胖'),
    (r'怎麼吃(?:才)?不(?:會)?(?:變)?胖|吃不胖', '怎麼吃'),
    (r'尿尿會痛|尿尿痛|尿尿刺痛|小便會痛|小便痛|解尿痛', '泌尿道感染'),
    (r'帶什麼藥|帶哪些藥|要帶藥|帶藥', '備用藥'),
    (r'回學校|去學校|上課|回幼兒園|去幼兒園|上幼兒園|回托嬰中心|去托嬰中心|回托嬰|去托嬰|上學', '上學'),
    (r'(?:要)?隔離(?:多久|幾天)?', '傳染多久'),
    (r'院長是誰|醫師是誰|有幾位醫師', '有哪些醫師'),
    (r'被(?:貓狗|狗狗|貓咪|狗|貓)(?=咬|抓)', '被貓狗'),
    (r'帶(?:狗狗|狗|貓咪|貓|毛小孩)', '帶寵物'),
    (r'linepay|街口支付|街口|applepay|悠遊付|電子支付', '行動支付'),
    (r'艾沛兒|abrysvo', '孕婦rsv疫苗'),
    (r'欣剋融|arexvy', '長輩rsv疫苗'),
    (r'(?:別家|別間|外面|外院|他院|其他(?:的)?(?:醫院|診所)|大醫院|急診)(?=縫|開刀|手術)', '別的醫院'),
    (r'醫學美容|美容手術|美容整形|美容', '醫美'),
    (r'(?:在|來|到)(?:這裡|這邊)(?=拆)', '到'),
]
def search_key(text):
    t = normalize(text)
    for pattern, to in TOPIC:
        t = re.sub(pattern, to, t)
    return FILLER.sub('', t)

def grams(s):
    return [s[i:i + 2] for i in range(len(s) - 1)]

def is_valid(item, today):
    return not item.get('valid_until') or date.fromisoformat(item['valid_until']) >= today

class Searcher:
    def __init__(self, rows):
        """rows: dicts with title, page, kb_answer (the website text the site indexes), core."""
        self.docs = []
        for r in rows:
            a = search_key(r['kb_answer'])
            tf = {}
            for g in grams(a):
                tf[g] = tf.get(g, 0) + 1
            t = search_key(r['title'])
            self.docs.append({'row': r, 'title': set(grams(t)), 'page': set(grams(search_key(r.get('page', '')))),
                              'tf': tf, 'len': len(a), 'text': t + '|' + a})
        n = len(self.docs)
        self.n = n
        self.avg = sum(d['len'] for d in self.docs) / n if n else 1
        self.df = {}
        for d in self.docs:
            for g in d['title'] | d['page'] | set(d['tf']):
                self.df[g] = self.df.get(g, 0) + 1
        self.unseen = 0.5 * math.log(1 + (n + 0.5) / 0.5)

    def idf(self, g):
        df = self.df.get(g, 0)
        return math.log(1 + (self.n - df + 0.5) / (df + 0.5))

    def search(self, question, today, limit=5, strict=False):
        all_g = list(dict.fromkeys(grams(search_key(question))))
        qg = [g for g in all_g if g in self.df]
        if not qg:
            return []
        total = sum(self.idf(g) for g in qg) + (len(all_g) - len(qg)) * self.unseen
        scored, phrase_hits = [], []
        phrase = '' if strict else search_key(question)
        for d in self.docs:
            if not is_valid(d['row'], today):
                continue
            s = in_title = anywhere = 0.0
            title_hits = 0
            for g in qg:
                w, tf = self.idf(g), d['tf'].get(g, 0)
                t, p = g in d['title'], g in d['page']
                a = (tf * 2.2) / (tf + 1.2 * (0.25 + 0.75 * d['len'] / self.avg)) if tf else 0
                s += w * (2.5 * t + 0.5 * p + 0.6 * a)
                if t:
                    in_title += w
                    title_hits += 1
                if t or tf:
                    anywhere += w
            bonus = 0.05 if d['row'].get('core') else 0
            if len(phrase) >= 4 and phrase in d['text']:
                phrase_hits.append((s / total + bonus, d['row']))
            title_cov, cov = in_title / total, anywhere / total
            if title_cov < 0.3 and not (cov >= 0.75 and title_cov >= 0.15):
                continue
            if len(qg) >= 3 and title_hits < 2:
                continue
            if strict and title_cov < 0.45:
                continue
            scored.append((s / total + bonus, d['row']))
        if not scored:
            scored = phrase_hits
        scored.sort(key=lambda x: -x[0])
        top = scored[0][0] if scored else 0
        return [row for score, row in scored if score >= top * 0.55][:limit]

# ── self-pay prices (director 2026-10-05): same rules and gates as the website's search.js priceRule() ──
PRICE_ASK = re.compile(r'多少|錢|費|價|付|幾元|幾塊')
FREE_ASK = re.compile(r'免費|要錢嗎|要收費嗎')

class PriceMatcher:
    def __init__(self, prices):
        self.no_data = (prices or {}).get('no_data', '')
        self.rules = [dict(r, res=[re.compile(x) for x in r['all']], no=re.compile(r['not']) if r.get('not') else None)
                      for r in (prices or {}).get('rules', [])]

    def match(self, text):
        """First rule whose `all` patterns all match and `not` doesn't; None hands over to the rest of routing."""
        q = normalize(text)
        if '公費' in q or not PRICE_ASK.search(re.sub(r'[公自]費', '', q)):
            return None
        rule = next((r for r in self.rules if all(rx.search(q) for rx in r['res']) and not (r['no'] and r['no'].search(q))), None)
        if not rule or (FREE_ASK.search(q) and rule['kind'] in ('vaccine', 'ask')):
            return None
        return rule

    def flu_stock(self, text):
        """search.js fluStockRule (3-1b): self-pay flu brand + stock words, no price word needed."""
        q = normalize(text)
        if '公費' in q or not NASAL_STOCK.search(q):
            return None
        if not FLU_BRAND.search(q) and not (FLU_VENDOR.search(q) and '流感' in q):
            return None
        return next((r for r in self.rules if r['kind'] == 'vaccine' and FLU_STOCK_IDS.match(r['id'])
                     and all(rx.search(q) for rx in r['res']) and not (r['no'] and r['no'].search(q))), None)

# ── website front routing (search.js 3-0 / 4 / 5-0 / 5 / 5-0a / 6-0), regexes verbatim; build_faq.py --search-js checks parity ──
ROUTE_SRC = {
    'PRICE': r'費用|價格|多少錢|價錢|折扣|收費|價位|要錢嗎|免費嗎|自費多少|掛號費|部分負擔|費多少',
    'PUBLIC_FLU': r'公費.{0,12}(?:流感|疫苗|打)|(?:流感|疫苗).{0,12}公費',
    'BRAND_ASK': r'品牌|牌子|廠牌|哪一?牌|哪[一個]?家|什麼疫苗|哪一?支|指定|選牌|挑|預約|預購|預定|預訂|保留|留(?:一|給|著)',
    'PUBLIC_BRAND': r'公費.{0,8}(?:品牌|牌子|廠牌|哪一?牌)',
    'VAX_CUTOFF': r'(?:疫苗|打針|接種|施打).{0,8}(?:最晚|最後|截止|停止|到幾點|幾點前|幾點以前|幾點後|幾點以後|幾點為止)|(?:最晚|最後|截止|停止|幾點).{0,8}(?:疫苗|打針|接種|施打)',
    'ROTA_AGE': r'^(?=.*輪狀)(?=.*(?:疫苗|接種|打(?!點滴)))(?!.*(?:幾點|今天|明天|後天|週[一二三四五六日末]|星期|禮拜|發燒|腹瀉|拉肚子|血便|哭鬧|嘔吐|吐|副作用)).*(?:最晚|最遲|截止|幾個月|月齡|年齡|幾週|多大|來不及|超過.{0,6}(?:月|週|歲|時間)|個月.{0,6}(?:怎麼算|如何算|計算|還能|還可以|可以打|能打|能不能|以?內|以?前|打完|當天))',
    'FLU_DOCS': r'流感.{0,12}(?:帶什麼|要帶|攜帶|帶哪些|準備什麼|什麼證件|證件)|(?:帶什麼|要帶|攜帶|帶哪些|準備什麼|什麼證件|證件).{0,12}流感',
    'STUDENT': r'學生|國小|國中|高中|高職|小學|補接種',
    'DOSE': r'吃什麼藥|要吃藥嗎|^(?=[\s\S]*藥)[\s\S]*吃多少|^(?![\s\S]*(?:熱量|大卡|卡路里|蛋白質|堅果|花生|腰果|杏仁|開心果|水果|零食))[\s\S]*吃多少|劑量|幾cc|幾毫升|幾ml|幫.{0,4}(?:看|判讀)報告|我的報告|報告.{0,6}正常嗎|數值.{0,4}正常嗎',
    'SUITABLE': r'(?:我|孩子|我家|兒子|女兒|寶寶|老大|老二|他|她).{0,10}(?:氣喘|過敏|免疫|吃藥|用藥|吃過|感冒|發燒|咳嗽|生病|早產|蠶豆|癲癇|心臟|懷孕|抗生素|克流感|流感藥|剛打|打過).{0,12}(?:可以|能不能|可不可以|能|適合).{0,6}(?:打|接種)',
    'QUOTA': r'額滿|滿了|約滿|約不到|沒名額|沒有名額|加號|加掛|還有名額|有沒有名額|還有位子|電話.{0,4}(?:預約|掛號|約)|打電話.{0,6}(?:約|掛)',
    'ACTION': r'(?:幫我|替我|幫忙|可以幫).{0,6}(?:預約|掛號|取消|改期|改時間|查)|我的.{0,4}(?:預約|號碼|號次|未到)|排第幾|還要等多久|還要等幾|還有名額|還有位子|有沒有名額|可以插號|提前看',
    'FEE': r'掛號費|部分負擔|收費標準|收費表|看診.{0,4}(?:多少錢|費用|要錢|收多少)|看(?:一次|病|醫師|醫生).{0,4}(?:多少錢|費用|收多少)|押單|(?:沒帶|忘記帶|忘了帶|未帶).{0,3}健保卡|健保卡.{0,4}(?:沒帶|忘記|忘了)|診斷書|慢性處方|慢箋|福保|自費看診|自費掛號',
    'PUBLIC_VAX': r'公費.{0,10}(?:疫苗|流感|接種|打針)|(?:疫苗|流感).{0,10}公費',
    'SELF_VAX': r'自費.{0,10}(?:疫苗|流感|接種|打針)|(?:疫苗|流感).{0,10}自費',
    'CHECKUP': r'成人健檢|公費健檢|成人預防保健|成人.{0,4}健康檢查',
    'COPAY': r'(?:藥|怎麼算|計算|級距|上限|最多|慢箋|慢性處方|連續處方|醫院|醫學中心|免|小孩|孩子|兒童|幾歲|為什麼).{0,12}部分負擔|部分負擔.{0,12}(?:藥|怎麼算|計算|級距|上限|最多|慢箋|慢性處方|連續處方|醫院|醫學中心|免|小孩|孩子|兒童|幾歲|為什麼)',
    'CHILD': r'兒童|小孩|孩子|寶寶|嬰兒|幼兒|小朋友',
    'MONEY': r'多少|錢|費|免費|收費|付',
    # 鼻噴（能伏鼻）本季已售完（院長 2026-10-17; search.js 3-1a）：下一季到貨時移除這兩條與 PIN_NASAL_SOLDOUT
    'NASAL': r'鼻噴|噴鼻|能伏鼻|flumist',
    'NASAL_STOCK': r'現貨|庫存|有貨|沒貨|缺貨|剩幾|到貨|打得到|還有嗎|還有沒有|還有貨|售完|賣完|賣光|沒有了|補貨|進貨',
    # 自費流感針劑還有沒有貨（院長 2026-12-01; search.js 3-1b）：品名＋NASAL_STOCK → 回該品項價目句（含庫存狀態）
    'FLU_BRAND': r'伏流感|fluarix|輔流威護|flucelvax|菲流達|vaxigrip|輔流禦|fluad',
    'FLU_VENDOR': r'東洋|gsk|葛蘭素|賽諾菲|sanofi',
    # search.js 7–10 (ported 2026-10-08o): cross-session registration, late, stock, COVID, dates, holidays, hours, contact
    'LATE': r'遲到|沒趕上|來不及|趕不上',
    'CROSS': r'預掛|掛.{0,4}(?:下午|晚上|晚診|午診|早診|明天|明早|下一診)|(?:早上|下午|晚上|晚診|午診|早診|明天|明早)的號|跨診|當診次',
    'STOCK': r'現貨|庫存|有貨|剩幾|到貨了嗎|打得到嗎|還有疫苗嗎',
    'COVID': r'新冠疫苗|covid19疫苗|covid疫苗|左流右新|莫德納|輝瑞|諾瓦瓦克斯',
    'HOLIDAY': r'颱風|連假|國定假日|過年|春節|除夕|清明|端午|中秋|元旦|跨年',
    'SCHED_WORDS': r'看診|門診|有診|開診|休診|休息|有開|開嗎|有沒有開|營業|上班|幾點|醫師在|看嗎|有看|掛號|時間|放假|休假',
    'HOURS_TOPIC': r'門診時間|看診時間|營業時間|幾點開|幾點到|幾點看|幾點結束|夜診|晚診|早診|午診|班表|排班|哪天看診|哪幾天',
    'QUEUE': r'看診進度|叫號|輪到|到幾號|看到幾號|現在幾號',
    'ADDRESS': r'地址|(?:^|[^差別同處題])在哪裡?$|位置|怎麼去|怎麼走|交通|導航|停車',
    'PHONE': r'電話|打電話|聯絡|聯繫',
    # search.js 6-1（院長 2026-11-30）：「我再想想」「太貴」→ 固定句＋相關題目，先於一般費用
    'HESITATE': r'^(?:好的?|嗯|那|ok|喔|了解)?(?:我們?)?(?:先)?(?:再想想|想一想|想想看|再想一下|考慮一下|再考慮(?:一下|看看)?|考慮看看|回去(?:再)?(?:想想|想一下|討論|考慮)|(?:跟|和)(?:家人|老公|老婆|先生|太太)討論(?:一下|看看)?|晚點再說|先不用了?)(?:看看|好了|一下)?(?:謝謝)?$',
    'PRICEY': r'太貴|好貴|很貴|有點貴|可以便宜|便宜一?點|算便宜|打折|有沒有折扣|有折扣|降價',
}
PRICE, PUBLIC_FLU, BRAND_ASK, PUBLIC_BRAND, VAX_CUTOFF, FLU_DOCS, STUDENT, DOSE, SUITABLE, QUOTA, ACTION, FEE, PUBLIC_VAX, SELF_VAX, CHECKUP, CHILD, MONEY = (re.compile(ROUTE_SRC[n]) for n in ['PRICE', 'PUBLIC_FLU', 'BRAND_ASK', 'PUBLIC_BRAND', 'VAX_CUTOFF', 'FLU_DOCS', 'STUDENT', 'DOSE', 'SUITABLE', 'QUOTA', 'ACTION', 'FEE', 'PUBLIC_VAX', 'SELF_VAX', 'CHECKUP', 'CHILD', 'MONEY'])
COPAY = re.compile(ROUTE_SRC['COPAY'])
NASAL, NASAL_STOCK, FLU_BRAND, FLU_VENDOR = (re.compile(ROUTE_SRC[n]) for n in ['NASAL', 'NASAL_STOCK', 'FLU_BRAND', 'FLU_VENDOR'])
FLU_STOCK_IDS = re.compile(r'^F(?:0\d|LU_VAX)$')
LATE, CROSS, STOCK, COVID, HOLIDAY, SCHED_WORDS, HOURS_TOPIC, QUEUE, ADDRESS, PHONE = (re.compile(ROUTE_SRC[n]) for n in ['LATE', 'CROSS', 'STOCK', 'COVID', 'HOLIDAY', 'SCHED_WORDS', 'HOURS_TOPIC', 'QUEUE', 'ADDRESS', 'PHONE'])
ROTA_AGE = re.compile(ROUTE_SRC['ROTA_AGE'])
HESITATE, PRICEY = (re.compile(ROUTE_SRC[n]) for n in ['HESITATE', 'PRICEY'])
# search.js 7 clarify buttons (verbatim)
LATE_BUTTONS = ['預約遲到怎麼辦', '現場號過號怎麼辦']
REGISTER_BUTTONS = ['網路預約怎麼約', '現場掛號幾點開始']

# ── website parseDate(): one date (YYYY-MM-DD) from the question, Taiwan time; None when there is no date word ──
DAY = ['日', '一', '二', '三', '四', '五', '六']
def _weekday(d):   # Sunday = 0, like JS getUTCDay()
    return (d.weekday() + 1) % 7

def parse_date(text, today):
    q = unicodedata.normalize('NFKC', str(text or ''))
    for pattern, to in SYNONYMS:
        q = re.sub(pattern, to, q)
    rel = re.search(r'大後天|後天|明天|明日|今天|今日|今晚|今早', q)
    if rel:
        return today + timedelta(days={'大後天': 3, '後天': 2, '明天': 1, '明日': 1}.get(rel.group(0), 0))
    md = re.search(r'(?<!\d)(1[0-2]|0?[1-9])(?:月|/|-)(3[01]|[12]\d|0?[1-9])(?:日|號)?(?!\d)', q)
    if md:
        m, dd = int(md.group(1)), int(md.group(2))
        y = today.year if f'{today.year}-{m:02d}-{dd:02d}' >= (today - timedelta(days=30)).isoformat() else today.year + 1
        try:
            return date(y, m, dd)
        except ValueError:   # 2/30, 11/31: no such date (same as the website)
            return None
    wk = re.search(r'(下下|下|這|本)?週([一二三四五六日])', q)
    if wk:
        target = DAY.index(wk.group(2))
        monday_idx = (_weekday(today) + 6) % 7
        if wk.group(1) in ('下', '下下'):
            return today + timedelta(days=-monday_idx + (7 if wk.group(1) == '下' else 14) + (target + 6) % 7)
        return today + timedelta(days=(target - _weekday(today) + 7) % 7)
    return None

SESSION = {'MORNING': '上午', 'AFTERNOON': '下午', 'EVENING': '晚上'}

def date_label(d):
    return f'{d.month} 月 {d.day} 日（{DAY[_weekday(d)]}）'
# 5-0a pinned FAQs by title (never by Q number: numbers shift when the knowledge base is regenerated)
PINS = {
    'PIN_ROTA_AGE': ['輪狀病毒疫苗幾個月打？有月齡上限嗎？'],
    'PIN_CUTOFF': ['週六、週日或夜診時段可以接種疫苗嗎？', '打疫苗需要預約嗎？要先確認有沒有貨嗎？'],
    'PIN_FLU_DOCS': ['打流感疫苗要預約嗎？可以直接現場掛號嗎？當天要帶什麼？', '國小到高中職學生要打公費流感疫苗，需要帶什麼？'],
    'PIN_FLU_DOCS_STUDENT': ['國小到高中職學生要打公費流感疫苗，需要帶什麼？', '打流感疫苗要預約嗎？可以直接現場掛號嗎？當天要帶什麼？'],
    'PIN_NASAL_SOLDOUT': ['鼻噴式流感疫苗還有嗎？能伏鼻售完了嗎？'],
    'PIN_HESITATE': ['自費疫苗的適用對象與劑數怎麼確定？'],
    'PIN_PRICEY': ['自費疫苗的適用對象與劑數怎麼確定？', '立欣診所有成人公費肺炎鏈球菌疫苗嗎？哪些人符合資格？'],
    'COPAY_TOPICS': ['慢箋|慢性處方|連續處方', '小孩|孩子|兒童|幾歲|寶寶|未滿', '醫院|醫學中心', '免', '為什麼|比上次|比較貴|比較多|不一樣', '藥費|藥品|藥|怎麼算|計算|級距|上限|最多'],   # 不是題目標題：部分負擔題的主題詞（search.js 同名）
}
BRAND_BUTTON = '流感疫苗資訊'   # rich-menu keyword answered by the official account backend (passthrough)

# ── catalog: exact index + searcher, built once at import time ──
class Catalog:
    def __init__(self, data):
        self.meta = data['meta']
        self.replies = data['replies']
        self.items = data['items']
        self.exact = {}
        for item in self.items:
            if not item.get('enabled', True):
                continue
            for q in item['questions']:
                key = norm(q)
                if key in self.exact and self.exact[key] is not item:
                    raise ValueError('duplicate question: ' + q)
                self.exact[key] = item
        # Emergency titles can never be answered by exact match (triage wins), so never suggest them.
        self.searcher = Searcher([i for i in self.items if i.get('kind') == 'faq' and not triage(i['title'])])
        self.prices = PriceMatcher(data.get('prices'))
        self.titles = {i['title']: i for i in self.items if i.get('enabled', True) and i.get('title')}
        self.titles_by_id = {i['id']: i for i in self.items}
        self.schedule = data.get('schedule') or {'weekly': {}, 'exceptions': {}, 'legend': ''}
        self.replies_intl = data.get('replies_intl') or {}

    def by_title(self, title, today):
        item = self.titles.get(title)
        return item if item and is_valid(item, today) else None

    def route(self, text, today, passthrough=()):
        """search.js front routing that runs before prices: 3-0 public flu brand, 4 dose/suitability,
        5-0 booking quota, 5 things the bot cannot do, 5-0a pinned FAQs. Returns a text message with optional
        'buttons' (question texts for quick reply), or None."""
        q = normalize(text)
        r = self.replies
        if ((PUBLIC_FLU.search(q) and BRAND_ASK.search(q)) or PUBLIC_BRAND.search(q)) and '自費' not in q:
            n = next((i for i in self.items if i.get('kind') == 'notice' and re.search('公費.*品牌', i['title'])
                      and is_valid(i, today)), None)
            if n:
                return {'type': 'text', 'text': n['answer'], 'buttons': [BRAND_BUTTON] if BRAND_BUTTON in passthrough else []}
        # search.js 3-1a: nasal vaccine sold out this season, before stock and pre-order questions
        if NASAL.search(q) and NASAL_STOCK.search(q):
            first = self.by_title(PINS['PIN_NASAL_SOLDOUT'][0], today)
            if first:
                return {'type': 'text', 'text': first['answer']}
        # search.js 3-1b: self-pay flu brand in stock or sold out → that item's price reply (stock status lives there)
        fs = self.prices.flu_stock(text)
        if fs:
            return {'type': 'text', 'text': fs['reply'], 'buttons': [t for t in fs.get('related', []) if self.by_title(t, today)]}
        if DOSE.search(q) or SUITABLE.search(q):
            return {'type': 'text', 'text': r['clinical']}
        if QUOTA.search(q):
            rows = [i for i in self.items if i.get('kind') == 'faq' and is_valid(i, today)
                    and (i['title'].startswith('預約名額') or i['title'].startswith('網路預約規則：預約請至'))]
            if rows:
                return {'type': 'text', 'text': rows[0]['answer'] + '\n\n' + r['booking_links'],
                        'buttons': [x['title'] for x in rows[1:2]]}
        if ACTION.search(q):
            return {'type': 'text', 'text': r['action']}
        # rotavirus age limit ("最晚幾個月要打完") is about the baby's age, not the daily cut-off time
        if ROTA_AGE.search(q) and not PRICE.search(q) and not NASAL_STOCK.search(q):
            first = self.by_title(PINS['PIN_ROTA_AGE'][0], today)
            if first:
                return {'type': 'text', 'text': first['answer']}
        pin = None
        if VAX_CUTOFF.search(q) and not PRICE.search(q):
            # director's fixed sentence (2026-10-08) + last vaccination times, then the pinned FAQs as buttons
            rows = [x for x in (self.by_title(t, today) for t in PINS['PIN_CUTOFF']) if x]
            return {'type': 'text', 'text': '\n'.join(filter(None, [r['vax_cutoff'], self.cutoff_line()])),
                    'buttons': [x['title'] for x in rows]}
        if FLU_DOCS.search(q) and not PRICE.search(q):
            pin = PINS['PIN_FLU_DOCS_STUDENT'] if STUDENT.search(q) else PINS['PIN_FLU_DOCS']
        if pin:
            first, second = (self.by_title(t, today) for t in pin)
            if first:
                return {'type': 'text', 'text': first['answer'], 'buttons': [second['title']] if second else []}
        return None

    def money_route(self, text, today):
        """search.js 6-0a…6 money questions that no self-pay price rule answered: vaccine registration fee,
        adult check-up, chronic prescription, fee table, 6-1 hesitation / too expensive (text message with buttons),
        then the generic no-data reply. Returns text, a text message dict, or None."""
        q = normalize(text)
        r = self.replies
        asks_money = MONEY.search(re.sub(r'[公自]費', '', q)) or FEE.search(q)
        if SELF_VAX.search(q) and asks_money:
            lines = ([r['public_vax_note']] if PUBLIC_VAX.search(q) else []) + [r['self_vax_note'], r['self_vax_tail']]
            return '\n\n'.join(lines) + '\n\n' + r['vaccine_note']
        if PUBLIC_VAX.search(q) and asks_money:
            return r['public_vax_note'] + '\n\n' + r['vaccine_note']
        if CHECKUP.search(q) and not CHILD.search(q) and asks_money:
            return r['checkup_note'] + '\n\n' + r['other_fees']
        if COPAY.search(q):   # search.js 6-0b（院長 2026-11-19）：部分負擔細節問法答部分負擔衛教文 FAQ，不給收費表
            pool = [i for i in self.items if i.get('kind') == 'faq' and is_valid(i, today)
                    and re.search('部分負擔|付的錢比上次多', i.get('title', '')) and '收費標準' not in i['title']]
            if pool:
                def score(row):
                    return sum(1 for t in PINS['COPAY_TOPICS'] if re.search(t, q) and re.search(t, row['title']))
                return sorted(enumerate(pool), key=lambda x: (-score(x[1]), x[0]))[0][1]['answer']
        if re.search('慢性處方|慢箋|連續處方', q) and re.search('氣喘|過敏|噴劑|鼻炎|鼻子', q):
            row = next((i for i in self.items if i.get('kind') == 'faq' and '本院最多開 28 天' in i.get('kb_answer', '')), None)
            if row:
                return row['answer']
        if re.search('慢性處方|慢箋|連續處方', q) and not MONEY.search(q):   # 院長 2026-11-05：問能不能開慢箋，答慢箋題
            row = next((i for i in self.items if i.get('kind') == 'faq' and re.search('慢性處方箋|慢箋', i.get('title', ''))), None)
            if row:
                return row['answer']
        if FEE.search(q):
            return r['fee_table']
        hes = ('hesitate', 'PIN_HESITATE') if HESITATE.search(q) else ('pricey', 'PIN_PRICEY') if PRICEY.search(q) else None
        if hes:
            return {'type': 'text', 'text': r[hes[0]],
                    'buttons': [x['title'] for x in (self.by_title(t, today) for t in PINS[hes[1]]) if x]}
        if PRICE.search(q):
            return self.prices.no_data
        return None

    def cutoff_line(self):
        """search.js cutoffLine(): last vaccination time per day = last session end minus one hour, runs merged."""
        groups = []
        for w in [1, 2, 3, 4, 5, 6, 0]:
            ends = sorted(x['end'] for x in self.schedule['weekly'].get(str(w), []))
            if not ends:
                continue
            h, m = map(int, ends[-1].split(':'))
            t = f'{h - 1:02d}:{m:02d}'
            if groups and groups[-1][0] == t and groups[-1][1][-1] == (w + 6) % 7:
                groups[-1][1].append(w)
            else:
                groups.append((t, [w]))
        name = lambda d: f'週{DAY[d[0]]}至週{DAY[d[-1]]}' if len(d) >= 3 else '、'.join(f'週{DAY[x]}' for x in d)
        return '最後施打時間：' + '、'.join(f'{name(d)} {t}' for t, d in groups) + '。' if groups else ''

    # ── search.js 7–10: what is left after money questions ──
    def _weekly_rows(self, w):
        by_session = {}
        for x in self.schedule['weekly'].get(str(w), []):
            by_session.setdefault(x['session'], []).append(x)
        rows = []
        for key, lst in by_session.items():
            spans = list(dict.fromkeys(f"{x['start']}–{x['end']}" for x in lst))
            rows.append((SESSION[key], f"{spans[0]}　{'、'.join(d for x in lst for d in x['doctors'])}" if len(spans) == 1
                         else '／'.join(f"{'、'.join(x['doctors'])} {x['start']}–{x['end']}" for x in lst)))
        return rows

    def notice_answer(self, text, today):
        """LINE only (院長 2026-11-06「先 A 後 B」之 B): 「最新門診異動」button and similar asks → the website's
        schedule notices that are still valid; none → approved no-notice line + opening hours. Dated asks go to the date route."""
        if not NOTICE_ASK.search(norm(text)) or parse_date(text, today):
            return None
        notices = self._schedule_notices(today)
        if notices:
            return {'type': 'text', 'text': '\n\n'.join(n['title'] + '\n' + n['answer'] for n in notices)}
        return {'type': 'text', 'text': self.replies['no_notice'] + '\n\n' + self.titles_by_id['KEY01']['answer']}

    def _notices_on(self, d, today):
        iso = d.isoformat()
        return [n for n in self._schedule_notices(today) if n.get('start') and n['start'] <= iso <= n['valid_until']]

    def _schedule_notices(self, today):
        return [i for i in self.items if i.get('kind') == 'notice' and i.get('schedule') and is_valid(i, today)]

    def _date_answer(self, d, today, q):
        r = self.replies
        if d < today:
            return {'type': 'text', 'text': r['past_date']}
        ex = self.schedule['exceptions'].get(d.isoformat())
        special = ex is not None
        covering = [] if special else self._notices_on(d, today)   # search.js noticesOn(): same-hours changes (代診) have no exception
        named = special and any(x.get('doctors') for x in ex)   # search.js sessionsOn(): exception slots list doctors only when the homepage names them
        rows = [(SESSION[x['session']], f"{x['start']}–{x['end']}" + (f"　{'、'.join(x['doctors'])}" if x.get('doctors') else ''))
                for x in ex] if special else self._weekly_rows(_weekday(d))
        head = (f'今天 {date_label(d)}' if d == today else date_label(d)) + ('｜門診異動' if special or covering else '')
        note = ('當日依門診異動公告調整。' + (self.schedule['legend'] if named else '') if special else
                '當日依門診異動公告調整。' + self.schedule['legend'] if covering else self.schedule['legend'])
        parts = [head + '\n' + ('\n'.join(f'{a} {b}' for a, b in rows) if rows else '全日休診') + '\n' + note]
        if special:
            parts.append(f'常態週{DAY[_weekday(d)]}門診\n' + '\n'.join(f'{a} {b}' for a, b in self._weekly_rows(_weekday(d)))
                         + '\n' + self.schedule['legend'])
        if special or HOLIDAY.search(q):
            parts += [n['title'] + '\n' + n['answer'] for n in self._schedule_notices(today)]
        else:
            parts += [n['title'] + '\n' + n['answer'] for n in covering]
        if HOURS_TOPIC.search(q):
            parts.append(self.titles_by_id['KEY01']['answer'])
        tail = [r['hours_note']]
        if not special:
            tail.insert(0, r['holiday_note'])
        if '掛號' in q and 'G1' in self.titles_by_id:
            tail.insert(0, self.titles_by_id['G1']['answer'])
        parts.append('\n'.join(tail))
        return {'type': 'text', 'text': '\n\n'.join(parts)}

    def tail_route(self, text, today):
        """search.js 7–10 after the money rules: cross-session registration, late/registration clarify, stock, COVID,
        a specific date, holidays, then opening hours / contact facts (with related titles as buttons). Text message or None."""
        q = normalize(text)
        r = self.replies
        if CROSS.search(q) and not re.search('預約系統|網路|線上', q):
            rows = [i for i in self.items if i.get('kind') == 'faq' and '跨診次' in i['title'] and is_valid(i, today)]
            g1 = self.titles_by_id.get('G1')
            rows += [g1] if g1 else []
            if rows:
                return {'type': 'text', 'text': rows[0]['answer'], 'buttons': [x['title'] for x in rows[1:3]]}
        if LATE.search(q) and not re.search('預約|現場|過號|報到', q):
            return {'type': 'text', 'text': r['late_clarify'], 'buttons': LATE_BUTTONS}
        if '掛號' in q and not re.search('現場|網路|線上|預約|開始|幾點|時間|過號|電話|帶|證件|健保|費|止掛|停止|午診|晚診|離開|暫離|提醒', q) and not parse_date(text, today):
            return {'type': 'text', 'text': r['register_clarify'], 'buttons': REGISTER_BUTTONS}
        if STOCK.search(q):
            return {'type': 'text', 'text': r['stock']}
        if COVID.search(q):
            return {'type': 'text', 'text': r['covid'], 'buttons': [h['title'] for h in self.related(text, today)]}
        d = parse_date(text, today)
        if d and (SCHED_WORDS.search(q) or len(q) <= 8):
            return self._date_answer(d, today, q)
        if HOLIDAY.search(q) and SCHED_WORDS.search(q):
            return {'type': 'text', 'text': '\n\n'.join([r['holiday_note'], *(n['title'] + '\n' + n['answer'] for n in self._schedule_notices(today)), r['holiday_tail']])}
        parts = []
        # 問止掛／暫離／過號規則時不先丟整週門診表（同 search.js 第 10 步）
        if (HOURS_TOPIC.search(q) or (re.search('週[一二三四五六日]', q) and SCHED_WORDS.search(q))) and not re.search('止掛|停止|離開|暫離|過號|提醒', q):
            parts.append(self.titles_by_id['KEY01']['answer'])
        facts = self.replies['facts']
        keys = [k for k, rx in (('address', ADDRESS), ('phone', PHONE), ('email', re.compile('email|信箱|mail')), ('queue', QUEUE)) if rx.search(q)]
        if keys:
            parts.append('\n'.join(facts[k] for k in keys))
        if parts:
            hits = self.searcher.search(text, today, 3, strict=True)
            return {'type': 'text', 'text': '\n\n'.join(parts), 'buttons': [h['title'] for h in hits]}
        return None

    def lookup(self, text, today):
        item = self.exact.get(norm(text))
        return item if item and is_valid(item, today) else None

    def related(self, text, today, limit=3):
        return self.searcher.search(text, today, limit)

# LINE only: asks for the current schedule-change notice (whole message, normalized; not in search.js)
NOTICE_ASK = re.compile(r'^(?:請問|想問|查詢?)?(?:最新|最近|目前|近期)?的?(?:門診|看診)?(?:異動|休診|停診|代診|調整)(?:公告|資訊|消息|通知)?(?:嗎|呢)?$'
                        r'|^(?:最新|最近|目前|近期)?(?:門診|看診)公告$'
                        r'|^(?:最近|近期|這幾天|這週|本週)(?:有沒有|有)?(?:休診|停診|代診|門診異動)(?:嗎|呢)?$')

def decide(text, pending, catalog, legacy, passthrough, today):
    """Returns (action, payload).

    action: urgent / soon / resume / silent (no reply) / handoff / passthrough / answer / suggest / unknown / nontext
    pending: True only while a staff case is open and not past the auto-resume window.
    """
    if text == NONTEXT:
        return ('silent', None) if pending else ('nontext', None)
    lang = detect_lang(text) if catalog.replies_intl else 'zh'
    level = triage(text)
    if level == 'urgent':
        self_harm = SELFHARM.search(normalize(text))
        if lang != 'zh':
            r = catalog.replies_intl[lang]
            return 'urgent', r['urgent'] + ('\n\n' + r['selfharm_tail'] if self_harm else '')
        return 'urgent', catalog.replies['selfharm' if self_harm else 'urgent']
    if pending:
        if norm(text) in RESUME_WORDS:
            return 'resume', lang
        if level == 'soon':
            return 'soon', intl_soon(catalog, lang) if lang != 'zh' else catalog.replies['soon']
        return 'silent', None
    key = norm(text)
    if key in HANDOFF_WORDS:
        return 'handoff', lang
    if key in RESUME_WORDS:
        return 'answer', {'type': 'text', 'text': catalog.replies_intl[lang]['not_pending'] if lang != 'zh'
                          else catalog.replies['not_pending']}
    if lang != 'zh':
        if level == 'soon':
            return 'soon', intl_soon(catalog, lang)
        if INTL_HANDOFF_PHRASE.search(key):
            return 'handoff', lang
        return decide_intl(text, lang, catalog, today)
    talk = small_talk(text)
    if talk == 'ack':
        return 'silent', None
    if talk:
        return 'answer', {'type': 'text', 'text': catalog.replies[talk]}
    if text in passthrough:
        return 'passthrough', None
    if text in legacy:
        return 'answer', legacy[text]
    item = catalog.lookup(text, today)
    if item:
        if item.get('legacy_key'):
            return 'answer', legacy[item['legacy_key']]
        return 'answer', {'type': 'text', 'text': item['answer']}
    notice = catalog.notice_answer(text, today)   # after exact titles, so a notice's own title still returns just that notice
    if notice:
        return 'answer', notice
    if level == 'soon':   # website order: secondary red flags before every front route
        return 'soon', catalog.replies['soon']
    routed = catalog.route(text, today, passthrough)
    if routed:
        return 'answer', routed
    price = catalog.prices.match(text)
    if price:   # related titles (director 2026-11-30) become quick-reply buttons
        return 'answer', {'type': 'text', 'text': price['reply'],
                          'buttons': [t for t in price.get('related', []) if catalog.by_title(t, today)]}
    money = catalog.money_route(text, today)
    if money:
        return 'answer', money if isinstance(money, dict) else {'type': 'text', 'text': money}
    tail = catalog.tail_route(text, today)
    if tail:
        return 'answer', tail
    hits = catalog.related(text, today)
    if hits:
        return 'suggest', hits
    return 'unknown', None
