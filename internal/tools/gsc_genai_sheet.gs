/**
 * gsc_genai_sheet.gs — 每月自動把 GSC「生成式 AI」與「整體」成效寫進 Google 試算表（03 §十；2026-12-29 新增）
 *
 * 安裝步驟見 internal/量測匯出清單_院長版.md〈7️⃣〉。
 * - 以試算表擁有者自己的 Google 帳號授權，唯讀 GSC；程式碼內沒有、也不需要任何金鑰。
 * - 資料只寫進安裝它的那份試算表，不傳到其他地方。
 * - 欄位格式與 internal/tools/gsc_genai_report.py 同步，改一邊要同批改另一邊。
 *
 * appsscript.json 的 oauthScopes 需為：
 *   https://www.googleapis.com/auth/webmasters.readonly
 *   https://www.googleapis.com/auth/script.external_request
 *   https://www.googleapis.com/auth/spreadsheets.currentonly
 *   https://www.googleapis.com/auth/script.scriptapp
 */
var DOMAIN = 'lhpedclinic.com.tw';
var AI_START = '2026-05-18';            // Google 官方：生成式 AI 資料最早從這天起
var SHEET = 'GSC_AI月資料';
var HEADER = ['資源', '月份', '範圍', '維度', '項目', '點擊', '曝光'];
var API = 'https://searchconsole.googleapis.com/webmasters/v3/';
var DIMS = [['總計', []], ['網頁', ['page']], ['國家', ['country']], ['裝置', ['device']], ['日期', ['date']]];
var SCOPES = [['AI', 'generativeAi'], ['整體', 'overall']];

/** 第一次執行：從 2026-05 補齊到上個月。可重複執行，同月份會覆寫、不會重複。 */
function backfill() {
  var months = [], end = lastMonth_();
  for (var y = 2026, m = 5; ; m++) {
    if (m > 12) { m = 1; y++; }
    var ym = y + '-' + ('0' + m).slice(-2);
    if (ym > end) break;
    months.push(ym);
  }
  run_(months);
}

/** 每月排程執行：只更新上個月。 */
function monthly() { run_([lastMonth_()]); }

/** 執行一次即可：每月 5 日自動跑 monthly（GSC 資料約延遲 2～3 天）。 */
function installTrigger() {
  ScriptApp.getProjectTriggers().forEach(function (t) {
    if (t.getHandlerFunction() === 'monthly') ScriptApp.deleteTrigger(t);
  });
  ScriptApp.newTrigger('monthly').timeBased().onMonthDay(5).atHour(9).create();
}

function lastMonth_() {
  var ym = Utilities.formatDate(new Date(), 'Asia/Taipei', 'yyyy-MM').split('-').map(Number);
  return ym[1] === 1 ? (ym[0] - 1) + '-12' : ym[0] + '-' + ('0' + (ym[1] - 1)).slice(-2);
}

function call_(path, payload) {
  var opt = { headers: { Authorization: 'Bearer ' + ScriptApp.getOAuthToken() }, muteHttpExceptions: true };
  if (payload) { opt.method = 'post'; opt.contentType = 'application/json'; opt.payload = JSON.stringify(payload); }
  var r = UrlFetchApp.fetch(API + path, opt);
  if (r.getResponseCode() !== 200) throw new Error('GSC API ' + r.getResponseCode() + '：' + r.getContentText().slice(0, 500));
  return JSON.parse(r.getContentText());
}

/** 官網資源（網域資源優先）＋所有已驗證的平台資源（Instagram 等）。 */
function sites_() {
  var all = (call_('sites').siteEntry || []).filter(function (s) { return s.permissionLevel !== 'siteUnverifiedUser'; })
    .map(function (s) { return s.siteUrl; });
  var web = ['sc-domain:' + DOMAIN, 'https://' + DOMAIN + '/', 'https://www.' + DOMAIN + '/']
    .filter(function (u) { return all.indexOf(u) >= 0; });
  if (!web.length) throw new Error('這個 Google 帳號看不到 ' + DOMAIN + ' 的 GSC 資源，請改用有權限的帳號');
  return [web[0]].concat(all.filter(function (u) { return u.indexOf('sc-creator-profile:') === 0; }));
}

function query_(site, body) {
  var rows = [], got;
  do {
    body.rowLimit = 25000; body.startRow = rows.length;
    got = call_('sites/' + encodeURIComponent(site) + '/searchAnalytics/query', body).rows || [];
    rows = rows.concat(got);
  } while (got.length === 25000);
  return rows;
}

function run_(months) {
  var out = [];
  sites_().forEach(function (site) {
    months.forEach(function (ym) {
      var p = ym.split('-').map(Number);
      var start = ym + '-01', end = ym + '-' + new Date(p[0], p[1], 0).getDate();
      if (start < AI_START) start = AI_START;      // 5 月兩個範圍都從 18 日起，才能相比
      SCOPES.forEach(function (sc) {
        DIMS.forEach(function (d) {
          query_(site, { startDate: start, endDate: end, type: 'web', scope: sc[1], dimensions: d[1] })
            .forEach(function (r) {
              out.push([site, ym, sc[0], d[0], d[1].length ? r.keys[0] : '總計', r.clicks, r.impressions]);
            });
        });
      });
    });
  });
  // 全部抓完才動試算表：中途失敗時，舊資料原封不動
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var sh = ss.getSheetByName(SHEET) || ss.insertSheet(SHEET);
  var old = sh.getLastRow() > 1 ? sh.getRange(2, 1, sh.getLastRow() - 1, HEADER.length).getDisplayValues() : [];
  var all = old.filter(function (r) { return months.indexOf(r[1]) < 0; })
    .map(function (r) { r[5] = Number(r[5].replace(/,/g, '')); r[6] = Number(r[6].replace(/,/g, '')); return r; })
    .concat(out);
  sh.clearContents();
  sh.getRange('B:E').setNumberFormat('@');         // 月份、日期存成文字，避免被自動改格式
  sh.getRange(1, 1, 1, HEADER.length).setValues([HEADER]);
  if (all.length) sh.getRange(2, 1, all.length, HEADER.length).setValues(all);
}
