# CLAUDE.md

立欣診所官網。**事實層一律以 `internal/` 四份文件為準**，本檔只寫「不看就會做錯」的事。

## 動手前必讀

涉及網站內容、SEO/AEO/GEO、結構化資料、部署的工作，先讀 `internal/00_專案總覽索引.md`（單一事實來源：現況、合規規則 §4、待辦待決、歷批教訓），再依任務讀 `01`（開工程序）、`02`（決策樹／反模式）、`03`（量測制度）。與本檔衝突時以 `internal/` 為準。`00`、`01` 各有數十萬到上百萬字，整份讀不完：`00` 讀檔頭最近幾天的紀錄（`> **` 開頭、新到舊）、§4（合規）、§8（文件維護協議），§6 與其他段落用 grep 找跟任務有關的部分；`01` 讀〈防呆〉〈標準工作流〉。

## 鐵律

- 可見文字（title / description / H1 / 可見段落 / 醫師引言）**逐字經院長核可**才改；技術層（schema、meta 結構、lang、favicon、dateModified 格式）可直接做，但交付說明要講清楚。
- 合規紅線完整清單見 `internal/00` §4，**每次對照**。最常踩線的是：可見區超級詞（推薦／最佳／第一／權威／資深）、疫苗四但書、價格數字、絕對宣稱、自評 aggregateRating。
- 寫任何可見文字（衛教文、公告、卡標題）前，讀 `.claude/skills/seo-geo-content/references/anti-ai-tone.md` 去 AI 味 38 項；該檔 §0 列出 SOP 要件的豁免（FAQ、四但書、危險徵象條列不算 AI 味）。同時依 `.claude/skills/seo-geo-content/references/marketing-toolkit.md` **自行選用 30 項行銷工具組**，交付說明列出選用工具與備選版本，由院長核可（院長 2026-10-10 裁示）。
- dateModified 判準（`02` R4）：家長讀到的醫療資訊有沒有被醫師重新審過？沒有就不跳。**`lastReviewed` 預設跟著 `dateModified` 跳（同一時間戳；院長 2026-09-16g 裁示）**——唯一例外是 `dateModified` 因營運資訊（門診時間異動）而跳時，`lastReviewed` 不跳。既有頁面不回溯改寫。
- 改 `00`／`01` 前先備份至 **`internal/archive/`**（院長 2026-09-01 裁示的唯一備份目錄；repo 根 `archive/` 只讀不寫），合規規則與待決狀態需院長核可（`00` §8）。
- 任何批次交付前跑 `python3 internal/tools/validate_site.py --root . --stage deploy`，**ERROR 清零才 push**，WARN 逐條判讀寫進交付說明。
- **交付時列出本批新增或更新頁面的網址**：PR 階段給 Deploy Preview 網址，合併後給正式站完整網址（`https://lhpedclinic.com.tw/...`），可點即開，方便院長直接確認（院長 2026-12-03 裁示）。
- **網頁有改的批次，merge 後直接送 IndexNow，不必再問**：範圍限本批動到的頁面（`submit_indexnow.py --only <URL...>`，先 `--dry` 核對），確認正式站已部署再送，結果寫進交付說明與 00 紀錄（院長 2026-12-03 裁示）。
- 官網改動會連動 LINE、iOS App（`lubitsai/lihsin-app`）、預約系統的批次，另跑 `python3 internal/tools/check_channels.py`；哪一項不同步該跑什麼，見 `assistant-sync` skill〈跨系統對照表〉。
- **院長說「整合更新」＝三系統同步更新到最新版、稍後部署**（院長 2026-12-05 裁示）：LINE 官方帳號與 AI 客服、iOS App、線上預約系統一起對齊現行官網——跑 `check_channels.py --booking-tests`＋`booking-system` 的 `npm audit`，落後的補上（LINE 題庫有變就升版打包、App 內附資料與預約切換分支併 `main`、預約系統套件修補），**不部署**；流程見 `assistant-sync` skill〈跨系統對照表〉。
- **不是每批都該開 PR**（院長 2026-09-06 裁示）：**三條判準有任一成立才開 PR**——①影響患者體驗（可見文字／版面／CTA／公告／圖片）②影響搜尋收錄（schema／meta／`sitemap.xml`／`llms` 雙檔／`_redirects`／canonical）③影響轉換率（預約入口／GA4 事件／追蹤腳本）。**三條都不成立就直接 commit 進 `main`、不開 PR**（PR 會產生 Netlify Deploy Preview，對正式站零影響的變更不值得那次 build）。典型不開 PR：`internal/**`、`.claude/skills/**`、`internal/tools/*.py`、`.github/workflows/*.yml`。⚠️ **不開 PR ≠ 不進 main**——`00`／`01` 是跨 session 的單一事實來源，延後進 main 的代價是下一棒讀到過期文件。詳見 `00` §8-7。雲端 session 若只准推指定的 `claude/` 分支，這條就是直推 `main` 的例外授權（`00` §8-7 的 09-19g／09-22e 補充）：推前 `git fetch origin main` 確認是快進，推後核對 `HEAD`、`origin/main`、工作分支三個 ref 一致。
- commit 訊息一律用繁體中文（`00` §8-6，院長 2026-08-23 裁示）；與網站內容無關的純工具／腳本 commit 可沿用該檔既有語言。
- 減重營養課的影片與教材投影片（PDF）只給參加八堂課付費減重課程的學員：官網只放在密碼保護的學員專區 `/members/nutrition/`（`internal/tools/build_members.py` 加密），只在首頁頁尾版權列放一個不起眼的「減重學員專區」連結；其他公開頁面與衛教文章不得連結或提及影片與專區（同 `lhclinic-work` CLAUDE.md；院長 2026-11-25i 重申社群短片可公開、只有減重影片不公開）。
- 交付說明照三個寫法（院長 2026-12-05 裁示）：先講結論再講原因；先說做了什麼再說目的；並列的事項用列點。

