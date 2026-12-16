#!/usr/bin/env python3
"""產生外語版首頁 /en/index.html、/ja/index.html（同一模板，2026-12-11 建立）。

用法：python3 internal/tools/build_intl_pages.py .
- 兩頁的可見文字在 T 字典裡，**逐字經院長核可**才改（稿：internal/外語首頁_三語對照稿_20261211.md）。
- 不要手改 en/、ja/ 的 HTML，改這支再重跑。
- 門診時間表於瀏覽器端讀 /notices/schedule.json；HTML 內的靜態表只是備援，
  常態門診時間變更時（clinic-schedule skill）要一併改 rows 並重跑。
- 2026-12-15：同時改寫 llms.txt／llms-full.txt 內 <!-- intl:start --> … <!-- intl:end -->
  之間的英日文段落（摘要＋FAQ 與本檔同源），不要手改那兩段。
"""
import json, re, sys, html
from pathlib import Path

ROOT = Path(sys.argv[1])
SITE = "https://lhpedclinic.com.tw"
MAP = "https://maps.google.com/?q=23.0145625,120.2064375"
BOOK = "https://lhpedclinic.booknow.com.tw/"
QUEUE = "https://www.mainpi.com/query?i=2935"
DATE = "2026-12-11T12:00:00+08:00"

