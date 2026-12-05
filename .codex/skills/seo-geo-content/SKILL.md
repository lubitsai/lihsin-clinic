---
name: seo-geo-content
description: 立欣診所官網 SEO／AEO／GEO 關鍵字研究與內容生成的標準流程(Codex 可執行版)。凡任務涉及「加強／優化某頁或某主題的 SEO、AI SEO、GEO、AEO」、院長貼來關鍵字詞表或指定要補的字詞、要求關鍵字研究或佈局、新增衛教文章／服務頁／最新消息頁、補強 keywords／FAQ schema／隱藏 AI 區塊／llms 雙檔——先讀本 skill 再動手,即使指令只有一句「幫我加強 XX」或「優化網站」也適用。封裝歷批已驗證的四層補強模式與新文章生產 SOP,防止跳過盤點直接加料、防止合規踩線。
---

# SEO＋AEO＋GEO 關鍵字研究與內容生成流程(Codex 版)

本 Skill 是**流程封裝**,不是事實來源。事實、合規規則、待決狀態一律以
`internal/00_專案總覽索引.md` 為準;判斷方法以 `internal/02_優化決策手冊.md` 為準。
本 Skill 與 `internal/` 文件衝突時,`internal/` 勝,並回修本 Skill。

> **與 Claude 版的關係**:本 Codex 版與 `.claude/skills/seo-geo-content/` 是同一套 SOP 的兩個進入點。
> **深層步驟參考兩版共用**,存於 `.claude/skills/seo-geo-content/references/`(見第 2 步),
> 以維持單一事實來源、避免版本漂移。改流程時兩個 SKILL.md 都要同步檢查。

## 第 0 步:前置程序(每次必做,不可跳過)

1. 讀 `AGENTS.md`(Codex 進入點)、`internal/00_專案總覽索引.md` 檔頭版本區與 §4 合規規則、
   `internal/01_新對話接續提示詞.md` 的「現在狀態」與「防呆」兩節。
   歷批可能已補強過同一主題——先確認現況,避免重工或撞版本。
2. 跑基線驗證:`python3 internal/tools/validate_site.py --root . --stage deploy`
   ——動手前 ERROR 必須為 0,否則先處理既有問題(或回報院長),不在髒基線上疊加。
   (Codex sandbox 若擋下腳本執行,向院長說明需求再放行,勿略過驗證。)
3. 對照 `internal/02` §1-4「一頁一意圖主題分工表」:確認這次要動的意圖歸屬哪一頁。

## 第 1 步:模式判定

| 情境 | 模式 | 流程 |
|---|---|---|
| 院長貼來詞表／指定關鍵字,且站內已有承載頁 | **A:四層補強** | 讀 `.claude/skills/seo-geo-content/references/keyword-research.md`,照其七步執行 |
| 指定新主題(海報、新服務、行事曆選題),站內無承載頁 | **B:新頁生產** | 先過 R2 三題(見下),通過才讀 `.claude/skills/seo-geo-content/references/content-generation.md` |
| 模糊指令(「優化網站」「加強 SEO」「加強全網站」無具體對象) | **R1 稽核** | 依 `internal/02` R1:跑驗證器＋差距盤點 → 產出真缺口提案給院長選,**禁止**直接加關鍵字、加 schema、加頁面 |

**R2 三題(要不要開新頁)**:(a) 主攻意圖是否已被分工表某頁佔據?是 → 轉模式 A 強化既有頁。
(b) 是否有 ≥800 字真實內容量與獨立搜尋需求?(c) 能否通過合規(不宣稱未具專科、非急診)?
三題全過才開新頁。撞題但內容過時 → 更新舊文,`dateModified` 依 R4 判。

> **「加強全網站」怎麼接**:整站型的模糊大指令一律走 **R1 稽核**——先跑驗證器＋盤點差距,
> 把「真缺口」列成提案給院長勾選,再逐項落地(可見文字須逐字核可)。**不要一次對多頁盲灌**
> 關鍵字/schema——這踩防呆與反模式紅線。整站強化＝多輪 R1 提案的累積,不是單次批量加料。

## 第 2 步:執行(依模式讀對應 reference)

深層 reference 與 Claude 版共用,路徑在 `.claude/skills/seo-geo-content/references/`:

- **模式 A** → `references/keyword-research.md`:詞表十層分類 → 事實查證 → 四層盤點
  → 只補最薄層 → 合規自檢。核心鐵律:**零可見文字變更、不開新頁、`dateModified` 不跳**。
- **模式 B** → `references/content-generation.md`:選題 → health 模板要件撰寫 → 六步整合
  → PWA/CTA 掛載。核心鐵律:**可見文字全屬新增內容,一律待院長逐字核可(merge＝核可)**。

**凡產出可見文字(模式 B、既有文章改寫、最新消息、首頁卡標題),落筆前併讀
`references/anti-ai-tone.md`**——38 項去 AI 味自檢,含「SOP 要件不算 AI 味」的豁免表
(FAQ ≥6 題、疫苗四但書、危險徵象條列一律保留)。模式 A 零可見文字變更,只查工具痕跡兩項。
模式 B 選題與起稿時另讀 `references/hook-structure.md`——從家長留言/私訊選題、
第一句用結果/反差/問題開場、逐段判斷哪段該刪(院長 2026-10-01 指示納入);下標題時可選用 §四「談代價」「列點(X 大症狀、Y 件事)」兩種寫法(院長 2026-11-03 補充);段落內照 §五「先結論、先做法、列點」(院長 2026-12-05 補充,不得違背前四節爆文技巧)。
**凡產出可見文字的文章,先讀 `references/article-purpose.md` 決定主目的**——破圈(寫給陌生人)/建立信任(證明內行)/寵粉(寫給老病人)三選一,交付說明標明目的(院長 2026-10-17 指示)。
**凡產出可見文字,另讀 `references/marketing-toolkit.md`**——依內容類型自行選用 30 項行銷工具組(`internal/行銷工具組_30項_20261010.md`),交付說明列出選用工具、理由與備選版本,由院長核可(院長 2026-10-10 裁示)。

