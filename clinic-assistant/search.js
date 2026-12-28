/* 立欣診所「線上小幫手」回覆引擎 v1（2026-09-24）
   ------------------------------------------------------------
   純前端、不連任何語言模型：先依知識庫正本的系統指示做規則分流（急症 → 費用 →
   個別病情 → 代辦 → 消歧義 → 門診時間 → 聯絡資訊），其餘才在 FAQ 裡檢索，
   回覆的每一句都來自 /clinic-assistant/knowledge.json（internal/tools/build_assistant_kb.py 產生）
   或本檔的固定句。家長輸入的文字只在這個瀏覽器分頁的記憶體裡比對，不送出、不儲存。
   測試：node internal/tools/test_assistant.mjs
   ============================================================ */

const CONTACT = '請來電 06-2516086 或加 LINE @lhpedclinic 詢問。';
// 系統指示第 15 條逐字
const HOURS_NOTE = '實際門診時間以官網 https://lhpedclinic.com.tw 公告為準，建議來電或 LINE 確認。';
// 系統指示第 20 條
const HOLIDAY_NOTE = '國定假日、連假、颱風天門診可能調整，請以診所最新公告或 LINE @lhpedclinic 為準。';
// 系統指示第 12 條
const COVID_NOTE = '提醒：本院沒有提供新冠疫苗；「左流右新」是疾管署的共同接種政策說明。';
const COVID = /新冠疫苗|covid19疫苗|covid疫苗|左流右新|莫德納|輝瑞|諾瓦瓦克斯/;
// 系統指示第 11 條四但書
const VACCINE_NOTE = '接種提醒：適用對象與劑次依原廠仿單記載，由醫師評估；現貨與到貨情形請先來電或 LINE 確認。發燒或急性疾病期應暫緩接種，有禁忌者不接種。';
const MAPS = 'https://www.google.com/maps/search/?api=1&query=立欣診所+台南市北區育德路467號';
const LINE_URL = 'https://line.me/R/ti/p/@lhpedclinic';
const DAY = ['日', '一', '二', '三', '四', '五', '六'];
const SESSION = { MORNING: '上午', AFTERNOON: '下午', EVENING: '晚上' };

// ── 正規化：全半形、同義字，兩邊（題庫與提問）走同一套 ──
const SYNONYMS = [
  [/臺/g, '台'], [/星期|禮拜/g, '週'], [/週天/g, '週日'], [/預防針/g, '疫苗'],
  [/小朋友|小孩子|小孩|孩童|兒童|小兒/g, '孩子'], [/醫生/g, '醫師'], [/幾號/g, '幾號'],
  // 台語／口語問法（院長 2026-11-30 核可）；「燒」「嗽」太短會誤判（燒燙傷），不做
  [/掛號愛按怎/g, '怎麼預約'], [/按怎|安怎/g, '怎麼'], [/愛?偌濟錢|愛偌濟|幾箍(?:錢|銀)?|外濟錢/g, '多少錢'],
  [/足貴|傷貴|真貴|蓋貴/g, '太貴'], [/佇(?:佗位|叨位|哪)/g, '在哪裡'], [/囡仔|囝仔|細漢仔/g, '孩子'], [/紅?嬰仔/g, '寶寶'],
  [/今仔日有看無|有開無/g, '今天有看診嗎'], [/咧燒/g, '發燒'], [/咧嗽/g, '咳嗽'],
  // 異體寫法（2026-12-07e；與 core.py 逐字相同）
  [/汗疱疹|汗泡疹/g, '汗皰疹'],
  // 麻腮風＝MMR（院長核可「兩種三合一疫苗」批；與 core.py 逐字相同）
  [/麻腮風|麻風腮/g, 'mmr'],
];
export function normalize(s) {
  let t = String(s || '').normalize('NFKC').toLowerCase();
  for (const [re, to] of SYNONYMS) t = t.replace(re, to);
  return t.replace(/[^\p{L}\p{N}]/gu, '');
}
// 檢索專用：拿掉問句虛詞，避免「可以帶寵物嗎」靠「可以帶」配到不相干的題目
const FILLER = /請問|多少|可以|可不可以|能不能|什麼|怎麼|要不要|需要|是不是|會不會|有沒有|一定|還是|如果|你們|立欣診所|[嗎呢啊吧喔嗯的了]/g;
const TOPIC = [
  [/長不高|太矮|矮小|身高不夠/g, '身高'], [/什麼時候|什麼情況|哪些情況|哪種情況|何時/g, '何時'],
  [/看醫師|給醫師看|就診/g, '就醫'], [/(?:掛|送|看|去|跑)急診/g, '急診'],
  [/差在哪裡?|差別在哪裡?|差別|差異|有什麼不同|有何不同|哪裡不同|有什麼不一樣|不一樣/g, '差異'], [/針劑/g, '打針'],
  // 家長口語問法 → 題庫用詞（只影響檢索，不改回覆文字）
  [/有沒有用|有用嗎|有沒有效果?|有效嗎|有效果嗎/g, '效果'],
  [/(?:晚上|夜裡|夜間|睡覺|睡前)(?:一直)?咳/g, '半夜咳'],
  [/咳嗽(?:很久|好久|不停|不止|都不好|不會好|不好)/g, '咳嗽久咳'], [/咳(?:很久|好久|不停|不止|都不好|不會好|不好)|一直咳/g, '久咳'],
  [/(?:要|需要)帶(?:健保卡|證件|哪些東西|哪些)/g, '要帶'],
  [/(?:打完|打針後|接種後|打疫苗後)(?:疫苗)?(?:發燒|紅腫|腫起來|腫|痛|不舒服)/g, '疫苗打完注射部位紅腫'],
  [/(?:感冒|生病|發燒|咳嗽|流鼻水)(?:可以|能|可不可以)?(?:打|接種)(?:疫苗|預防針)?/g, '不適合延後接種'],
  [/同時打|同時接種|同一天打|同一天接種|一起打|一起接種/g, '一起打'],
  [/打(?:兩|2|二)劑/g, '打幾劑'],
  [/(?:試用|試喝)(?:的)?奶粉|奶粉(?:的)?(?:試用|試喝)/g, '配方奶試用罐'],
  [/腸病毒疫苗/g, '腸病毒71型疫苗'],
  [/子宮頸癌疫苗|子宮頸疫苗|人類乳突病毒疫苗/g, 'hpv疫苗'],
  [/流腦/g, '腦膜炎雙球菌'],
  [/鼻涕(?:變)?黃(?:綠)?(?:色)?|綠鼻涕/g, '黃鼻涕'],
  [/黃鼻涕(?:會)?自己(?:會)?好/g, '黃鼻涕抗生素才會好'],
  [/感冒還是過敏|過敏還是感冒/g, '分辨感冒和過敏性鼻炎'],
  [/咳(?:嗽)?(?:了)?好幾天/g, '咳嗽多久沒好'],
  [/(?:欣流|萬剋喘|萬克喘|孟魯司特|montelukast)\S{0,4}?(?:長期|一直|每天|天天)(?:吃|用|使用|服用)|(?:長期|一直|每天|天天)(?:吃|用|使用|服用)\S{0,2}?(?:欣流|萬剋喘|萬克喘|孟魯司特|montelukast)/gi, '欣流每天吃來保養'],
  [/(?:欣流|萬剋喘|萬克喘|孟魯司特|montelukast)\S{0,6}?(?:幻覺|幻聽|幻視|夢遊|惡夢|噩夢|做夢|作夢|睡不好|失眠|抽動|注意力|情緒|易怒|脾氣|焦慮|憂鬱|自殺|行為改變)|(?:幻覺|幻聽|幻視|夢遊|惡夢|噩夢|做夢|作夢|睡不好|失眠|抽動|注意力|情緒|易怒|脾氣|焦慮|憂鬱|自殺|行為改變)\S{0,6}?(?:欣流|萬剋喘|萬克喘|孟魯司特|montelukast)/gi, '欣流副作用'],
  [/(?:萬剋喘|萬克喘)(?!\S{0,3}欣流)/g, '欣流'],
  [/(?:瘦瘦針|減肥針|減重打針|減重針劑?|猛健樂|週纖達|glp-?1)\S{0,8}?(?:復胖|胖回來|變胖|又胖)|停(?:藥|針|打)\S{0,4}?(?:復胖|胖回來|變胖|又胖)/gi, '減重會不會復胖'],
  [/(?:瘦瘦針|減肥針|減重打針|減重針劑?|猛健樂|週纖達|glp-?1)\S{0,6}?(?:視力|看不清楚?|視線|失明|眼睛|視神經)|(?:視力|看不清楚?|失明|眼睛|視神經)\S{0,6}?(?:瘦瘦針|減肥針|減重打針|減重針劑?|猛健樂|週纖達|glp-?1)/gi, '減重打針可能影響視力'],
  [/(?:瘦瘦針|減肥針|減重打針|減重針劑?|猛健樂|週纖達)(?:要|需要|可以|能|該|會)?(?:不要)?(?:停藥|停針|停掉|停打|停(?=嗎|呢|$))(?!\S{0,4}胖)/g, '減重打針正在用藥要停'],
  [/瘦瘦針|減肥針|減重針(?!劑)|猛健樂/g, 'glp1減重針劑'],
  [/擦類固醇(?!藥膏)/g, '類固醇藥膏'],
  [/吃雞蛋/g, '吃蛋'],
  [/講話/g, '說話'],
  [/太胖|過胖|很胖|體重太重|體重過重|過重/g, '肥胖'],
  [/怎麼吃(?:才)?不(?:會)?(?:變)?胖|吃不胖/g, '怎麼吃'],
  [/尿尿會痛|尿尿痛|尿尿刺痛|小便會痛|小便痛|解尿痛/g, '泌尿道感染'],
  [/帶什麼藥|帶哪些藥|要帶藥|帶藥/g, '備用藥'],
  [/回學校|去學校|上課|回幼兒園|去幼兒園|上幼兒園|回托嬰中心|去托嬰中心|回托嬰|去托嬰|上學/g, '上學'],
  [/(?:要)?隔離(?:多久|幾天)?/g, '傳染多久'],
  [/院長是誰|醫師是誰|有幾位醫師/g, '有哪些醫師'],
  [/被(?:貓狗|狗狗|貓咪|狗|貓)(?=咬|抓)/g, '被貓狗'],
  [/帶(?:狗狗|狗|貓咪|貓|毛小孩)/g, '帶寵物'],
  [/linepay|街口支付|街口|applepay|悠遊付|電子支付/g, '行動支付'],
  [/艾沛兒|abrysvo/g, '孕婦rsv疫苗'],
  [/欣剋融|arexvy/g, '長輩rsv疫苗'],
  [/(?:別家|別間|外面|外院|他院|其他(?:的)?(?:醫院|診所)|大醫院|急診)(?=縫|開刀|手術)/g, '別的醫院'],
  [/醫學美容|美容手術|美容整形|美容/g, '醫美'],
  [/(?:在|來|到)(?:這裡|這邊)(?=拆)/g, '到'],
];
const searchKey = (s) => {
  let t = normalize(s);
  for (const [re, to] of TOPIC) t = t.replace(re, to);
  return t.replace(FILLER, '');
};
const grams = (s) => {
  const out = [];
  for (let i = 0; i < s.length - 1; i++) out.push(s.slice(i, i + 2));
  return out;
};