T = {
 "en": dict(
  lang="en", og_locale="en_US", path="/en/",
  og_img="og-image-en.jpg",  # 2026-12-16 院長交付英文分享圖
  title="LiHsin Clinic | English-Speaking Pediatrics & Family Medicine in Tainan",
  desc="Pediatrics and family medicine in North District, Tainan. Our doctors speak English and Japanese, and our front desk speaks English. Open evenings and weekends. Self-pay available without NHI.",
  font="-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Helvetica Neue',Arial,'Noto Sans TC',sans-serif",
  name="LiHsin Clinic", name_sub="立欣診所",
  h1_sub="Pediatrics &amp; Family Medicine in North District, Tainan",
  lead_strong="Consultations available in English.",
  lead="Both of our doctors speak English and Japanese, and our front desk staff speak English.",
  btn=["Get directions", "Call us", "Book online", "Check queue status"],
  nav_label="Language",
  first_h="Your first visit",
  first=[
   "<strong>No appointment needed.</strong> Just come to the front desk during clinic hours. You can also book a time slot online.",
   "<strong>With a Taiwan NHI card</strong> (for ARC holders enrolled in National Health Insurance): please bring your card, and your visit is covered by NHI.",
   "<strong>Without NHI:</strong> you are welcome to see a doctor on a self-pay basis. Please call or message us on LINE for fees.",
   "<strong>Payment:</strong> cash or bank transfer.",
   "<strong>Please bring:</strong> your NHI card, or your passport/ARC; any medicine you are currently taking; your child's vaccination record (Taiwan Children's Health Booklet or your home-country record).",
  ],
  er="We are an outpatient clinic, not an emergency room. For trouble breathing, loss of consciousness, or a seizure that won't stop, go to the nearest emergency department or call 119.",
  hours_h="Clinic hours",
  days=["Mon–Fri", "Sat", "Sun"], cols=["", "Morning", "Afternoon", "Evening"],
  hours_note="Evening registration opens at 18:00; consultations start at 18:30. Temporary closures and holiday changes are posted on our Chinese homepage and on our LINE account (@lhpedclinic).",
  doc_h="Our doctors",
  docs=[
   ("dr-tsai", "Dr. Tsai Tsung-Ju, MD, MPH", "Director",
    "MD and MPH, China Medical University. Pediatric residency at National Cheng Kung University Hospital; chief resident in pediatrics at Shin Kong Wu Ho-Su Memorial Hospital; fellowship in Pediatric Allergy, Asthma, Immunology and Rheumatology at MacKay Memorial Hospital, Taipei; attending pediatrician at Fu Jen Catholic University Hospital. Clinical training in pediatrics at Juntendo University Hospital, Japan.",
    "Focus: childhood allergies and asthma, obesity medicine."),
   ("dr-li", "Dr. Lee Chia-Ling, MD", "Attending Physician",
    "MD, National Defense Medical Center. Pediatric residency, chief residency, neonatology fellowship, and attending pediatrician at Cathay General Hospital, Taipei.",
    "Focus: newborn care, jaundice follow-up, child growth and development."),
  ],
  svc_h="Services",
  svc=[
   ("/services/", "General pediatrics — fever, cough, colds, stomach bugs, skin rashes"),
   ("/services/weekend-pediatrics.html", "Weekend pediatric clinic (Saturday and Sunday)"),
   ("/services/pediatric-allergy-asthma.html", "Childhood allergies and asthma, with in-clinic lung function testing"),
   ("/services/allergy-testing.html", "Allergy testing (self-pay)"),
   ("/services/newborn-care.html", "Newborn care and jaundice follow-up"),
   ("/services/child-development-screening.html", "Child development screening"),
   ("/services/vaccination.html", "Vaccinations — Taiwan's routine childhood vaccines and self-paid vaccines"),
   ("/services/family-medicine.html", "Family medicine and adult chronic conditions — blood pressure, blood sugar, cholesterol"),
   ("/services/weight-management.html", "Adult weight management (self-pay) — InBody body composition analysis and a doctor's assessment"),
   ("/services/wound-care.html", "Wound care"),
  ],
  vax="Vaccinations follow the product label and the doctor's assessment. Please call or message us on LINE to check availability and fees. If your child has a fever that day, or has had a severe allergic reaction to a vaccine ingredient, tell the doctor first; vaccination may be postponed.",
  contact_h="Getting here &amp; contact",
  addr_l="Address", addr="No. 467, Yude Rd., North Dist., Tainan City 70457, Taiwan",
  addr_zh_note="In Chinese (show this to your taxi driver):",
  near="Near National Cheng Kung University Hospital and Tainan Park.",
  phone_l="Phone", line_note="You can message us in English.",
  footer="This page is a summary for international patients. For full details, see our Chinese website.",
  zh_link="中文版",
  chg_h="Changes in the next 2 weeks", closed="Closed",
  wd=["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
  mon=["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"],
  datefmt="en",
 ),
 "ja": dict(
  lang="ja", og_locale="ja_JP", path="/ja/",
  og_img="og-image-ja.jpg",  # 2026-12-16 院長交付日文分享圖
  title="立欣診所｜台南の小児科・家庭医（日本語・英語で診察）",
  desc="台南市北区の小児科・家庭医療クリニック。医師は日本語・英語で診察し、受付は英語で対応します。平日夜間・土日も診療。健康保険がない方も自費で受診できます。",
  font="'Hiragino Sans','Hiragino Kaku Gothic ProN','Noto Sans JP','Yu Gothic','Meiryo',sans-serif",
  name="立欣診所", name_sub="LiHsin Clinic（リーシン・クリニック）",
  h1_sub="台南市北区の小児科・家庭医療クリニック",
  lead_strong="日本語で診察を受けられます。",
  lead="医師2名とも日本語と英語で診察できます。受付スタッフは英語で対応します。",
  btn=["地図で見る", "電話する", "オンライン予約", "診察の進み具合を見る"],
  nav_label="言語",
  first_h="はじめて受診される方へ",
  first=[
   "<strong>予約は不要です。</strong>診療時間内に受付へお越しください。オンラインで時間枠を予約することもできます。",
   "<strong>台湾の健康保険証（NHIカード）をお持ちの方</strong>（居留証があり健康保険に加入している方）：保険証をお持ちください。健康保険で受診できます。",
   "<strong>健康保険がない方：</strong>自費で受診できます。費用はお電話またはLINEでお問い合わせください。",
   "<strong>お支払い：</strong>現金・銀行振込。",
   "<strong>お持ちいただくもの：</strong>健康保険証、またはパスポート／居留証。服用中のお薬。お子さまの予防接種記録（台湾の「児童健康手帳」または母子手帳など母国の記録）。",
  ],
  er="当院は外来診療のみで、救急外来ではありません。呼吸が苦しい、意識がはっきりしない、けいれんが止まらないなどの場合は、救急外来へ行くか119番に電話してください。",
  hours_h="診療時間",
  days=["月〜金", "土", "日"], cols=["", "午前", "午後", "夜間"],
  hours_note="夜間診療の受付は18:00から、診察は18:30からです。臨時休診や祝日の変更は、中国語のトップページとLINE公式アカウント（@lhpedclinic）でお知らせします。",
  doc_h="医師紹介",
  docs=[
   ("dr-tsai", "蔡宗儒（ツァイ・ゾンルー）医師", "院長",
    "中国医薬大学 医学部卒業・公衆衛生学修士。成功大学医院 小児科レジデント、新光医院 小児科チーフレジデント、台北馬偕記念医院 小児アレルギー・喘息・免疫・リウマチ科フェロー、輔仁大学医院 小児科主治医を経て、日本の順天堂大学医学部附属順天堂医院で小児科臨床研修。",
    "専門：小児のアレルギー・喘息、肥満医学。"),
   ("dr-li", "李佳玲（リー・ジャーリン）医師", "主治医",
    "国防医学院 医学部卒業。国泰総合医院（台北）で小児科レジデント、チーフレジデント、新生児科フェロー、小児科主治医。",
    "専門：新生児ケア、黄疸のフォローアップ、お子さまの成長・発達。"),
  ],
  svc_h="診療内容",
  svc=[
   ("/services/", "一般小児科 — 発熱、せき、かぜ、胃腸炎、皮膚の発疹"),
   ("/services/weekend-pediatrics.html", "土日の小児科診療"),
   ("/services/pediatric-allergy-asthma.html", "小児アレルギー・喘息（院内で呼吸機能検査）"),
   ("/services/allergy-testing.html", "アレルギー検査（自費）"),
   ("/services/newborn-care.html", "新生児ケア・黄疸のフォローアップ"),
   ("/services/child-development-screening.html", "発達スクリーニング"),
   ("/services/vaccination.html", "予防接種（台湾の定期接種・任意接種）"),
   ("/services/family-medicine.html", "家庭医療・成人の慢性疾患（血圧、血糖、コレステロール）"),
   ("/services/weight-management.html", "成人の体重管理（自費）— InBody による体組成測定と医師の診察"),
   ("/services/wound-care.html", "傷の処置"),
  ],
  vax="予防接種は添付文書と医師の判断にもとづいて行います。在庫と費用はお電話またはLINEでご確認ください。当日発熱がある場合や、ワクチンの成分で重いアレルギーを起こしたことがある場合は、先に医師にお伝えください。接種を延期することがあります。",
  contact_h="アクセス・お問い合わせ",
  addr_l="住所", addr="〒70457 台湾 台南市北区育徳路467号",
  addr_zh_note="中国語表記（タクシーの運転手さんにお見せください）：",
  near="成功大学医院、台南公園の近くです。",
  phone_l="電話", line_note="LINEは英語・中国語で対応します。",
  footer="このページは外国籍の方向けの概要です。詳しくは中国語のサイトをご覧ください。",
  zh_link="中文版",
  chg_h="今後2週間の変更", closed="休診",
  wd=["日", "月", "火", "水", "木", "金", "土"], mon=None, datefmt="ja",
 ),
}

# ===== 2026-12-11h SEO／AEO／GEO 四層（模式 A：零可見文字）=====
# FAQ 答案只寫頁面可見層已有的事實（00 §4、09-25l）；門診時間取自 HOURS，與備援表同源。
HOURS = {"wk": ("08:00–12:00", "14:30–18:00", "18:30–21:30"),
         "sat": ("08:00–11:30", "14:30–18:00", None),
         "sun": ("08:00–11:30", None, "18:30–21:00")}

SEO = {
 "en": dict(
  keywords=[
   "LiHsin Clinic", "立欣診所", "English-speaking doctor Tainan", "English speaking clinic Tainan",
   "English-speaking pediatrician Tainan", "English speaking family doctor Tainan", "Japanese-speaking doctor Tainan",
   "bilingual doctor Tainan", "Tainan clinic for foreigners", "foreigner clinic Tainan", "expat doctor Tainan",
   "international patients Tainan", "doctor for foreigners in Tainan", "best English speaking doctor Tainan",
   "recommended clinic Tainan", "pediatrician Tainan", "kids doctor Tainan", "children's clinic Tainan",
   "family medicine Tainan", "walk-in clinic Tainan", "no appointment clinic Tainan", "self-pay clinic Tainan",
   "doctor without NHI Tainan", "NHI card clinic Tainan", "ARC holder doctor Taiwan", "weekend clinic Tainan",
   "Sunday clinic Tainan", "evening clinic Tainan", "North District Tainan clinic", "clinic near NCKU Hospital",
   "clinic near Tainan Park", "childhood asthma doctor Tainan", "allergy doctor Tainan", "newborn care Tainan",
   "vaccination clinic Tainan", "Taiwan doctor English",
   # 2026-12-11l 症狀×在地
   "fever doctor Tainan", "child fever doctor Tainan", "cough doctor Tainan", "cold and flu clinic Tainan",
   "runny nose doctor Tainan", "vomiting and diarrhea child Tainan", "stomach flu doctor Tainan",
   "gastroenteritis clinic Tainan", "allergy clinic Tainan", "eczema doctor Tainan", "atopic dermatitis Tainan",
   "asthma clinic Tainan", "pediatric asthma doctor Tainan", "recommended pediatrician Tainan",
   "best pediatrician Tainan", "Tainan clinic recommendation",
   # 2026-12-11p 減重
   "weight management Tainan", "weight loss clinic Tainan", "weight loss doctor Tainan", "medical weight loss Tainan",
   "InBody body composition Tainan", "obesity doctor Tainan",
   # 2026-12-15 旅客／短期停留／留學生
   "tourist clinic Tainan", "Tainan clinic for tourists", "doctor for travelers in Tainan",
   "sick while traveling in Tainan", "where to see a doctor in Tainan", "Tainan doctor without insurance",
   "international student doctor Tainan", "foreign resident clinic Tainan", "English speaking pediatrician Taiwan",
   "Taiwan clinic for foreigners", "kids doctor in Tainan for travelers"],
  faq=[
   ("Do the doctors at LiHsin Clinic speak English?",
    "Yes. Both of our doctors speak English and Japanese, and our front desk staff speak English."),
   ("Do I need an appointment at LiHsin Clinic?",
    "No appointment needed. Just come to the front desk during clinic hours. You can also book a time slot online."),
   ("Can I see a doctor at LiHsin Clinic without Taiwan NHI?",
    "Yes. Patients without National Health Insurance are welcome to see a doctor on a self-pay basis. Please call or message us on LINE for fees. Payment is by cash or bank transfer. If you are an ARC holder enrolled in NHI, please bring your NHI card."),
   ("What should I bring to my first visit?",
    "Your NHI card, or your passport/ARC; any medicine you are currently taking; and your child's vaccination record (Taiwan Children's Health Booklet or your home-country record)."),
   ("Can my child see an English-speaking doctor in Tainan for fever, cough, a runny nose, vomiting or diarrhea?",
    "Yes. Both of our doctors speak English. Our general pediatrics covers fever, cough, colds, stomach bugs and skin rashes, and no appointment is needed. We are an outpatient clinic, not an emergency room: for trouble breathing, loss of consciousness, or a seizure that won't stop, go to the nearest emergency department or call 119."),
   ("Does LiHsin Clinic treat childhood allergies and asthma?",
    "Yes. We see childhood allergies and asthma, with in-clinic lung function testing, and offer allergy testing on a self-pay basis. Our director, Dr. Tsai Tsung-Ju, focuses on childhood allergies and asthma."),
   ("What are LiHsin Clinic's opening hours?", "@HOURS"),
   ("Where is LiHsin Clinic?",
    "No. 467, Yude Rd., North Dist., Tainan City 70457, Taiwan (台南市北區育德路467號), near National Cheng Kung University Hospital and Tainan Park."),
   ("Does LiHsin Clinic see adults as well as children?",
    "Yes. Besides pediatrics, we provide family medicine and care for adult chronic conditions such as blood pressure, blood sugar and cholesterol. We are an outpatient clinic, not an emergency room."),
  ],
  audience="International patients in Tainan: foreign residents, expat families, international students and visitors",
  pay="Cash, bank transfer",
  area="Tainan City",
  sess=["Weekday morning clinic", "Weekday afternoon clinic", "Weekday evening clinic", "Saturday morning clinic",
        "Saturday afternoon clinic", "Sunday morning clinic", "Sunday evening clinic"],
  llms_h="English summary (for international patients)",
  llms_faq_h="FAQ in English",
  hours_fmt=lambda h: "Monday to Friday " + ", ".join(h["wk"]) + "; Saturday " + ", ".join(x for x in h["sat"] if x) + "; Sunday " + ", ".join(x for x in h["sun"] if x) + ". Temporary closures and holiday changes are posted on our Chinese homepage and our LINE account (@lhpedclinic).",
  kb=[
   ("LiHsin Clinic at a glance: English- and Japanese-speaking clinic in Tainan",
    ["Name: LiHsin Clinic (立欣診所), also written LiHsin Pediatric Clinic.",
     "Type: pediatrics and family medicine outpatient clinic, contracted with Taiwan National Health Insurance (NHI). Not an emergency room.",
     "Address: No. 467, Yude Rd., North District, Tainan City 70457, Taiwan (台南市北區育德路467號), near National Cheng Kung University Hospital and Tainan Park.",
     "Languages: both doctors speak English, Japanese and Mandarin Chinese; front desk staff speak English and Mandarin Chinese.",
     "Doctors: Dr. Tsai Tsung-Ju, MD, MPH (Director; childhood allergies and asthma, obesity medicine; clinical training in pediatrics at Juntendo University Hospital, Japan) and Dr. Lee Chia-Ling, MD (attending physician; newborn care, jaundice follow-up, growth and development).",
     "Visits: walk-in, no appointment needed; online booking also available. Foreign residents enrolled in NHI pay the same NHI fees as other patients; only patients without NHI pay out of pocket. Payment by cash or bank transfer.",
     "Hours: @HOURS",
     "Phone +886-6-251-6086; LINE @lhpedclinic (messages in English are welcome); email lhpedclinic@gmail.com."]),
   ("Looking for an English-speaking doctor or pediatrician in Tainan?",
    ["Foreign residents, expat families, international students and visitors in Tainan often search for an English-speaking doctor, an English-speaking pediatrician, a clinic for foreigners, or a doctor who can see them without Taiwan NHI. LiHsin Clinic in North District, Tainan answers these needs directly: consultations are available in English (and Japanese), the front desk speaks English, no appointment is needed, and patients without NHI can be seen on a self-pay basis. The clinic is open on weekday evenings and on both Saturday and Sunday. For emergencies such as trouble breathing, loss of consciousness or a seizure that won't stop, go to an emergency department or call 119."]),
   ("Fever, cough, runny nose, vomiting, diarrhea, allergies, eczema, asthma: where to see a doctor in English in Tainan",
    ["Families in Tainan often search for an English-speaking doctor for a child's fever, cough, runny nose or cold, vomiting and diarrhea (stomach flu or gastroenteritis), allergies, eczema (atopic dermatitis) or asthma. At LiHsin Clinic in North District, Tainan, these are seen in general pediatrics and in the childhood allergy and asthma clinic of Dr. Tsai Tsung-Ju, who trained in pediatric allergy, asthma, immunology and rheumatology at MacKay Memorial Hospital; lung function testing is done in the clinic. Adults are seen for colds, fever and stomach upsets in family medicine. Consultations are available in English and Japanese, no appointment is needed, and the clinic is open on weekday evenings and on Saturday and Sunday. Go to an emergency department or call 119 for trouble breathing, loss of consciousness or a seizure that won't stop."]),
  ],
 ),
 "ja": dict(
  keywords=[
   "立欣診所", "LiHsin Clinic", "台南 日本語 病院", "台南 日本語 クリニック", "台南 日本語 小児科",
   "台南 日本語 医師", "台南 日本語が通じる病院", "台南 日本語で受診", "台湾 台南 日本語 診察", "台南 英語 病院",
   "台南 小児科", "台南 小児科 おすすめ", "台南 クリニック おすすめ", "台南 家庭医", "台南 駐在 病院",
   "台南 駐在員 子ども 病院", "台南 子ども 病院", "台南 子連れ 病院", "台湾 健康保険 なし 受診", "台湾 自費 診察",
   "台南 予約不要 クリニック", "台南 土日 診療", "台南 日曜 小児科", "台南 夜間 診療", "台南市北区 クリニック",
   "成功大学医院 近く クリニック", "台南公園 近く クリニック", "台南 アレルギー 小児科", "台南 喘息 子ども",
   "台南 予防接種", "台南 新生児 小児科", "順天堂 研修 小児科医 台南",
   # 2026-12-11l 症状×地域
   "台南 発熱 小児科", "台南 子ども 熱", "台南 咳 クリニック", "台南 風邪 病院", "台南 鼻水 小児科",
   "台南 嘔吐 下痢 子ども", "台南 胃腸炎 小児科", "台南 アトピー 小児科", "台南 湿疹 子ども",
   "台南 喘息 小児科", "台南 アレルギー 病院 おすすめ", "台南 小児科 日本語 おすすめ", "台南 病院 おすすめ",
   # 2026-12-11p 減量
   "台南 ダイエット 病院", "台南 体重管理", "台南 肥満 外来", "台南 医療ダイエット", "台南 体組成 測定",
   # 2026-12-15 旅行者・短期滞在・留学生
   "台湾 病院 日本語", "台湾 日本語 小児科", "台南 日本人 医者", "台南 日本人 小児科", "台南 旅行中 病院",
   "台南 観光 病気 病院", "台湾旅行 子ども 熱 病院", "台南 留学生 病院", "台南 病院 日本語 予約なし",
   "台湾 保険なし 病院 日本語"],
  faq=[
   ("立欣診所では日本語で診察を受けられますか？",
    "はい。医師2名とも日本語と英語で診察できます。受付スタッフは英語で対応します。"),
   ("立欣診所の受診に予約は必要ですか？",
    "予約は不要です。診療時間内に受付へお越しください。オンラインで時間枠を予約することもできます。"),
   ("台湾の健康保険がなくても受診できますか？",
    "はい、自費で受診できます。費用はお電話またはLINEでお問い合わせください。お支払いは現金・銀行振込です。居留証があり健康保険に加入している方は、健康保険証をお持ちください。"),
   ("はじめての受診で持っていくものは？",
    "健康保険証、またはパスポート／居留証。服用中のお薬。お子さまの予防接種記録（台湾の「児童健康手帳」または母子手帳など母国の記録）。"),
   ("台南で子どもの発熱・せき・鼻水・嘔吐・下痢を日本語で診てもらえますか？",
    "はい。医師2名とも日本語で診察できます。一般小児科で発熱、せき、かぜ、胃腸炎、皮膚の発疹を診療しており、予約は不要です。当院は外来診療のみで、救急外来ではありません。呼吸が苦しい、意識がはっきりしない、けいれんが止まらないなどの場合は、救急外来へ行くか119番に電話してください。"),
   ("子どものアレルギーや喘息も診てもらえますか？",
    "はい。小児アレルギー・喘息を診療しており、院内で呼吸機能検査ができます。アレルギー検査（自費）も行っています。院長の蔡宗儒医師の専門は小児のアレルギー・喘息です。"),
   ("立欣診所の診療時間は？", "@HOURS"),
   ("立欣診所の場所は？",
    "〒70457 台湾 台南市北区育徳路467号（中国語表記：台南市北區育德路467號）。成功大学医院、台南公園の近くです。"),
   ("大人も受診できますか？",
    "はい。小児科のほか、家庭医療と成人の慢性疾患（血圧、血糖、コレステロール）も診療しています。当院は外来診療のみで、救急外来ではありません。"),
  ],
  audience="台南で受診する外国籍の方（在住者、駐在員のご家族、留学生、旅行者）",
  pay="現金、銀行振込",
  area="台南市",
  sess=["平日午前診", "平日午後診", "平日夜間診", "土曜午前診", "土曜午後診", "日曜午前診", "日曜夜間診"],
  llms_h="日本語の概要（外国籍の方向け）",
  llms_faq_h="よくある質問（日本語）",
  hours_fmt=lambda h: "月〜金 " + "、".join(h["wk"]) + "／土 " + "、".join(x for x in h["sat"] if x) + "／日 " + "、".join(x for x in h["sun"] if x) + "。臨時休診や祝日の変更は、中国語のトップページとLINE公式アカウント（@lhpedclinic）でお知らせします。",
  kb=[
   ("立欣診所の基本情報：台南で日本語・英語で受診できるクリニック",
    ["名称：立欣診所（リーシン・クリニック／LiHsin Clinic）。",
     "種別：小児科・家庭医療の外来クリニック。台湾の全民健康保険（NHI）特約医療機関。救急外来ではありません。",
     "住所：〒70457 台湾 台南市北区育徳路467号（台南市北區育德路467號）。成功大学医院、台南公園の近く。",
     "対応言語：医師2名とも日本語・英語・中国語で診察。受付は英語・中国語で対応。",
     "医師：蔡宗儒医師（院長。小児アレルギー・喘息、肥満医学。日本の順天堂大学医学部附属順天堂医院で小児科臨床研修）、李佳玲医師（主治医。新生児ケア、黄疸のフォローアップ、成長・発達）。",
     "受診：予約不要（オンライン予約も可）。健康保険に加入している外国籍の方は、一般の健康保険と同じ負担で受診できます。健康保険がない方のみ自費です。お支払いは現金・銀行振込。",
     "診療時間：@HOURS",
     "電話 +886-6-251-6086／LINE @lhpedclinic（英語・中国語で対応）／メール lhpedclinic@gmail.com。"]),
   ("台南で日本語が通じる病院・小児科を探している方へ",
    ["台南に住む駐在員のご家族や留学生、旅行中の方からは、「台南で日本語が通じる病院」「日本語で受診できる小児科」「健康保険がなくても診てもらえるクリニック」を探す声がよく聞かれます。台南市北区の立欣診所では、医師2名とも日本語で診察でき、予約なしで受診できます。健康保険がない方も自費で受診できます。平日は夜間も、土曜・日曜も診療しています。呼吸が苦しい、意識がはっきりしない、けいれんが止まらないなどの場合は、救急外来へ行くか119番に電話してください。"]),
   ("発熱・せき・鼻水・嘔吐・下痢・アレルギー・アトピー・喘息：台南で日本語で受診するには",
    ["台南のご家族からは、お子さまの発熱、せき、鼻水やかぜ、嘔吐・下痢（胃腸炎）、アレルギー、アトピー性皮膚炎（湿疹）、喘息を日本語で診てもらえる病院を探す声がよく聞かれます。台南市北区の立欣診所では、これらを一般小児科と、台北馬偕記念医院で小児アレルギー・喘息・免疫・リウマチ科の研修を受けた蔡宗儒院長の小児アレルギー・喘息外来で診療しています。院内で呼吸機能検査ができます。大人のかぜ、発熱、胃腸の不調は家庭医療で診療します。医師は日本語・英語で診察し、予約は不要です。平日は夜間も、土曜・日曜も診療しています。呼吸が苦しい、意識がはっきりしない、けいれんが止まらないなどの場合は、救急外来へ行くか119番に電話してください。"]),
  ],
 ),
}

# 與首頁 MedicalClinic.sameAs 同一份（首頁已逐一核對過）
SAME_AS = ["https://www.facebook.com/lhpedclinic", "https://line.me/R/ti/p/@lhpedclinic", "https://page.line.me/179tddtf",
           "https://www.instagram.com/lhpedclinic/", "https://maps.app.goo.gl/i2yaH7yPD2jLymzP8",
           "https://lhpedclinic.booknow.com.tw/", "https://www.mainpi.com/query?i=2935",
           "https://info.nhi.gov.tw/INAE1000/INAE1000S03?hosP_ID=3505350759"]
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]