四層補強的四個落點速記:①`keywords` meta(分層擴充,promotional 詞只進這層)②FAPage schema
(+高意圖完整問句,跨頁零重複,答案帶但書;**2026-09-25l 起只放頁面上答得出來的題目**,雙載頁新增題目要同批加可見 `<details>`)③隱藏 `#ai-knowledge-block`(+長尾問答段/GEO 實體
關係段,在驗證器 E-FORBID 剝除範圍內)④`llms.txt`＋`llms-full.txt`(兩檔同步,漏一檔會被 W-LLMS 抓)。

## 第 3 步:合規快查(動筆時隨手核,權威版＝`internal/00` §4)

- 可見區禁自稱超級詞:推薦／最佳／第一／首選／權威／資深(「第一個」→ 寫「第 1 個」)。
- 疫苗四但書齊備:依仿單＋醫師評估＋現貨來電確認＋接種禁忌/停打。
- 不寫價格數字;禁絕對宣稱(100%、完全不感染);單株抗體＝被動免疫、非傳統疫苗的誠實框架;
  比較他牌＝中性事實陳述、不暗示本院庫存。
- 禁自評 `aggregateRating`;不宣稱未具專科、明示非急診;過敏檢測帶「不單以數值忌口」。
- 外部實體 `sameAs` 逐一查證條目正確性——誤連比不連更糟,不確定就略過。
- `description` ≤80 字、OG 同步;`dateModified` 完整 ISO 8601＋08:00。

## 第 4 步:驗證與交付(每批固定收尾)

1. 模式 B 新增頁面先跑 `python3 internal/tools/patch_pwa.py .`(PWA 三件頭,冪等;offline/404 除外)
   與 `internal/tools/patch_cta.py`(GA4 cta-track,冪等)。
2. `python3 internal/tools/validate_site.py --root . --stage deploy`
   —— **ERROR 清零才可 push**;WARN 逐條寫出人工判讀,不消音。
3. diff 行數與預期比對:超出預期＝停下來查(外科式 `apply_patch` 字串替換,勿整檔重序列化)。
4. 版面有動時 Playwright 實測 390／1280px 零橫向溢出(工具不可用時如實標註限制)。
5. **交付說明**必含:改了什麼與為什麼／`dateModified` 政策(跳或不跳＋R4 理由)／
   可見文字變更清單(待院長逐字核可;merge＝核可)／merge 後 IndexNow 提交清單
   (`internal/tools/submit_indexnow.py --only <URL...>`,先 `--dry` 核對 payload)。
   **➕ 2026-09-13 院長裁示:模式 A 四層補強(零可見文字變更)批次 merge 後一律直接送
   本批動到的承載頁,不必每次再問**;新頁與可見內容實質變更本來就要送。
   **只改送不送,不改 R4**——`dateModified` 仍依 R4 判(模式 A 仍不跳)、`sitemap lastmod` 不動;
   **範圍限本批動到的承載頁**,不送全站(不加 `--only` 會送全站)。
6. 依 `internal/00` §8-3 更新文件:備份 00/01 至 `internal/archive/` → 00 檔頭版本行＋文末
   本批附錄(append-only)→ 01 狀態段同步。

## dateModified／lastReviewed 判準(R4,一句話版)

家長讀到的醫療資訊有沒有被醫師重新審過?**沒有就不跳**。
`keywords`／FAQ schema／隱藏區／llms／desc／og／schema 技術修復 → 不跳。
新增可見區塊或卡片、醫療內文實質改寫(經核可)→ 跳,且 `sitemap` lastmod 同步。

**`lastReviewed` 預設與 `dateModified` 同步跳(同一時間戳)**——院長 2026-09-16g 裁示,理由是 `dateModified` 會跳的條件本來就含「經醫師核可」,那次逐字核可就是一次實際審閱。
⚠️ **唯一例外**：`dateModified` 因**非醫療內容**而跳時(門診時間異動等營運資訊)→ `lastReviewed` **不跳**。
⚠️ **不回溯**：既有頁面的 `lastReviewed` 不因此批次改寫。**`datePublished` 一律不動。**

## Codex 專屬注意

- 用 `apply_patch` 做外科式最小替換;勿以舊版 HTML 覆蓋現行優化版(先做版本指紋比對,見 `internal/01` 防呆 B)。
- Sandbox／approval 擋下 `validate_site.py`、`git`、腳本時,向院長說明再放行,**不得以散文自述取代腳本輸出**。
- web search／Playwright／firecrawl 在當前 Codex 環境不可用時如實標註,不假裝執行(環境邊界紀律,`internal/01` 防呆 A)。
- 內部新檔(如 `.codex/`、`AGENTS.md`)須確認已被 `_redirects` 第 5 節攔截,不對外部署。