// ── 規則分流用的字詞（對 normalize 後的字串比對）──
const URGENT = /呼吸困難|呼吸急促|呼吸很喘|很喘|喘不過氣|一陣一陣大哭|陣發性哭鬧|果醬便|果醬樣血便|果醬(?:色|狀|樣|般|一樣)?的?(?:血|黏液|大便|便便|便(?!利|宜|當))|(?:大便|便便|血便|糞便|排便).{0,6}果醬|綠色嘔吐|吐綠色|膽汁|呼吸很快|呼吸變快|胸口凹陷|胸凹|肋骨凹陷|鼻翼搧動|呻吟|呼吸暫停|嘴唇發紫|嘴唇發黑|臉色發白|臉色發青|發紺|叫不醒|意識不清|意識改變|昏迷|昏倒|抽搐|痙攣|抽筋不停|發燒.{0,8}抽筋|抽筋.{0,8}發燒|眼睛上吊|持續嘔吐|一直吐|脫水|尿不出來|大量出血|血流不止|好喘|超喘|喘得很厲害|喘到|呼吸好快|呼吸太快|呼吸很急|說不出話|說話說不完整|嘴唇.{0,3}紫|嘴唇.{0,3}黑|臉色.{0,3}(?:紫|灰|青)|(?:肋骨|鎖骨|胸口|胸骨).{0,4}凹|臉色蒼白.{0,8}(?:哭|吐)|(?:哭|吐).{0,8}臉色蒼白|吐.{0,3}黃綠|黃綠色.{0,3}吐|呼吸.{0,3}停|停止呼吸|肚子.{0,4}一縮一縮|一縮一縮.{0,8}呼吸|呼吸.{0,4}用力|用力.{0,2}呼吸|呼吸.{0,3}費力|點頭呼吸|小時.{0,4}(?:沒|無)尿|沒有尿(?!布)|(?:3個月以下|三個月以下|未滿3個月|未滿三個月|[123一二三兩]個月大|新生兒|出生.{0,3}[天週]).{0,12}發燒|自殺|想死|不想活|輕生|傷害自己|自殘|自傷|割腕|cantbreathe|cannotbreathe|notbreathing|troublebreathing|difficultybreathing|strugglingtobreathe|bluelips|turningblue|unconscious|unresponsive|wontwakeup|seizure|convulsion|isfitting|havingafit|bleedingheavily|wontstopbleeding|suicide|killmyself|wanttodie|hurtmyself|(?:newborn|[123](?:month|mo)s?old).{0,20}(?:fever|temperature)|息ができない|呼吸が苦しい|息が苦しい|唇が紫|意識がない|意識がおかしい|反応がない|起きない|けいれん|ひきつけ|出血が止まらない|死にたい|自分を傷つけ|(?:新生児|生後[123一二三]か?ヶ?月).{0,12}(?:熱|発熱)/;
const SELFHARM = /自殺|想死|不想活|輕生|傷害自己|自殘|自傷|割腕|suicide|killmyself|wanttodie|hurtmyself|死にたい|自分を傷つけ/;
const SOON = /高燒持續|高燒不退|燒不退|退燒後.{0,6}(?:活力|精神)|活力.{0,4}變差|精神.{0,4}變差|吃喝.{0,6}減少|喝.{0,4}(?:很少|變少)|尿量.{0,6}減少|尿.{0,2}變少|嗜睡|肌躍|心跳加快/;
const PRICE = /費用|價格|多少錢|價錢|折扣|收費|價位|要錢嗎|免費嗎|自費多少|掛號費|部分負擔|費多少/;
const PRICE_G = new RegExp(PRICE.source, 'g');
// 門診收費（系統指示第 5 條唯一例外，院長 2026-09-24 核可）：掛號費／部分負擔／押單費／診斷書可給金額
const FEE = /掛號費|部分負擔|收費標準|收費表|看診.{0,4}(?:多少錢|費用|要錢|收多少)|看(?:一次|病|醫師|醫生).{0,4}(?:多少錢|費用|收多少)|押單|(?:沒帶|忘記帶|忘了帶|未帶).{0,3}健保卡|健保卡.{0,4}(?:沒帶|忘記|忘了)|診斷書|慢性處方|慢箋|福保|自費看診|自費掛號/;
const STATUTORY_COPAY_PATH = '/health/nhi-copayment.html';
// 健保部分負擔細節問法（藥費級距、慢箋、兒童、免部分負擔、大醫院）→ 部分負擔衛教文 FAQ，不給收費表（院長 2026-11-19）
const COPAY = /(?:藥|怎麼算|計算|級距|上限|最多|慢箋|慢性處方|連續處方|醫院|醫學中心|免|小孩|孩子|兒童|幾歲|為什麼).{0,12}部分負擔|部分負擔.{0,12}(?:藥|怎麼算|計算|級距|上限|最多|慢箋|慢性處方|連續處方|醫院|醫學中心|免|小孩|孩子|兒童|幾歲|為什麼)/;
const OTHER_FEES = '自費疫苗、快篩、減重等項目的費用，可以直接輸入項目名稱查詢（例如「水痘疫苗多少錢」）；其他自費項目' + CONTACT;
// 自費價目（院長 2026-10-05；系統指示第 5 條例外二）：規則與回覆都在 knowledge.json 的 prices（由 internal/AI客服_自費價目.json 產生）。
// 閘門：有問價格才查；含「公費」不查；疫苗問「免費／要錢嗎」不查（交給下面的公費／自費疫苗掛號費規則）。
const PRICE_ASK = /多少|錢|費|價|付|幾元|幾塊/;
const FREE_ASK = /免費|要錢嗎|要收費嗎/;
// 單純接種公費疫苗只收掛號費（院長 2026-09-24）
const PUBLIC_VAX = /公費.{0,10}(?:疫苗|流感|接種|打針)|(?:疫苗|流感).{0,10}公費/;
// 單純接種自費疫苗不另收掛號費（院長 2026-09-24）；疫苗本身金額仍轉人工
const SELF_VAX = /自費.{0,10}(?:疫苗|流感|接種|打針)|(?:疫苗|流感).{0,10}自費/;
// 單純做成人預防保健或回診看其報告不另收掛號費（院長 2026-09-26；官網可見層不寫）
const CHECKUP = /成人健檢|公費健檢|成人預防保健|成人.{0,4}健康檢查/;
const CHILD = /兒童|小孩|孩子|寶寶|嬰兒|幼兒|小朋友/;
const MONEY = /多少|錢|費|免費|收費|付/;
const DOSE = /吃什麼藥|要吃藥嗎|^(?=[\s\S]*藥)[\s\S]*吃多少|^(?![\s\S]*(?:熱量|大卡|卡路里|蛋白質|堅果|花生|腰果|杏仁|開心果|水果|零食))[\s\S]*吃多少|劑量|幾cc|幾毫升|幾ml|幫.{0,4}(?:看|判讀)報告|我的報告|報告.{0,6}正常嗎|數值.{0,4}正常嗎/;
const SUITABLE = /(?:我|孩子|我家|兒子|女兒|寶寶|老大|老二|他|她).{0,10}(?:氣喘|過敏|免疫|吃藥|用藥|吃過|感冒|發燒|咳嗽|生病|早產|蠶豆|癲癇|心臟|懷孕|抗生素|克流感|流感藥|剛打|打過).{0,12}(?:可以|能不能|可不可以|能|適合).{0,6}(?:打|接種)/;
const ACTION = /(?:幫我|替我|幫忙|可以幫).{0,6}(?:預約|掛號|取消|改期|改時間|查)|我的.{0,4}(?:預約|號碼|號次|未到)|排第幾|還要等多久|還要等幾|還有名額|還有位子|有沒有名額|可以插號|提前看/;
const LATE = /遲到|沒趕上|來不及|趕不上/;
// 流感疫苗預購（院長 2026-09-27；官網可見層不寫）：保留到效期、不退費只能轉讓、鼻噴不適合退差額
// 公費流感疫苗當日品牌／指定／預約保留：回首頁公告⑧（院長 2026-10-03：品牌依當日配給、LINE「流感疫苗資訊」查、恕無法指定品牌、預約或保留）
const PUBLIC_FLU = /公費.{0,12}(?:流感|疫苗|打)|(?:流感|疫苗).{0,12}公費/;
const BRAND_ASK = /品牌|牌子|廠牌|哪一?牌|哪[一個]?家|什麼疫苗|哪一?支|指定|選牌|挑|預約|預購|預定|預訂|保留|留(?:一|給|著)/;
const PREORDER = /預購|預定|預訂|訂了.{0,6}疫苗|先付.{0,4}錢/;
// 鼻噴（能伏鼻）本季已售完（院長 2026-10-17）：問還有沒有、打不打得到、預購的第 2 劑 → 直接回鼻噴頁售完題。
// 先於預購規則與現貨分流；不含現貨字詞的鼻噴問題（費用、適合性、預購退費）照舊。下一季到貨時移除本條、NASAL_STOCK 與 PIN_NASAL_SOLDOUT。
const NASAL = /鼻噴|噴鼻|能伏鼻|flumist/;
const NASAL_STOCK = /現貨|庫存|有貨|沒貨|缺貨|剩幾|到貨|打得到|還有嗎|還有沒有|還有貨|售完|賣完|賣光|沒有了|補貨|進貨/;
// 自費流感針劑還有沒有貨（院長 2026-12-01）：問品名＋現貨字詞（NASAL_STOCK）→ 直接回該品項價目句（價目內已寫庫存狀態，不新增文字）；
// 只問廠商（東洋／GSK／賽諾菲）＋流感 → 回五款清單。庫存異動只改 AI客服_自費價目.json，本條不必動。
const FLU_BRAND = /伏流感|fluarix|輔流威護|flucelvax|菲流達|vaxigrip|輔流禦|fluad/;
const FLU_VENDOR = /東洋|gsk|葛蘭素|賽諾菲|sanofi/;
// 「今天公費哪一牌」沒講流感／疫苗，但公費＋牌子在流感季只會是公費流感疫苗
const PUBLIC_BRAND = /公費.{0,8}(?:品牌|牌子|廠牌|哪一?牌)/;
// 疫苗最後施打時間（每日最後一診結束前 1 小時停打）；「疫苗打到幾點」原本會配到夜診題
const VAX_CUTOFF = /(?:疫苗|打針|接種|施打).{0,8}(?:最晚|最後|截止|停止|到幾點|幾點前|幾點以前|幾點後|幾點以後|幾點為止)|(?:最晚|最後|截止|停止|幾點).{0,8}(?:疫苗|打針|接種|施打)/;
// 打流感疫苗要帶什麼：學生（補接種通知單＋健保卡）與 6 個月至入學前（健保卡＋兒童健康手冊）分流
const FLU_DOCS = /流感.{0,12}(?:帶什麼|要帶|攜帶|帶哪些|準備什麼|什麼證件|證件)|(?:帶什麼|要帶|攜帶|帶哪些|準備什麼|什麼證件|證件).{0,12}流感/;
const STUDENT = /學生|國小|國中|高中|高職|小學|補接種/;
// 5-0a 直接回的官網既有題目：以標題指定，不用 Q 編號（重產題庫時編號會依頁面順序順移；2026-10-05 院長裁示）。
// 標題改了就找不到 → 回 null、交給後面的分流（不會指錯題）；test_assistant.mjs 斷言四題都在。LINE 程式包逐字核對本段。
// 疫苗停打固定回覆（院長 2026-10-08 逐字提供）＋各日最後施打時間（由週班表算：最後一診結束前 1 小時）
const VAX_CUTOFF_REPLY = '您好，因疫苗清點與申報作業，本院於每日最後一診結束前一小時暫停疫苗施打。若需接種疫苗，請於打烊前一小時前到院，謝謝您的配合！';
// 輪狀疫苗的月齡上限（院長 2026-12-28「修正輪狀問法」）：「最晚幾個月要打完」「8 個月怎麼算」問的是月齡，不是每日停打時間；
// 先於 VAX_CUTOFF，直接回官網既有題目。問幾點、星期幾或接種後症狀的不走這裡。
const ROTA_AGE = /^(?=.*輪狀)(?=.*(?:疫苗|接種|打(?!點滴)))(?!.*(?:幾點|今天|明天|後天|週[一二三四五六日末]|星期|禮拜|發燒|腹瀉|拉肚子|血便|哭鬧|嘔吐|吐|副作用)).*(?:最晚|最遲|截止|幾個月|月齡|年齡|幾週|多大|來不及|超過.{0,6}(?:月|週|歲|時間)|個月.{0,6}(?:怎麼算|如何算|計算|還能|還可以|可以打|能打|能不能|以?內|以?前|打完|當天))/;
const PIN_ROTA_AGE = ['輪狀病毒疫苗幾個月打？有月齡上限嗎？'];
const PIN_CUTOFF = ['週六、週日或夜診時段可以接種疫苗嗎？', '打疫苗需要預約嗎？要先確認有沒有貨嗎？'];
const PIN_FLU_DOCS = ['打流感疫苗要預約嗎？可以直接現場掛號嗎？當天要帶什麼？', '國小到高中職學生要打公費流感疫苗，需要帶什麼？'];
const PIN_FLU_DOCS_STUDENT = ['國小到高中職學生要打公費流感疫苗，需要帶什麼？', '打流感疫苗要預約嗎？可以直接現場掛號嗎？當天要帶什麼？'];
// 部分負擔題的主題詞：問句與題目同時命中的組數多者先答（院長 2026-11-19；core.PINS 同名逐字核對）
const COPAY_TOPICS = ['慢箋|慢性處方|連續處方', '小孩|孩子|兒童|幾歲|寶寶|未滿', '醫院|醫學中心', '免', '為什麼|比上次|比較貴|比較多|不一樣', '藥費|藥品|藥|怎麼算|計算|級距|上限|最多'];
const PIN_NASAL_SOLDOUT = ['鼻噴式流感疫苗還有嗎？能伏鼻售完了嗎？'];
// 預約額滿、電話預約（院長 2026-09-24）：只有網路系統一個管道，額滿不加號
const QUOTA = /額滿|滿了|約滿|約不到|沒名額|沒有名額|加號|加掛|還有名額|有沒有名額|還有位子|電話.{0,4}(?:預約|掛號|約)|打電話.{0,6}(?:約|掛)/;
// 現場掛號不能跨診次（院長 2026-09-24）：「早上先掛下午的號」「可以預掛晚診嗎」
const CROSS = /預掛|掛.{0,4}(?:下午|晚上|晚診|午診|早診|明天|明早|下一診)|(?:早上|下午|晚上|晚診|午診|早診|明天|明早)的號|跨診|當診次/;
const STOCK = /現貨|庫存|有貨|剩幾|到貨了嗎|打得到嗎|還有疫苗嗎/;
const HOLIDAY = /颱風|連假|國定假日|過年|春節|除夕|清明|端午|中秋|元旦|跨年/;
const SCHED_WORDS = /看診|門診|有診|開診|休診|休息|有開|開嗎|有沒有開|營業|上班|幾點|醫師在|看嗎|有看|掛號|時間|放假|休假/;
const HOURS_TOPIC = /門診時間|看診時間|營業時間|幾點開|幾點到|幾點看|幾點結束|夜診|晚診|早診|午診|班表|排班|哪天看診|哪幾天/;
const QUEUE = /看診進度|叫號|輪到|到幾號|看到幾號|現在幾號/;
const ADDRESS = /地址|(?:^|[^差別同處題])在哪裡?$|位置|怎麼去|怎麼走|交通|導航|停車/;
const PHONE = /電話|打電話|聯絡|聯繫/;
// 「我再想想」「太貴」（院長 2026-11-30 核可）：不施壓、不提優惠，只說可以請醫師評估，附相關題目。
// 先於第 6 步一般費用；問到具體品項價格的照舊走 5-1 自費價目。LINE core.py 逐字同步（只有結尾聯絡方式不同）。
const HESITATE = /^(?:好的?|嗯|那|ok|喔|了解)?(?:我們?)?(?:先)?(?:再想想|想一想|想想看|再想一下|考慮一下|再考慮(?:一下|看看)?|考慮看看|回去(?:再)?(?:想想|想一下|討論|考慮)|(?:跟|和)(?:家人|老公|老婆|先生|太太)討論(?:一下|看看)?|晚點再說|先不用了?)(?:看看|好了|一下)?(?:謝謝)?$/;
const PRICEY = /太貴|好貴|很貴|有點貴|可以便宜|便宜一?點|算便宜|打折|有沒有折扣|有折扣|降價/;
const HESITATE_HEAD = '好的，不用急著決定。自費項目適不適合、需要幾次，都可以等看診時再和醫師討論；有任何疑問，';
const PRICEY_HEAD = '了解，費用確實是需要考慮的事。是否真的需要、有沒有符合公費資格的選項，可以請醫師評估後再決定。想確認細節，';
const PIN_HESITATE = ['自費疫苗的適用對象與劑數怎麼確定？'];
const PIN_PRICEY = ['自費疫苗的適用對象與劑數怎麼確定？', '立欣診所有成人公費肺炎鏈球菌疫苗嗎？哪些人符合資格？'];

