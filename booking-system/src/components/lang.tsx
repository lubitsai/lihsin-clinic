import Link from "next/link";
import { LANG_SWITCH, t, withLang, type Lang, type UiKey } from "@/lib/i18n";

/** 頁首語言切換：中文／English／日本語（對照稿 §3-2） */
export function LangSwitch({ path, lang }: { path: string; lang: Lang }) {
  return (
    <nav aria-label="Language" className="flex justify-end gap-2 text-sm">
      {LANG_SWITCH.map((o, i) => (
        <span key={o.lang} className="flex gap-2">
          {i > 0 && <span className="text-ink-500">／</span>}
          {o.lang === lang ? (
            <span className="font-bold text-sage-700" aria-current="true">
              {o.label}
            </span>
          ) : (
            <Link href={withLang(path, o.lang)} className="text-sage-600 underline underline-offset-2" lang={o.lang === "zh" ? "zh-Hant" : o.lang}>
              {o.label}
            </Link>
          )}
        </span>
      ))}
    </nav>
  );
}

/** 中文旁的小字外語；中文模式不輸出 */
export function Sub({ k, lang, className = "" }: { k: UiKey; lang: Lang; className?: string }) {
  const s = t(k, lang);
  if (!s) return null;
  return (
    <span lang={lang} className={`block text-sm font-normal opacity-80 ${className}`}>
      {s}
    </span>
  );
}