## 這個 repo 的四個陷阱

- **GitHub repo 本身是公開的。** 員工個資、薪資、出勤、人事事件（資遣／離職／疏失紀錄）**一律只放私人 repo `lhclinic-work`**，本 repo 任何分支都不得提交——`_redirects` 只擋 Netlify，擋不住 GitHub（2026-11-14 院長裁示；曾發生在未合併分支，已移除）。push 前跑 `python3 internal/tools/check_staff_data.py --range origin/main HEAD`：單一 repo session 有 PreToolUse hook 在 `git push` 前自動跑、發現就擋下；CI `staff-data-gate` 在 push 之後才跑，只能事後發現。
- **多 repo 雲端 session 不載入本 repo 的 `.claude/settings.json`**（從上層目錄同時掛多個 repo 時，hooks 與權限規則都不生效；2026-12-18 實測）。改了 `.html`、知識庫正本、自費價目或小幫手規則後，自己跑一次 `echo '{"tool_name":"Bash","tool_input":{"command":".html"}}' | python3 .claude/hooks/auto-sync-derived.py` 重產衍生檔；push 前的員工資料檢查也要自己跑（見上一條）。
- **整棵樹由 Netlify 公開部署。** `internal/`、`.claude/`、`.codex/`、`CLAUDE.md`、`AGENTS.md`、`.mcp.json`、`booking-system/` 靠 `_redirects` 第 5 節強制 404 擋住；新增內部檔案時必須同步攔截規則。
- **`booking-system/` 不是官網頁面。** 獨立的 Next.js＋PostgreSQL 應用，走 Docker 部署到獨立網域，改官網時不要動它。
  **唯一的例外是門診時間**：預約系統的班表以官網 `index.html` 的門診時間表為準，動到門診時間就要跑
  `python3 internal/tools/sync_schedule.py`（push 前用 `--check` 把關），詳見 `clinic-schedule` skill。

## 編輯手法（踩過的雷）

- **外科式最小替換**，不整檔重寫、不用舊檔覆蓋優化版。HTML 實體（如 `Q&amp;A`）會讓字串搜尋失配 → 用平衡錨點，改完驗 DOM。
- **Tailwind purge 防線**：新增或改動帶新 class 的頁面，必須納入 content glob 或 append 進 `tailwind.css`，否則靜默 purge 破版。
- **共用根資產同步 bump**：改動 `/cta-track.js`、`/clarity.js`、`/pwa-register.js`、`/tailwind.css` 等**同網域共用靜態資源**，必須同批把 `sw.js` 的 `VERSION` 尾碼 +1——`sw.js` 對這類資源走 stale-while-revalidate（快取優先），不 bump 的話回訪者第一次載入拿到的仍是舊版。**HTML 頁面不需要**（走 network-first）。CI `sw-bump-gate` 會擋，規則全文見 `01` 防呆 18。
- **版面有動**：Playwright 實測 390／1280px 零橫向溢出。

## 架構約束

- 維持靜態多頁 HTML＋Tailwind utility class；不要改成 SPA、不要引入建置工具鏈、不要另寫獨立 CSS，除非先討論。
- `FIRECRAWL_API_KEY` 一律走環境變數，**不得**寫進 `.mcp.json` 或任何 commit。