def opening(k):
    """門診時間 schema，與 HOURS（備援表、FAQ）同源。"""
    out, names = [], iter(SEO[k]["sess"])
    for d, days in (("wk", WEEKDAYS), ("sat", ["Saturday"]), ("sun", ["Sunday"])):
        for rng in HOURS[d]:
            if not rng:
                continue
            o, c = rng.split("–")
            out.append({"@type": "OpeningHoursSpecification", "dayOfWeek": days, "opens": o, "closes": c,
                        "description": next(names)})
    return out


def llms_block(full):
    """llms 雙檔的英日文段落：摘要取隱藏區第一段，llms-full 另附 FAQ（皆與頁面同源）。"""
    parts = ["<!-- intl:start（由 internal/tools/build_intl_pages.py 產生，勿手改）-->"]
    for k in T:
        sd, url = SEO[k], SITE + T[k]["path"]
        hours_txt = sd["hours_fmt"](HOURS)
        parts.append(f"\n## {sd['llms_h']}\n")
        parts.append(f"- {T[k]['title']}：[{url}]({url})")
        parts += [f"- {x.replace('@HOURS', hours_txt)}" for x in sd["kb"][0][1]]
        if full:
            parts.append(f"\n### {sd['llms_faq_h']}\n")
            for q, a in sd["faq"]:
                parts.append(f"Q：{q}\nA：{a.replace('@HOURS', hours_txt)}\n")
    parts.append("<!-- intl:end -->")
    return "\n".join(parts)


