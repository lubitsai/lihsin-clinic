# 立欣診所線上預約系統（LI HSIN CLINIC Booking System)

診所**完全自有**的線上預約系統：自有程式碼、自有 PostgreSQL 資料庫、自有 LINE 官方帳號，
不依賴 BookNow 或任何第三方預約 SaaS，可整目錄搬移至任何主機。

- 前台：民眾七步驟預約、查詢/取消/改期（身分一律走 LINE Login）
- 外語精簡版（院長 2026-12-12 核可）：`/guide?lang=en|ja` 外語「如何預約」說明頁（數字取自系統設定）；首頁、預約、查詢頁加 `?lang=en|ja` 時，中文標題與按鈕旁加小字外語，頁首「中文／English／日本語」切換。字串在 `src/lib/i18n.ts`。
- 後台：櫃檯今日總覽、代約、排班與休診、病人與未到/黑名單管理、員工權限、系統設定、稽核
- 引擎：交易＋資料庫鎖防超賣；同日唯一、同時 2 筆未完成預約（當日不計入）、14 天滾動開放、未到自動限制
- 安全：bcrypt、管理員 TOTP 2FA、證件號 AES-256-GCM 加密＋遮罩、rate limiting、完整稽核

## 技術架構

Next.js 15（App Router）＋ TypeScript ＋ Tailwind CSS 4 ＋ PostgreSQL 16 ＋ Prisma 7（pg driver adapter，連線設定在 `prisma.config.ts`）＋ Zod 4 ＋ Vitest ＋ Docker。
時區固定 Asia/Taipei；全站繁體中文。

## 快速開始

```bash
npm install
cp .env.example .env          # 填 DATABASE_URL 與密鑰
npx prisma migrate deploy
npm run db:seed               # 預設醫師/門診/班表 + admin/counter1 測試帳號
npm run dev                   # 前台 http://localhost:3000，後台 /admin
npm test                      # 規則測試（Vitest）；端對端測試見 docs/10
```

## 文件索引（docs/）

| 檔案 | 內容 |
|---|---|
| 01-需求整理與待確認 | 需求落地總覽＋**待院長確認清單** |
| 02-使用流程 | 前台/後台/排班/通知流程圖 |
| 03-資料庫ERD | ERD 與唯一性約束設計 |
| 04-權限與預約規則 | 角色權限矩陣、狀態機、規則與文案 |
| 05-LINE串接設定 | LINE Login／Messaging API 申請與設定步驟 |
| 06-部署與備份 | 本機啟動、Docker 正式部署、備份/還原、金鑰保管 |
| 07-操作手冊 | 櫃檯與管理員日常操作 |
| 08-前台文案核對表 | 全部民眾可見文字的逐字核可紀錄（2026-10-19 全數核可）＋合規自查 |
| 09-官網公告與系統規則對照 | 官網現行公告 vs 系統實作的逐條對照與裁示紀錄 |
| 10-測試與驗收 | 兩套測試怎麼跑、示範環境怎麼開、院長／櫃檯驗收清單 |
| 11-上線流程 | **從現在到正式對外的完整順序**：卡在哪、部署、試營運、切換、退回 |

## 專案結構

```
booking-system/
├── prisma/            # schema、migrations（含防超賣 partial unique index）、seed
├── src/lib/           # 預約引擎、排班運算、驗證、加密、LINE、權限
├── src/app/           # 前台頁面、/admin 後台、server actions、LINE API routes
├── scripts/           # create-admin、send-reminders
├── tests/             # Vitest（名額/併發/限制/排班/安全/隔離）
└── docker-compose.yml # app + db + 自動備份 + 提醒排程
```

> 注意：本目錄位於官網 repo 內，但由 `_redirects` 強制 404，不會被 Netlify 靜態站對外提供；
> 正式部署為獨立服務（建議 `booking.lhpedclinic.com.tw`）。
