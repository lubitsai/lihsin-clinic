import Link from "next/link";
import { Card } from "@/components/ui";
import { LangSwitch } from "@/components/lang";
import { guideText, parseLang, withLang, type ForeignLang } from "@/lib/i18n";
import { getSetting } from "@/lib/settings";

export const dynamic = "force-dynamic";

type Props = { searchParams: Promise<{ lang?: string | string[] }> };

export async function generateMetadata({ searchParams }: Props) {
  const lang = parseLang((await searchParams).lang);
  return { title: lang === "ja" ? "予約方法" : "How to book" };
}

/**
 * 外語「如何預約」說明頁（院長 2026-12-12 核可對照稿 §3-1）。
 * 沒帶 lang 或 lang=zh 時顯示英文：中文家長看首頁與預約規則即可。
 */
export default async function GuidePage({ searchParams }: Props) {
  const parsed = parseLang((await searchParams).lang);
  const lang: ForeignLang = parsed === "ja" ? "ja" : "en";
  const [leadMinutes, openDays, graceMinutes, activeMax] = await Promise.all([
    getSetting("booking.same_day_cutoff_minutes"),
    getSetting("booking.open_days"),
    getSetting("booking.checkin_grace_minutes"),
    getSetting("booking.active_max"),
  ]);
  const g = guideText(lang, { leadMinutes, openDays, graceMinutes, activeMax });

  return (
    <main lang={lang} className="min-h-screen bg-gradient-to-b from-white to-sage-50">
      <div className="mx-auto max-w-2xl px-4 py-8 space-y-5">
        <LangSwitch path="/guide" lang={lang} />
        <h1 className="text-2xl font-bold text-sage-700">{g.title}</h1>
        <Card>
          <ol className="list-decimal list-outside pl-5 space-y-2 text-ink-900 leading-relaxed">
            {g.points.map(([bold, rest], i) => (
              <li key={i}>
                {bold && <strong>{bold}</strong>}
                {rest}
              </li>
            ))}
          </ol>
        </Card>
        <p className="text-ink-700">{g.help}</p>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <Link href={withLang("/book", lang)} className="btn-primary flex-col text-center">
            立即預約
            <span className="block text-sm font-normal">{lang === "ja" ? "予約する" : "Book now"}</span>
          </Link>
          <Link href={withLang("/", lang)} className="btn-secondary text-center">
            ← {lang === "ja" ? "戻る" : "Back"}
          </Link>
        </div>
      </div>
    </main>
  );
}
