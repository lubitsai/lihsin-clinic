/**
 * 外語（英／日）精簡版：外語說明頁 /guide＋流程標題與按鈕旁的小字外語。
 * 院長 2026-12-12「全部核可」lihsin-clinic internal/三系統外語介面_三語對照稿_20261212.md §3。
 * 預約頁面內文維持中文；只在 `?lang=en|ja` 時於中文旁加小字外語。
 */
export type Lang = "zh" | "en" | "ja";
export type ForeignLang = Exclude<Lang, "zh">;

export function parseLang(v: string | string[] | undefined | null): Lang {
  const s = Array.isArray(v) ? v[0] : v;
  return s === "en" || s === "ja" ? s : "zh";
}

/** 帶著語言參數的站內連結（中文不加參數） */
export function withLang(path: string, lang: Lang): string {
  if (lang === "zh") return path;
  const [base, hash] = path.split("#");
  return `${base}${base.includes("?") ? "&" : "?"}lang=${lang}${hash ? `#${hash}` : ""}`;
}

/** 中文流程字串 → 外語小字（對照稿 §3-2） */
export const UI = {
  bookNow: { en: "Book now", ja: "予約する" },
  myBookings: { en: "My bookings / cancel", ja: "予約の確認・キャンセル" },
  queueStatus: { en: "Queue status", ja: "診察の進み具合" },
  rules: { en: "Booking rules & privacy (Chinese)", ja: "予約ルールと個人情報（中国語）" },
  signIn: { en: "Sign in with LINE", ja: "LINEでログイン" },
  stepType: { en: "Step: type of visit", ja: "ステップ：受診の種類" },
  stepDoctor: { en: "Step: doctor", ja: "ステップ：医師" },
  stepDate: { en: "Step: date and time", ja: "ステップ：日付と時間" },
  stepPatient: { en: "Step: patient details", ja: "ステップ：患者さんの情報" },
  companions: { en: "Family members seen together (optional)", ja: "一緒に受診するご家族（任意）" },
  stepConfirm: { en: "Step: confirm", ja: "ステップ：内容の確認" },
  nextConfirm: { en: "Next: confirm", ja: "次へ：内容の確認" },
  back: { en: "← Back", ja: "← 戻る" },
  hint: { en: "New to the clinic? How to book in English →", ja: "はじめての方へ：日本語の予約案内 →" },
} as const satisfies Record<string, Record<ForeignLang, string>>;

export type UiKey = keyof typeof UI;

/** 外語小字；中文模式回傳 null（不顯示） */
export function t(key: UiKey, lang: Lang): string | null {
  return lang === "zh" ? null : UI[key][lang];
}

export const LANG_SWITCH: { lang: Lang; label: string }[] = [
  { lang: "zh", label: "中文" },
  { lang: "en", label: "English" },
  { lang: "ja", label: "日本語" },
];

export type GuideSettings = {
  leadMinutes: number; // booking.same_day_cutoff_minutes
  openDays: number; // booking.open_days
  graceMinutes: number; // booking.checkin_grace_minutes
  activeMax: number; // booking.active_max
};

export type GuideText = {
  title: string;
  /** [粗體開頭, 其餘]；粗體可為空字串 */
  points: [string, string][];
  help: string;
};

/** 數字一律由系統設定帶入（對照稿 §3-1 ⚠️），不寫死 */
export function guideText(lang: ForeignLang, s: GuideSettings): GuideText {
  const enLead = s.leadMinutes % 60 === 0 ? `${s.leadMinutes / 60} hours` : `${s.leadMinutes} minutes`;
  const jaLead = s.leadMinutes % 60 === 0 ? `${s.leadMinutes / 60}時間前` : `${s.leadMinutes}分前`;
  if (lang === "en") {
    return {
      title: "How to book at LiHsin Clinic",
      points: [
        ["You don't need to book.", " Just come to the front desk during clinic hours. Booking a time slot online is optional."],
        ["Booking requires a LINE account.", " You sign in with LINE, then choose the type of visit, the doctor, a date and a time. The booking pages are in Chinese; the step names are shown in English."],
        [`Book at least ${enLead} ahead.`, ` Slots open ${s.openDays} days in advance.`],
        [`Check in within ${s.graceMinutes} minutes`, " of your booked time at the front desk, and tell the staff you have a booking. If you're later than that, your booking is cancelled and you'll be seen in walk-in order."],
        [`Up to ${s.activeMax} bookings at a time`, " per LINE account."],
        ["Without Taiwan NHI:", " you can still be seen on a self-pay basis. Please call or message us on LINE for fees."],
        ["", "We are an outpatient clinic, not an emergency room. For an emergency, call 119."],
      ],
      help: "Need help? Call +886-6-251-6086 or message us on LINE (@lhpedclinic) in English.",
    };
  }
  return {
    title: "立欣診所（リーシン・クリニック）の予約方法",
    points: [
      ["予約は不要です。", "診療時間内に受付へ直接お越しください。オンラインでの時間予約もご利用いただけます。"],
      ["予約にはLINEアカウントが必要です。", "LINEでログインし、受診の種類、医師、日付、時間を選びます。予約画面は中国語ですが、各ステップ名は日本語でも表示します。"],
      [`予約は${jaLead}まで。`, `${s.openDays}日先まで予約できます。`],
      [`予約時間から${s.graceMinutes}分以内`, "に受付で「予約があります」とお伝えください。遅れた場合は予約が取り消され、当日受付の順番での診察になります。"],
      [`同時に予約できるのは${s.activeMax}件まで`, "（LINEアカウントごと）。"],
      ["台湾の健康保険がない方", "も自費で受診できます。費用はお電話またはLINEでお問い合わせください。"],
      ["", "当院は外来診療のみで、救急外来ではありません。緊急の場合は119番に電話してください。"],
    ],
    help: "お困りの場合はお電話（+886-6-251-6086）、またはLINE（@lhpedclinic、英語・中国語で対応）へどうぞ。",
  };
}