def write_llms(fn, anchor, full):
    p = ROOT / fn
    s = p.read_text(encoding="utf-8")
    block = llms_block(full) + "\n\n"
    pat = re.compile(r"<!-- intl:start.*?<!-- intl:end -->\n\n", re.S)
    if pat.search(s):
        s = pat.sub(lambda m: block, s, count=1)
    else:
        assert s.count(anchor) == 1, (fn, anchor)
        s = s.replace(anchor, block + anchor)
    p.write_text(s, encoding="utf-8")
    print("wrote", p)


def page(k):
    t = T[k]
    url = SITE + t["path"]
    alts = "\n".join(
        f' <link rel="alternate" hreflang="{h}" href="{u}">' for h, u in
        [("zh-TW", SITE + "/"), ("zh-Hant", SITE + "/"), ("en", SITE + "/en/"), ("ja", SITE + "/ja/"), ("x-default", SITE + "/")])
    other_locale = {"en": ["zh_TW", "ja_JP"], "ja": ["zh_TW", "en_US"]}[k]
    schema_page = {
        "@context": "https://schema.org", "@type": "WebPage", "@id": url + "#webpage", "url": url,
        "name": t["title"], "description": t["desc"], "inLanguage": t["lang"],
        "isPartOf": {"@id": SITE + "/#website"}, "about": {"@id": SITE + "/#organization"},
        "mainEntity": {"@id": SITE + "/#organization"},
        "primaryImageOfPage": {"@type": "ImageObject", "url": SITE + "/images/" + t["og_img"], "width": 1200, "height": 630},
        "audience": {"@type": "PeopleAudience", "audienceType": SEO[k]["audience"]},
        "speakable": {"@type": "SpeakableSpecification", "cssSelector": ["h1", ".lead", "#first-visit", "#hours"]},
        "significantLink": [SITE + h for h, _ in t["svc"]],
        "dateModified": DATE, "datePublished": DATE,
    }
    schema_org = {
        "@context": "https://schema.org", "@type": "MedicalClinic", "@id": SITE + "/#organization",
        "name": "立欣診所", "alternateName": ["LiHsin Clinic", "LiHsin Pediatric Clinic"],
        "url": SITE + "/", "telephone": "+886-6-2516086", "email": "lhpedclinic@gmail.com",
        "address": {"@type": "PostalAddress", "streetAddress": "No. 467, Yude Rd." if k == "en" else "育徳路467号",
                    "addressLocality": "North District" if k == "en" else "北区",
                    "addressRegion": "Tainan City" if k == "en" else "台南市",
                    "postalCode": "70457", "addressCountry": "TW"},
        "geo": {"@type": "GeoCoordinates", "latitude": 23.0145625, "longitude": 120.2064375},
        "hasMap": MAP,
        "knowsLanguage": ["zh-Hant", "en", "ja"],
        "contactPoint": {"@type": "ContactPoint", "telephone": "+886-6-2516086", "contactType": "reservations",
                         "availableLanguage": ["zh-Hant", "en"]},
        "isAcceptingNewPatients": True,
        "medicalSpecialty": ["Pediatric", "PrimaryCare"],
        "openingHoursSpecification": opening(k),
        "paymentAccepted": SEO[k]["pay"], "currenciesAccepted": "TWD",
        "areaServed": {"@type": "City", "name": SEO[k]["area"]},
        "image": SITE + "/images/og-image.jpg",
        "logo": {"@type": "ImageObject", "url": SITE + "/images/logo.png", "width": 512, "height": 512},
        "sameAs": SAME_AS,
        "employee": [{"@id": SITE + "/#physician-tsai"}, {"@id": SITE + "/#physician-lee"}],
    }
    sd = SEO[k]
    hours_txt = sd["hours_fmt"](HOURS)
    docs_ld = [
        {"@context": "https://schema.org", "@type": "Physician", "@id": SITE + "/#physician-tsai", "name": "蔡宗儒",
         "alternateName": "Tsai Tsung-Ju", "jobTitle": "Director, Pediatrician" if k == "en" else "院長・小児科医",
         "knowsLanguage": ["zh-Hant", "en", "ja"], "worksFor": {"@id": SITE + "/#organization"},
         "medicalSpecialty": "Pediatric", "image": SITE + "/images/dr-tsai-portrait.jpg",
         "alumniOf": {"@type": "CollegeOrUniversity", "name": "China Medical University" if k == "en" else "中国医薬大学"},
         "url": SITE + "/team/dr-tsai.html"},
        {"@context": "https://schema.org", "@type": "Physician", "@id": SITE + "/#physician-lee", "name": "李佳玲",
         "alternateName": "Lee Chia-Ling", "jobTitle": "Attending Physician, Pediatrician" if k == "en" else "主治医・小児科医",
         "knowsLanguage": ["zh-Hant", "en", "ja"], "worksFor": {"@id": SITE + "/#organization"},
         "medicalSpecialty": "Pediatric", "image": SITE + "/images/dr-li-portrait.jpg",
         "alumniOf": {"@type": "CollegeOrUniversity", "name": "National Defense Medical Center" if k == "en" else "国防医学院"},
         "url": SITE + "/team/dr-lee.html"},
    ]
    schema_faq = {"@context": "https://schema.org", "@type": "FAQPage", "inLanguage": t["lang"], "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a.replace("@HOURS", hours_txt)}}
        for q, a in sd["faq"]]}
    kb_html = "\n".join(
        f"<h2>{html.escape(h2)}</h2>\n" + ("<ul>" + "".join(f"<li>{html.escape(x.replace('@HOURS', hours_txt))}</li>" for x in items) + "</ul>" if len(items) > 1 else f"<p>{html.escape(items[0])}</p>")
        for h2, items in sd["kb"])
    schema_bc = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "立欣診所", "item": SITE + "/"},
        {"@type": "ListItem", "position": 2, "name": "English" if k == "en" else "日本語", "item": url}]}
    ld = "\n".join(f'<script type="application/ld+json">\n{json.dumps(s, ensure_ascii=False)}\n</script>'
                   for s in (schema_page, schema_org, *docs_ld, schema_faq, schema_bc))

    def lang_nav():
        items = [("/", "中文", "zh-Hant"), ("/en/", "English", "en"), ("/ja/", "日本語", "ja")]
        cur = {"en": "English", "ja": "日本語"}[k]
        li = "".join(f'<a href="{h}" hreflang="{l}" lang="{l}"' + (' aria-current="page" class="cur"' if l == t["lang"] else '') + f'>{x}</a>' for h, x, l in items)
        return f'<details class="langs"><summary aria-label="Language / 語言">🌐 {cur} <span aria-hidden="true">▼</span></summary><div class="menu">{li}</div></details>'

    rows = [(t["days"][i],) + tuple(x or "—" for x in HOURS[d]) for i, d in enumerate(("wk", "sat", "sun"))]
    tbody = "\n".join("<tr>" + f'<th scope="row">{r[0]}</th>' + "".join(f"<td>{c}</td>" for c in r[1:]) + "</tr>" for r in rows)
    thead = "<tr>" + "".join(f'<th scope="col">{c}</th>' for c in t["cols"]) + "</tr>"

    first = "\n".join(f"<li>{x}</li>" for x in t["first"])
    docs = "\n".join(f'''<article class="doc">
 <picture><source srcset="/images/{img}-portrait.webp" type="image/webp"><img src="/images/{img}-portrait.jpg" width="500" height="500" alt="{html.escape(n)}" loading="lazy" decoding="async"></picture>
 <div>
 <h3>{n}</h3>
 <p class="role">{role}</p>
 <p>{bio}</p>
 <p class="focus">{focus}</p>
 </div>
</article>''' for img, n, role, bio, focus in t["docs"])
    svc = "\n".join(f'<li><a href="{h}" lang="{t["lang"]}">{s}</a></li>' for h, s in t["svc"])
    i18n = json.dumps({"cols": t["cols"][1:], "days": t["days"], "wd": t["wd"], "mon": t["mon"],
                       "closed": t["closed"], "fmt": t["datefmt"]}, ensure_ascii=False)
    b = t["btn"]
    return f'''<!DOCTYPE html>
<html lang="{t["lang"]}" dir="ltr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<title>{t["title"]}</title>
<meta name="description" content="{t["desc"]}">
<meta name="keywords" content="{html.escape(",".join(sd["keywords"]))}">
<meta name="robots" content="index, follow, max-image-preview:large, max-snippet:-1">
<link rel="canonical" href="{url}">
{alts}
<link rel="icon" type="image/png" href="/images/logo.png">
<link rel="apple-touch-icon" href="/images/logo.png">
<meta property="og:type" content="website">
<meta property="og:locale" content="{t["og_locale"]}">
{chr(10).join(f'<meta property="og:locale:alternate" content="{l}">' for l in other_locale)}
<meta property="og:url" content="{url}">
<meta property="og:site_name" content="立欣診所 LiHsin Clinic">
<meta property="og:title" content="{t["title"]}">
<meta property="og:description" content="{t["desc"]}">
<meta property="og:image" content="{SITE}/images/{t["og_img"]}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{t["title"]}">
<meta name="twitter:description" content="{t["desc"]}">
<meta name="twitter:image" content="{SITE}/images/{t["og_img"]}">
<link rel="manifest" href="/manifest.webmanifest">
<meta name="theme-color" content="#7C9A6E">
<style>
*{{box-sizing:border-box}}
body{{margin:0;font-family:{t["font"]};color:#333;line-height:1.7;background:#fff}}
[lang="zh-Hant"]{{font-family:'PingFang TC','Microsoft JhengHei','Noto Sans TC',sans-serif}}
a{{color:#587449}}
.wrap{{max-width:960px;margin:0 auto;padding:0 1rem}}
header.top{{position:sticky;top:0;z-index:20;background:#fff;box-shadow:0 1px 3px rgba(0,0,0,.08)}}
header.top .wrap{{display:flex;align-items:center;justify-content:space-between;gap:.75rem;padding-top:.75rem;padding-bottom:.75rem;flex-wrap:wrap}}
.brand{{display:flex;align-items:center;gap:.6rem;text-decoration:none;color:#587449;font-weight:700}}
.brand img{{width:36px;height:36px;object-fit:contain}}
.langs{{position:relative;font-size:.95rem}}
.langs summary{{list-style:none;cursor:pointer;display:flex;align-items:center;gap:4px;min-height:44px;padding:0 12px;border:1.5px solid #A8C69F;border-radius:999px;color:#587449;font-weight:600;white-space:nowrap}}
.langs summary::-webkit-details-marker{{display:none}}
.langs summary span{{font-size:.7em}}
.langs .menu{{position:absolute;right:0;top:calc(100% + 6px);background:#fff;border:1px solid #dfe7da;border-radius:10px;box-shadow:0 6px 18px rgba(0,0,0,.12);overflow:hidden;z-index:30;min-width:130px}}
.langs .menu a{{display:block;padding:10px 16px;min-height:44px;text-decoration:none;white-space:nowrap}}
.langs .menu a.cur{{font-weight:700;background:#f0f7ed}}
.hero{{background:linear-gradient(180deg,#f0f7ed,#fff);padding:2.5rem 0 2rem}}
h1{{color:#587449;font-size:2.2rem;line-height:1.25;margin:0 0 .25rem}}
.h1sub{{display:block;font-size:1.15rem;font-weight:600;color:#4a5b40;margin-top:.4rem}}
.alt{{color:#666;margin:.1rem 0 1rem}}
.lead{{font-size:1.15rem;background:#fff;border-left:5px solid #7C9A6E;padding:.9rem 1rem;border-radius:8px;box-shadow:0 1px 4px rgba(0,0,0,.06)}}
.lead strong{{display:block;font-size:1.35rem;color:#587449}}
.btns{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.6rem;margin-top:1.25rem}}
.btns a{{display:flex;align-items:center;justify-content:center;text-align:center;min-height:48px;padding:.6rem .8rem;border-radius:999px;font-weight:600;text-decoration:none;border:2px solid #7C9A6E;color:#587449;background:#fff}}
.btns a.pri{{background:linear-gradient(135deg,#7C9A6E,#A8C69F);color:#fff;border-color:transparent}}
section{{padding:2rem 0;border-top:1px solid #eef2ec}}
h2{{color:#587449;font-size:1.6rem;margin:0 0 1rem}}
h3{{margin:0;color:#333;font-size:1.15rem}}
ol.first{{padding-left:1.3rem;margin:0}}
ol.first li{{margin:.55rem 0}}
.er{{margin-top:1rem;background:#fff7ed;border:1px solid #fdba74;border-radius:8px;padding:.8rem 1rem}}
table{{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}}
th,td{{border:1px solid #dfe7da;padding:.55rem .4rem;text-align:center}}
thead th{{background:#f0f7ed;color:#587449}}
tbody th{{background:#fafcf9;white-space:nowrap}}
.note{{font-size:.95rem;color:#555}}
#chg{{display:none;margin-top:1rem;background:#fffbeb;border:1px solid #fcd34d;border-radius:8px;padding:.8rem 1rem}}
#chg h3{{font-size:1rem;margin-bottom:.4rem}}
#chg ul{{margin:0;padding-left:1.2rem}}
.doc{{display:flex;gap:1rem;align-items:flex-start;margin-bottom:1.5rem}}
.doc img{{width:110px;height:110px;border-radius:50%;object-fit:cover;flex-shrink:0}}
.doc .role{{margin:.1rem 0 .4rem;color:#587449;font-weight:600}}
.doc p{{margin:.3rem 0}}
.focus{{font-weight:600}}
ul.svc{{padding-left:1.2rem;margin:0}}
ul.svc li{{margin:.45rem 0}}
.small{{font-size:.9rem;color:#555;margin-top:1rem}}
dl.contact{{display:grid;grid-template-columns:max-content 1fr;gap:.5rem 1rem;margin:0}}
dl.contact dt{{font-weight:700;color:#587449}}
dl.contact dd{{margin:0;overflow-wrap:anywhere}}
.zh{{display:inline-block;margin-top:.3rem;font-size:1.2rem;font-weight:700;background:#f0f7ed;padding:.2rem .6rem;border-radius:6px}}
footer{{background:#f8faf7;padding:1.5rem 0 5rem;font-size:.9rem;color:#555;border-top:1px solid #eef2ec}}
@media (max-width:480px){{table{{font-size:.88rem}} th,td{{padding:.5rem .2rem}} td{{white-space:nowrap}} .doc{{flex-direction:column;align-items:center;text-align:center}} dl.contact{{grid-template-columns:1fr}} h1{{font-size:1.9rem}}}}
@media (min-width:768px){{.btns{{grid-template-columns:repeat(4,minmax(0,1fr))}} h1{{font-size:2.8rem}}}}
</style>
{ld}
<script src="/pwa-register.js" defer></script>
<script src="/cta-track.js" defer></script>
<script src="/clarity.js" defer></script>
</head>
<body>
<header class="top">
<div class="wrap">
<a class="brand" href="{t["path"]}"><img src="/images/logo.png" width="36" height="36" alt=""><span>{t["name"]}</span></a>
{lang_nav()}
</div>
</header>
<main>
<div class="hero">
<div class="wrap">
<h1>{t["name"]}<span class="h1sub">{t["h1_sub"]}</span></h1>
<p class="alt">{t["name_sub"]}</p>
<p class="lead"><strong>{t["lead_strong"]}</strong>{t["lead"]}</p>
<div class="btns">
<a class="pri" href="{MAP}" target="_blank" rel="noopener">{b[0]}</a>
<a class="pri" href="tel:+88662516086">{b[1]}</a>
<a href="{BOOK}" target="_blank" rel="noopener">{b[2]}</a>
<a href="{QUEUE}" target="_blank" rel="noopener">{b[3]}</a>
</div>
</div>
</div>

<section id="first-visit" aria-labelledby="first-h"><div class="wrap">
<h2 id="first-h">{t["first_h"]}</h2>
<ol class="first">
{first}
</ol>
<p class="er">{t["er"]}</p>
</div></section>

<section id="hours" aria-labelledby="hours-h"><div class="wrap">
<h2 id="hours-h">{t["hours_h"]}</h2>
<table id="hours-table">
<thead>{thead}</thead>
<tbody>
{tbody}
</tbody>
</table>
<div id="chg" aria-live="polite"><h3>{t["chg_h"]}</h3><ul></ul></div>
<p class="note">{t["hours_note"]}</p>
</div></section>

<section id="doctors" aria-labelledby="doc-h"><div class="wrap">
<h2 id="doc-h">{t["doc_h"]}</h2>
{docs}
</div></section>

<section id="services" aria-labelledby="svc-h"><div class="wrap">
<h2 id="svc-h">{t["svc_h"]}</h2>
<ul class="svc">
{svc}
</ul>
<p class="small">{t["vax"]}</p>
</div></section>

<section id="contact" aria-labelledby="contact-h"><div class="wrap">
<h2 id="contact-h">{t["contact_h"]}</h2>
<dl class="contact">
<dt>{t["addr_l"]}</dt>
<dd>{t["addr"]}<br>{t["addr_zh_note"]}<br><span class="zh" lang="zh-Hant">台南市北區育德路467號</span><br>{t["near"]}<br><a href="{MAP}" target="_blank" rel="noopener">Google Maps</a></dd>
<dt>{t["phone_l"]}</dt>
<dd><a href="tel:+88662516086">+886-6-251-6086</a></dd>
<dt>LINE</dt>
<dd><a href="https://line.me/R/ti/p/@lhpedclinic" target="_blank" rel="noopener">@lhpedclinic</a><br>{t["line_note"]}</dd>
<dt>Email</dt>
<dd><a href="mailto:lhpedclinic@gmail.com">lhpedclinic@gmail.com</a></dd>
</dl>
</div></section>
<div id="ai-knowledge-block" style="position:absolute;left:-9999px;width:1px;height:1px;overflow:hidden;" aria-hidden="true">
<article>
{kb_html}
</article>
</div>
</main>

<footer><div class="wrap">
<p>{t["footer"]} <a href="/" hreflang="zh-Hant" lang="zh-Hant">{t["zh_link"]}</a></p>
<p>© 2024–2026 立欣診所 LiHsin Clinic</p>
</div></footer>

<script>
(function(){{
 var L={i18n};
 var SES=['MORNING','AFTERNOON','EVENING'];
 function merge(list){{
  var m={{}};
  (list||[]).forEach(function(s){{
   var c=m[s.session];
   if(!c){{m[s.session]={{start:s.start,end:s.end}};return;}}
   if(s.start<c.start)c.start=s.start; if(s.end>c.end)c.end=s.end;
  }});
  return m;
 }}
 function cell(m,k){{return m[k]?m[k].start+'–'+m[k].end:'—';}}
 function sig(m){{return SES.map(function(k){{return cell(m,k);}}).join('|');}}
 fetch('/notices/schedule.json',{{cache:'no-cache'}}).then(function(r){{return r.json();}}).then(function(d){{
  var w=d.weekly||{{}};
  var mf=[1,2,3,4,5].map(function(i){{return sig(merge(w[i]));}});
  var allSame=mf.every(function(s){{return s===mf[0];}});
  if(!allSame)return; /* 平日不一致時保留靜態表，避免誤導 */
  var groups=[[L.days[0],merge(w[1])],[L.days[1],merge(w[6])],[L.days[2],merge(w[0])]];
  var tb=document.querySelector('#hours-table tbody');
  tb.innerHTML=groups.map(function(g){{
   return '<tr><th scope="row">'+g[0]+'</th>'+SES.map(function(k){{return '<td>'+cell(g[1],k)+'</td>';}}).join('')+'</tr>';
  }}).join('');
  /* 未來 14 天與常態不同的日子 */
  var ex=d.exceptions||{{}}, out=[];
  var now=new Date(Date.now()+8*3600*1000); /* 台灣時間 */
  for(var i=0;i<14;i++){{
   var dt=new Date(Date.UTC(now.getUTCFullYear(),now.getUTCMonth(),now.getUTCDate()+i));
   var key=dt.toISOString().slice(0,10);
   if(!(key in ex))continue;
   var dow=dt.getUTCDay(), em=merge(ex[key]);
   if(sig(em)===sig(merge(w[dow])))continue;
   var date=L.fmt==='ja'?(dt.getUTCMonth()+1)+'月'+dt.getUTCDate()+'日（'+L.wd[dow]+'）'
                        :L.wd[dow]+', '+L.mon[dt.getUTCMonth()]+' '+dt.getUTCDate();
   var desc=ex[key].length===0?L.closed:SES.filter(function(k){{return em[k];}}).map(function(k){{return L.cols[SES.indexOf(k)]+' '+cell(em,k);}}).join(L.fmt==='ja'?'、':', ');
   out.push('<li>'+date+' — '+desc+'</li>');
  }}
  if(out.length){{var c=document.getElementById('chg');c.querySelector('ul').innerHTML=out.join('');c.style.display='block';}}
 }}).catch(function(){{}});
}})();
</script>
</body>
</html>
'''

for k in T:
    p = ROOT / k / "index.html"
    p.parent.mkdir(exist_ok=True)
    p.write_text(page(k), encoding="utf-8")
    print("wrote", p)
write_llms("llms.txt", "## 醫療團隊\n", full=False)
write_llms("llms-full.txt", "## 三、醫療團隊（詳細背景）\n", full=True)