const PERSONAL = /[a-z][12]\d{8}|09\d{8}|我叫|我的名字|名字叫|病歷號|我的生日|生日是|出生日期|出生年月日|我的電話|我的地址|我家地址|我住在/;
/** 提問是否疑似含個資：介面據此不回顯使用者的原句（系統指示第 13、14 條）。 */
export function looksPersonal(question) {
  return PERSONAL.test(normalize(question));
}

// ── 日期（一律台灣時間）──
export function taipeiToday(now = new Date()) {
  return new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Taipei' }).format(now);
}
const toDate = (s) => new Date(s + 'T00:00:00Z');
const fmtDate = (d) => d.toISOString().slice(0, 10);
const addDays = (s, n) => { const d = toDate(s); d.setUTCDate(d.getUTCDate() + n); return fmtDate(d); };
const weekday = (s) => toDate(s).getUTCDay();
const label = (s) => `${+s.slice(5, 7)} 月 ${+s.slice(8)} 日（${DAY[weekday(s)]}）`;

/** 從提問解析出一個日期（YYYY-MM-DD）；沒有日期字樣回 null。 */
export function parseDate(question, today) {
  let q = String(question || '').normalize('NFKC');
  for (const [re, to] of SYNONYMS) q = q.replace(re, to);
  const rel = q.match(/大後天|後天|明天|明日|今天|今日|今晚|今早/);
  if (rel) return addDays(today, { 大後天: 3, 後天: 2, 明天: 1, 明日: 1 }[rel[0]] || 0);
  const md = q.match(/(?<!\d)(1[0-2]|0?[1-9])(?:月|\/|-)(3[01]|[12]\d|0?[1-9])(?:日|號)?(?!\d)/);
  if (md) {
    let y = +today.slice(0, 4);
    const pad = (n) => String(n).padStart(2, '0');
    let d = `${y}-${pad(md[1])}-${pad(md[2])}`;
    if (d < addDays(today, -30)) d = `${y + 1}-${pad(md[1])}-${pad(md[2])}`;
    return fmtDate(new Date(Date.UTC(+d.slice(0, 4), +d.slice(5, 7) - 1, +d.slice(8)))) === d ? d : null;   // 2/30、11/31 等不存在的日期回 null
  }
  const wk = q.match(/(下下|下|這|本)?週([一二三四五六日])/);
  if (wk) {
    const target = DAY.indexOf(wk[2]);
    const mondayIdx = (weekday(today) + 6) % 7;
    if (wk[1] === '下' || wk[1] === '下下') {
      return addDays(today, -mondayIdx + (wk[1] === '下' ? 7 : 14) + (target + 6) % 7);
    }
    return addDays(today, (target - weekday(today) + 7) % 7);
  }
  return null;
}

