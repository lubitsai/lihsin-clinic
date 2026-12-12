/** 外語精簡版（院長 2026-12-12 核可三語對照稿 §3）：語言參數、連結、說明頁數字取自設定 */
import { describe, it, expect } from "vitest";
import { guideText, parseLang, withLang, t, UI } from "@/lib/i18n";
import { SETTING_DEFAULTS } from "@/lib/settings";

const defaults = {
  leadMinutes: SETTING_DEFAULTS["booking.same_day_cutoff_minutes"],
  openDays: SETTING_DEFAULTS["booking.open_days"],
  graceMinutes: SETTING_DEFAULTS["booking.checkin_grace_minutes"],
  activeMax: SETTING_DEFAULTS["booking.active_max"],
};
const flat = (g: ReturnType<typeof guideText>) => g.points.map(([a, b]) => a + b).join("\n");

describe("語言參數", () => {
  it("只認 en／ja，其餘一律中文", () => {
    expect(parseLang("en")).toBe("en");
    expect(parseLang(["ja", "en"])).toBe("ja");
    for (const v of [undefined, null, "", "fr", "EN", "zh"]) expect(parseLang(v)).toBe("zh");
  });
  it("站內連結帶上語言，中文不加參數", () => {
    expect(withLang("/book", "zh")).toBe("/book");
    expect(withLang("/book", "en")).toBe("/book?lang=en");
    expect(withLang("/rules#afternoon-registration", "ja")).toBe("/rules?lang=ja#afternoon-registration");
    expect(withLang("/my?x=1", "en")).toBe("/my?x=1&lang=en");
  });
  it("中文模式不顯示小字外語", () => {
    expect(t("bookNow", "zh")).toBeNull();
    expect(t("bookNow", "en")).toBe("Book now");
    expect(t("back", "ja")).toBe("← 戻る");
    for (const v of Object.values(UI)) expect(v.en && v.ja).toBeTruthy();
  });
});

describe("外語說明頁", () => {
  it("預設設定＝對照稿逐字數字", () => {
    const en = flat(guideText("en", defaults));
    expect(en).toContain("Book at least 4 hours ahead. Slots open 14 days in advance.");
    expect(en).toContain("Check in within 10 minutes of your booked time");
    expect(en).toContain("Up to 2 bookings at a time per LINE account.");
    expect(en).toContain("call 119");
    const ja = flat(guideText("ja", defaults));
    expect(ja).toContain("予約は4時間前まで。14日先まで予約できます。");
    expect(ja).toContain("予約時間から10分以内に受付で");
    expect(ja).toContain("同時に予約できるのは2件まで（LINEアカウントごと）。");
    expect(ja).toContain("119番");
    expect(guideText("en", defaults).points).toHaveLength(7);
    expect(guideText("ja", defaults).points).toHaveLength(7);
  });
  it("設定改了，說明頁跟著改（不寫死）", () => {
    const s = { leadMinutes: 90, openDays: 21, graceMinutes: 15, activeMax: 3 };
    const en = flat(guideText("en", s));
    expect(en).toContain("Book at least 90 minutes ahead. Slots open 21 days in advance.");
    expect(en).toContain("within 15 minutes");
    expect(en).toContain("Up to 3 bookings");
    expect(flat(guideText("ja", s))).toContain("予約は90分前まで。21日先まで予約できます。");
  });
  it("合規：不出現價格與超級詞", () => {
    for (const lang of ["en", "ja"] as const) {
      const g = guideText(lang, defaults);
      const all = [g.title, flat(g), g.help].join("\n");
      expect(all).not.toMatch(/NT\$|元|円|best|No\. ?1|最高|一番/);
    }
  });
});