export function createAssistant(kb) {
  const valid = (r, today) => !r.valid_until || r.valid_until >= today;
  const priceRules = (kb.prices?.rules || []).map((r) => ({ ...r, res: r.all.map((x) => new RegExp(x)), no: r.not ? new RegExp(r.not) : null }));
  // 由上而下第一條 all 全中、not 不中的規則；回 null 表示交給後面的既有分流
  // 3-1b 用：不看是否問價錢，只找品名命中的自費流感疫苗規則
  function fluStockRule(q) {
    if (/公費/.test(q) || !NASAL_STOCK.test(q)) return null;
    if (!FLU_BRAND.test(q) && !(FLU_VENDOR.test(q) && /流感/.test(q))) return null;
    return priceRules.find((x) => x.kind === 'vaccine' && /^F(?:0\d|LU_VAX)$/.test(x.id) && x.res.every((re) => re.test(q)) && !(x.no && x.no.test(q))) || null;
  }
  function priceRule(q) {
    if (/公費/.test(q) || !PRICE_ASK.test(q.replace(/[公自]費/g, ''))) return null;
    const r = priceRules.find((x) => x.res.every((re) => re.test(q)) && !(x.no && x.no.test(q)));
    if (!r || (FREE_ASK.test(q) && (r.kind === 'vaccine' || r.kind === 'ask'))) return null;
    return r;
  }
  const doctors = Object.fromEntries((kb.facts['醫師'] || '').split(/[（(]/)[0].split('、')
    .map((n) => [n.trim()[0], n.trim()]));

  // ── 檢索索引：標題（主）、出自頁名（輔）、答案（BM25 飽和）──
  const docs = kb.faqs.map((r) => {
    const t = searchKey(r.title), a = searchKey(r.answer);
    const tf = new Map();
    for (const g of grams(a)) tf.set(g, (tf.get(g) || 0) + 1);
    return { row: r, title: new Set(grams(t)), page: new Set(grams(searchKey(r.page))), tf, len: a.length, text: t + '|' + a };
  });
  const avgLen = docs.reduce((s, d) => s + d.len, 0) / docs.length;
  const df = new Map();
  for (const d of docs) for (const g of new Set([...d.title, ...d.page, ...d.tf.keys()])) df.set(g, (df.get(g) || 0) + 1);
  const unseen = 0.5 * Math.log(1 + (docs.length + 0.5) / 0.5);
  const idf = (g) => Math.log(1 + (docs.length - (df.get(g) || 0) + 0.5) / ((df.get(g) || 0) + 0.5));

  // strict：同一則回覆已有門診表／聯絡資訊時，只收標題高度相符的題目
  function search(question, today, limit = 5, strict = false) {
    const all = [...new Set(grams(searchKey(question)))];
    const qg = all.filter((g) => df.has(g));
    if (!qg.length) return [];
    // 題庫裡完全沒出現過的字組也算進分母：問的東西題庫沒有，就不硬配
    const total = qg.reduce((s, g) => s + idf(g), 0) + (all.length - qg.length) * unseen;
    const scored = [], phraseHits = [];
    // 短詞退路：只打一個專有名詞（如「補接種通知單」）時，字組多半只出現在答案、不在題目，
    // 會被下方的題目覆蓋門檻濾掉；此時改收題目或答案「逐字含有整個提問」的題目（去虛詞後至少 4 字）
    const phrase = strict ? '' : searchKey(question);
    for (const d of docs) {
      if (!valid(d.row, today)) continue;
      let s = 0, inTitle = 0, anywhere = 0, titleHits = 0;
      for (const g of qg) {
        const w = idf(g), tf = d.tf.get(g) || 0;
        const t = d.title.has(g), p = d.page.has(g);
        const a = tf ? (tf * 2.2) / (tf + 1.2 * (0.25 + 0.75 * d.len / avgLen)) : 0;
        s += w * (2.5 * t + 0.5 * p + 0.6 * a);
        if (t) { inTitle += w; titleHits++; }
        if (t || tf) anywhere += w;
      }
      if (phrase.length >= 4 && d.text.includes(phrase)) phraseHits.push({ row: d.row, score: s / total + (d.row.core ? 0.05 : 0) });
      const titleCov = inTitle / total, cov = anywhere / total;
      if (titleCov < 0.3 && !(cov >= 0.75 && titleCov >= 0.15)) continue;
      if (qg.length >= 3 && titleHits < 2) continue;
      if (strict && titleCov < 0.45) continue;
      scored.push({ row: d.row, score: s / total + (d.row.core ? 0.05 : 0) });
    }
    if (!scored.length) scored.push(...phraseHits);
    scored.sort((a, b) => b.score - a.score);
    const top = scored[0]?.score || 0;
    return scored.filter((h) => h.score >= top * 0.55).slice(0, limit);
  }

  // 顯示前的附註：不改答案原文，只在後面接系統指示要求的提醒
  function present(row) {
    if (row.fee) return row.answer + '\n\n' + OTHER_FEES;
    const pub = publicVaxNote();
    // 健保署法定部分負擔規則可答（院長 2026-11-18 裁示 §4-12 例外，限此頁）；本院收費仍轉人工
    if (PRICE.test(normalize(row.title)) && row.path !== STATUTORY_COPAY_PATH) return '費用依項目與當日狀況不同，' + CONTACT;
    let text = row.answer;
    const all = row.title + row.answer;
    // 日文題（/ja/ 外語頁 FAQ）不接中文提醒：「予防接種」含「接種」會誤觸（2026-12-12）
    const ja = /[\u3041-\u3096\u30a1-\u30fa]/.test(all); // 平假名／片假名字母，不含中文也用的「・」「ー」
    if (!ja && /疫苗|接種/.test(all) && !(/仿單/.test(all) && /醫師評估/.test(all) && /來電|LINE/.test(all) && /暫緩|急性/.test(all))) text += '\n\n' + VACCINE_NOTE;
    if (COVID.test(normalize(all))) text += '\n\n' + COVID_NOTE;
    // 答案寫「公費…免費」的題，補上掛號費說明，免得家長到櫃檯才知道要付掛號費
    if (pub && /公費/.test(all) && /免費/.test(row.answer) && /疫苗|接種/.test(all)) text += '\n\n' + pub;
    if (/門診|看診時間|排班|夜診|晚診|假日|掛號/.test(row.title)) text += '\n\n' + HOURS_NOTE;
    if (row.seasonal) text += `\n\n以上為 ${kb.reviewed_at} 版資料；年度政策與資格請再確認最新公告。`;
    return text;
  }
  // 公費疫苗掛號費＋同日看診與接種分別掛號（院長 2026-11-14，只適用公費疫苗）
  const publicVaxNote = () => {
    const pub = kb.fees?.notes.find((t) => t.startsWith('單純接種公費疫苗'));
    const sameDay = kb.fees?.notes.find((t) => t.startsWith('同一天要看診也要接種公費疫苗'));
    return pub && [pub, sameDay].filter(Boolean).join('\n\n');
  };
  // 自費疫苗掛號費＋同日看診只收看診掛號費（院長 2026-11-14）
  const selfVaxNote = () => {
    const self = kb.fees?.notes.find((t) => t.startsWith('單純接種自費疫苗'));
    const sameDay = kb.fees?.notes.find((t) => t.startsWith('同一天要看診也要接種自費疫苗'));
    return self && [self, sameDay].filter(Boolean).join('\n\n');
  };
  const checkupNote = () => kb.fees?.notes.find((t) => t.startsWith('單純做成人預防保健'));
  const faqBlock = (hits) => ({
    type: 'faq',
    items: hits.map((h, i) => ({
      id: h.row.id, title: h.row.title, text: present(h.row), page: h.row.page,
      url: kb.site + h.row.path, open: i === 0 && (hits.length === 1 || h.score >= (hits[1]?.score || 0) * 1.35),
    })),
  });

  function weeklyRows(w) {
    const bySession = new Map();
    for (const s of kb.schedule.weekly[String(w)] || []) {
      if (!bySession.has(s.session)) bySession.set(s.session, []);
      bySession.get(s.session).push(s);
    }
    const rows = [];
    for (const [key, list] of bySession) {
      const spans = new Set(list.map((s) => `${s.start}–${s.end}`));
      rows.push([SESSION[key], spans.size === 1
        ? `${[...spans][0]}　${list.flatMap((s) => s.doctors).join('、')}`
        : list.map((s) => `${s.doctors.join('、')} ${s.start}–${s.end}`).join('／')]);
    }
    return rows;
  }
  function sessionsOn(date) {
    const ex = kb.schedule.exceptions[date];
    // 特例時段有 doctors 欄（首頁 EXCEPTIONS 第 4 個元素）才列醫師；沒寫＝公告沒指明，只列時間
    if (ex) return { special: true, named: ex.some((s) => s.doctors), rows: ex.map((s) => [SESSION[s.session], s.doctors ? `${s.start}–${s.end}　${s.doctors.join('、')}` : `${s.start}–${s.end}`]) };
    return { special: false, rows: weeklyRows(weekday(date)) };
  }
  const legend = () => Object.entries(doctors).map(([k, v]) => `${k}＝${v}`).join('，');
  const scheduleNotices = (today) => kb.notices.filter((n) => n.schedule && valid(n, today))
    .map((n) => ({ type: 'notice', title: n.title, text: n.answer }));
  // 涵蓋某一天的門診公告（start～valid_until）：代診等時段不變的異動沒有 EXCEPTIONS 條目，靠這個在當天附上公告
  const noticesOn = (date, today) => kb.notices.filter((n) => n.schedule && valid(n, today) && n.start && n.start <= date && date <= n.valid_until)
    .map((n) => ({ type: 'notice', title: n.title, text: n.answer }));

  // 各日最後施打時間：最後一診結束前 1 小時，連續同時間的日子合併（週一至週五 20:30、週六 17:00、週日 20:00）
  function cutoffLine() {
    const groups = [];
    for (const w of [1, 2, 3, 4, 5, 6, 0]) {
      const ends = (kb.schedule?.weekly[String(w)] || []).map((x) => x.end).sort();
      if (!ends.length) continue;
      const [h, m] = ends[ends.length - 1].split(':').map(Number);
      const t = `${String(h - 1).padStart(2, '0')}:${String(m).padStart(2, '0')}`;
      const last = groups[groups.length - 1];
      if (last && last.t === t && last.days[last.days.length - 1] === (w + 6) % 7) last.days.push(w);
      else groups.push({ t, days: [w] });
    }
    const name = (d) => d.length >= 3 ? `週${DAY[d[0]]}至週${DAY[d[d.length - 1]]}` : d.map((x) => `週${DAY[x]}`).join('、');
    return groups.length ? '最後施打時間：' + groups.map((g) => `${name(g.days)} ${g.t}`).join('、') + '。' : '';
  }

  const weekTable = () => ({
    type: 'schedule', title: '常態門診時間', note: legend(),
    days: [1, 2, 3, 4, 5, 6, 0].map((w) => ({ day: `週${DAY[w]}`, rows: weeklyRows(w) })),
  });

  function dateAnswer(date, today, q) {
    const blocks = [];
    if (date < today) return { kind: 'dynamic', text: '這一天已經過去了，請輸入今天以後的日期。', blocks };
    const { special, named, rows } = sessionsOn(date);
    const covering = special ? [] : noticesOn(date, today);
    const head = date === today ? `今天 ${label(date)}` : label(date);
    blocks.push({
      type: 'schedule', title: head + (special || covering.length ? '｜門診異動' : ''),
      days: [{ day: '', rows: rows.length ? rows : [['', '全日休診']] }],
      note: special ? '當日依門診異動公告調整。' + (named ? legend() : '') : covering.length ? '當日依門診異動公告調整。' + legend() : legend(),
    });
    if (special) {
      blocks.push({ type: 'schedule', title: `常態週${DAY[weekday(date)]}門診`, days: [{ day: '', rows: weeklyRows(weekday(date)) }], note: legend() });
    }
    if (special || HOLIDAY.test(q)) blocks.push(...scheduleNotices(today));
    else blocks.push(...covering);
    if (HOURS_TOPIC.test(q)) blocks.push(weekTable());
    const tail = [HOURS_NOTE];
    if (!special) tail.unshift(HOLIDAY_NOTE);
    if (/掛號/.test(q)) tail.unshift(kb.faqs.find((r) => r.id === 'G1')?.answer || '');
    blocks.push({ type: 'text', text: tail.filter(Boolean).join('\n') });
    return { kind: 'schedule', text: '', blocks };
  }

  function factsBlock(keys) {
    const f = kb.facts;
    const all = {
      address: ['地址', f['地址'], MAPS],
      phone: ['電話', f['電話'], 'tel:062516086'],
      line: ['LINE', '@lhpedclinic', LINE_URL],
      booking: ['網路預約', f['網路預約'], f['網路預約']],
      queue: ['看診進度', f['看診進度查詢'], f['看診進度查詢']],
      email: ['Email', f['Email'], 'mailto:' + f['Email']],
    };
    return { type: 'facts', rows: keys.map((k) => all[k]) };
  }

  /**
   * @param {string} question 家長輸入的原句
   * @param {string} [today] YYYY-MM-DD（台灣時間），測試時注入
   * @returns {{kind:string, text:string, blocks:object[], quick?:string[]}}
   */
  function ask(question, today = taipeiToday()) {
    const raw = String(question || '');
    const q = normalize(raw);
    const reply = (kind, text, blocks = [], extra = {}) => ({ kind, text, blocks, ...extra });
    if (!q) return reply('empty', '請輸入想查詢的問題。');
    if (raw.length > 300) return reply('unknown', '請將問題縮短至 300 字內，也請勿輸入個人資料。');

    // 1. 急症腳本：最高優先，不先回衛教內容（第三節）
    if (URGENT.test(q)) return reply('urgent', SELFHARM.test(q) ? kb.selfharm_reply : kb.urgent_reply);
    // 2. 個資：只提醒，不回顯（第 13、14 條）
    if (PERSONAL.test(q)) return reply('privacy', '提醒您，這個對話不需要提供個人資料，也不適合討論個別病情，請直接來電 06-2516086 由專人協助。');
    // 3. 次級紅旗（第三節）
    if (SOON.test(q)) return reply('soon', kb.soon_reply);
    // 3-0. 公費流感疫苗品牌：先於預購規則（自費預購規則不適用公費；公費無法指定、預約或保留）
    if (((PUBLIC_FLU.test(q) && BRAND_ASK.test(q)) || PUBLIC_BRAND.test(q)) && !/自費/.test(q)) {
      const n = kb.notices.find((x) => !x.schedule && valid(x, today) && /公費.*品牌/.test(x.title));
      if (n) {
        const hits = search(raw.replace(/今天|今日|當天|現在/g, ''), today, 3, true).filter((h) => !/^流感疫苗預購規則/.test(h.row.title));
        return reply('results', '', [{ type: 'notice', title: n.title, text: n.answer }, factsBlock(['line', 'phone']), ...(hits.length ? [faqBlock(hits)] : [])]);
      }
    }
    // 直接回官網既有題目（以標題指定，不新增答案文字）；標題找不到就回 null、交給後面的分流
    const pinned = (titles) => {
      const rows = titles.map((t) => kb.faqs.find((r) => r.title === t && valid(r, today))).filter(Boolean);
      if (!rows.length) return null;
      const fb = faqBlock(rows.map((row) => ({ row, score: 1 })));
      return reply('results', '', [{ ...fb, items: fb.items.map((it, i) => ({ ...it, open: i === 0 })) }]);
    };
    // 價格後附相關題目（院長 2026-11-30）：題目在 knowledge.json prices.rules[].related，以標題指定
    const priceItem = (pr) => {
      const rel = (pr.related || []).map((t) => kb.faqs.find((r) => r.title === t && valid(r, today))).filter(Boolean);
      return reply('price_item', pr.reply, [
        ...(pr.kind === 'vaccine' ? [{ type: 'text', text: VACCINE_NOTE }] : []),
        ...(rel.length ? [faqBlock(rel.map((row) => ({ row, score: 1 })))] : []),
      ]);
    };
    // 3-1a. 鼻噴售完：先於預購規則（「預購的第二劑鼻噴還有嗎」）與現貨分流（「鼻噴今年還打得到嗎」）
    if (NASAL.test(q) && NASAL_STOCK.test(q)) {
      const r = pinned(PIN_NASAL_SOLDOUT);
      if (r) return r;
    }
    // 3-1b. 自費流感針劑還有沒有貨：回該品項價目句（含庫存狀態）；先於預購規則與現貨分流
    const fs = fluStockRule(q);
    if (fs) return priceItem(fs);
    // 3-1. 流感疫苗預購：先回預購規則卡（先於適合性與費用，「預購鼻噴不適合」「預購可以退費嗎」都走這裡）
    if (PREORDER.test(q)) {
      const rows = kb.faqs.filter((r) => /^流感疫苗預購規則/.test(r.title));
      if (rows.length) {
        const fb = faqBlock(rows.map((row) => ({ row, score: 1 })));
        const hit = /退|不適合|改打|差額/.test(q) ? (/鼻噴|能伏鼻|不適合|差額/.test(q) ? 3 : 2) : /轉讓|給別人|給家人/.test(q) ? 2 : /過期|期限|保留|多久|放多久|留多久/.test(q) ? 1 : 0;
        fb.items = fb.items.map((it, i) => ({ ...it, open: i === Math.min(hit, fb.items.length - 1) }));
        return reply('results', '', [fb, factsBlock(['phone'])]);
      }
    }
    // 4. 個別適合性、藥量、報告判讀 → 醫師當面評估（第 1、11-1 條）
    if (DOSE.test(q) || SUITABLE.test(q)) {
      return reply('clinical', '這需要醫師當面評估才能決定，請攜帶健保卡、兒童健康手冊與目前用藥來院；疫苗現貨請先來電 06-2516086 確認。');
    }
    // 5-0. 額滿／電話預約：先回規則卡（網路預約系統唯一管道、額滿不加號）＋預約連結
    if (QUOTA.test(q)) {
      const rows = kb.faqs.filter((r) => /^預約名額/.test(r.title) || /^網路預約規則：預約請至/.test(r.title));
      if (rows.length) {
        const fb = faqBlock(rows.map((row) => ({ row, score: 1 })));
        fb.items = fb.items.map((it, i) => ({ ...it, open: i === 0 }));
        return reply('results', '', [fb, factsBlock(['booking', 'phone'])]);
      }
    }
    // 5. 代訂／查號次／承諾名額（第 17 條）
    if (ACTION.test(q)) {
      return reply('action', '線上小幫手無法代為預約、改期、取消，也查不到個人的預約、號次或候診時間。', [factsBlock(['booking', 'queue', 'phone'])]);
    }
    // 5-0a. 疫苗最後施打時間、打流感疫苗要帶什麼：直接回官網既有題目（不新增答案文字；pinned 定義在 3-1a 前）
    if (ROTA_AGE.test(q) && !PRICE.test(q) && !NASAL_STOCK.test(q)) {
      const r = pinned(PIN_ROTA_AGE);
      if (r) return r;
    }
    if (VAX_CUTOFF.test(q) && !PRICE.test(q)) {
      const r = pinned(PIN_CUTOFF);
      return reply('results', [VAX_CUTOFF_REPLY, cutoffLine()].filter(Boolean).join('\n'), r ? r.blocks : []);
    }
    if (FLU_DOCS.test(q) && !PRICE.test(q)) {
      const r = pinned(STUDENT.test(q) ? PIN_FLU_DOCS_STUDENT : PIN_FLU_DOCS);
      if (r) return r;
    }
    // 5-1. 自費價目：只回答被問到的品項；疫苗類附四但書（第 11 條）
    const pr = priceRule(q);
    if (pr) return priceItem(pr);
    // 6-0a. 單純接種公費疫苗的費用：只收掛號費（先於收費表與一般費用）
    const asksMoney = MONEY.test(q.replace(/[公自]費/g, '')) || FEE.test(q);
    // 自費疫苗：只說明不另收掛號費，疫苗金額仍轉人工；同時問公費與自費就兩條都給
    if (SELF_VAX.test(q) && asksMoney && selfVaxNote()) {
      const lines = [PUBLIC_VAX.test(q) ? publicVaxNote() : null, selfVaxNote(), '自費疫苗本身的費用，' + CONTACT].filter(Boolean);
      return reply('price', lines.join('\n\n'), [{ type: 'text', text: VACCINE_NOTE }]);
    }
    if (PUBLIC_VAX.test(q) && asksMoney && publicVaxNote()) {
      return reply('fee', publicVaxNote(), [{ type: 'text', text: VACCINE_NOTE }, { type: 'fees', title: '門診收費標準', ...kb.fees }, { type: 'text', text: OTHER_FEES }]);
    }
    if (CHECKUP.test(q) && !CHILD.test(q) && asksMoney && checkupNote()) {
      return reply('fee', checkupNote(), [{ type: 'text', text: OTHER_FEES }]);
    }
    // 6-0b. 健保部分負擔細節：答部分負擔衛教文的 FAQ（依 COPAY_TOPICS 命中組數排序，同分照頁面順序），不給門診收費標準表
    if (COPAY.test(q)) {
      const pool = kb.faqs.filter((r) => valid(r, today) && /部分負擔|付的錢比上次多/.test(r.title) && !/收費標準/.test(r.title));
      if (pool.length) {
        const score = (row) => COPAY_TOPICS.filter((t) => new RegExp(t).test(q) && new RegExp(t).test(row.title)).length;
        const hits = pool.map((row, i) => ({ row, score: score(row), i })).sort((a, b) => b.score - a.score || a.i - b.i).slice(0, 3);
        const fb = faqBlock(hits);
        return reply('results', '', [{ ...fb, items: fb.items.map((it, i) => ({ ...it, open: i === 0 })) }]);
      }
    }
    // 過敏用藥問慢箋：本院最多開 28 天、不開慢性病連續處方箋（院長 2026-09-26），不是收費問題
    if (/慢性處方|慢箋|連續處方/.test(q) && /氣喘|過敏|噴劑|鼻炎|鼻子/.test(q)) {
      const rows = kb.faqs.filter((r) => /本院最多開 28 天/.test(r.answer)).slice(0, 3);
      if (rows.length) {
        const fb = faqBlock(rows.map((row) => ({ row, score: 1 })));
        return reply('results', '', [{ ...fb, items: fb.items.map((it, i) => ({ ...it, open: i === 0 })) }]);
      }
    }
    // 問能不能開慢箋（沒問費用）：答家醫頁慢箋題，不給收費表（院長 2026-11-05）；有問費用照舊走收費表
    if (/慢性處方|慢箋|連續處方/.test(q) && !MONEY.test(q)) {
      const rows = kb.faqs.filter((r) => /慢性處方箋|慢箋/.test(r.title)).slice(0, 3);
      if (rows.length) {
        const fb = faqBlock(rows.map((row) => ({ row, score: 1 })));
        return reply('results', '', [{ ...fb, items: fb.items.map((it, i) => ({ ...it, open: i === 0 })) }]);
      }
    }
    // 6-0. 門診收費標準（第 5 條例外）
    if (FEE.test(q) && kb.fees) {
      return reply('fee', '', [{ type: 'fees', title: '門診收費標準', ...kb.fees }, { type: 'text', text: OTHER_FEES }]);
    }
    // 6-1. 「我再想想」「太貴」：固定句＋相關題目＋聯絡方式（不追問、不催促、不提優惠）
    const hes = HESITATE.test(q) ? [HESITATE_HEAD, PIN_HESITATE] : PRICEY.test(q) ? [PRICEY_HEAD, PIN_PRICEY] : null;
    if (hes) {
      const r = pinned(hes[1]);
      const items = r ? r.blocks[0].items.map((it) => ({ ...it, open: false })) : [];
      return reply('hesitate', hes[0] + CONTACT, [factsBlock(['phone', 'line']), ...(items.length ? [{ type: 'faq', items }] : [])]);
    }
    // 6. 費用（第 5 條）：其餘一律轉人工，仍附上相關題目（題目答案本身無金額）
    if (PRICE.test(q)) {
      const hits = search(raw.replace(PRICE_G, ''), today, 3);
      return reply('price', (kb.prices?.no_data || '費用依項目與當日狀況不同，') + CONTACT, hits.length ? [faqBlock(hits)] : []);
    }
    // 7. 現場掛號跨診次（先於「掛號」消歧義，否則會被反問網路或現場）
    if (CROSS.test(q) && !/預約系統|網路|線上/.test(q)) {
      const rows = kb.faqs.filter((r) => r.id === 'G1' || /跨診次/.test(r.title));
      const hits = [...rows.filter((r) => r.id !== 'G1'), ...rows.filter((r) => r.id === 'G1')].map((row) => ({ row, score: 1 }));
      if (hits.length) return reply('results', '', [{ ...faqBlock(hits), items: faqBlock(hits).items.map((it, i) => ({ ...it, open: i === 0 })) }]);
    }
    // 7. 消歧義（第 18、19 條）
    if (LATE.test(q) && !/預約|現場|過號|報到/.test(q)) {
      return reply('clarify', '請問是「預約時段遲到」，還是「現場號過號」？兩者規則不同。', [], { quick: ['預約遲到怎麼辦', '現場號過號怎麼辦'] });
    }
    if (/掛號/.test(q) && !/現場|網路|線上|預約|開始|幾點|時間|過號|電話|帶|證件|健保|費|止掛|停止|午診|晚診|離開|暫離|提醒/.test(q) && !parseDate(raw, today)) {
      return reply('clarify', '請問您是要網路預約，還是直接到現場掛號？', [], { quick: ['網路預約怎麼約', '現場掛號幾點開始'] });
    }
    // 8. 現貨、新冠疫苗（第 12 條）
    if (STOCK.test(q)) return reply('dynamic', '公告中的「已到貨」不代表今天有現貨。' + CONTACT);
    if (COVID.test(q)) {
      const hits = search(raw, today, 3);
      return reply('results', COVID_NOTE, hits.length ? [faqBlock(hits)] : []);
    }

    // 9. 特定日期有沒有看診：依首頁門診時間表與門診異動（EXCEPTIONS）
    const date = parseDate(raw, today);
    if (date && (SCHED_WORDS.test(q) || q.length <= 8)) return dateAnswer(date, today, q);
    if (HOLIDAY.test(q) && SCHED_WORDS.test(q)) {
      return reply('dynamic', HOLIDAY_NOTE, [...scheduleNotices(today), { type: 'text', text: '客服不會主動通知門診異動；已預約的時段若受影響，請在預約系統查看，或透過 LINE、來電與櫃檯聯繫。' }]);
    }

    // 10. 一般門診時間、聯絡資訊，並附相關題目
    const blocks = [];
    // 問止掛／暫離／過號規則時不先丟整週門診表，直接給相關題目（2026-10-14 院長「可以都改」）
    if ((HOURS_TOPIC.test(q) || (/週[一二三四五六日]/.test(q) && SCHED_WORDS.test(q))) && !/止掛|停止|離開|暫離|過號|提醒/.test(q)) {
      blocks.push(weekTable(), { type: 'text', text: HOURS_NOTE });
    }
    const keys = [];
    if (ADDRESS.test(q)) keys.push('address');
    if (PHONE.test(q)) keys.push('phone');
    if (/line(?!pay)|賴/.test(q)) keys.push('line');
    if (/email|信箱|mail/.test(q)) keys.push('email');
    if (QUEUE.test(q)) keys.push('queue');
    if (keys.length) blocks.push(factsBlock(keys));

    const hits = search(raw, today, 5, blocks.length > 0);
    if (hits.length) blocks.push(faqBlock(hits));
    if (!blocks.length) return reply('unknown', '這部分我不確定，找不到足夠的資料。' + CONTACT);
    return reply('results', hits.length && blocks.length === 1 ? '以下是官網上的相關問答：' : '', blocks);
  }

  return { ask, search, present };
}
