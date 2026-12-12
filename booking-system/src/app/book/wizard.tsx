"use client";

/** 前台七步驟預約精靈：可返回上一步；requestId 防重複送出；規則以後端為準 */
import { useCallback, useMemo, useState, useTransition } from "react";
import Link from "next/link";
import { fetchOpenDates, fetchDaySlots, submitBooking } from "@/app/actions/portal";
import { Card, StepProgress, Alert } from "@/components/ui";
import { formatDateTw } from "@/lib/tw-time";
import { SESSION_META, ID_TYPE_LABEL } from "@/lib/status-labels";
import {
  clinicNoteOf,
  DOCTOR_GUIDE,
  FIRST_VISIT_ITEMS,
  AFTERNOON_REGISTRATION,
  isWeekdayAfternoon,
} from "@/lib/clinic-notes";
import { CLINIC } from "@/lib/clinic-info";
import { Sub } from "@/components/lang";
import { t, withLang, type Lang } from "@/lib/i18n";

interface ClinicTypeDto {
  id: string;
  code: string;
  name: string;
  description: string | null;
  notice: string | null;
  color: string;
  icon: string;
  requiresReview: boolean;
  needsQuestionnaire: boolean;
  questionnaireUrl: string | null;
  allowCompanions: boolean;
  doctors: { id: string; name: string; title: string | null }[];
}

/** 同行看診家人（家庭代表預約） */
interface Companion {
  name: string;
  birthDate: string;
  idType: "NATIONAL_ID" | "RESIDENT_CERT" | "PASSPORT";
  idNumber: string;
}

const MAX_COMPANIONS = 3;

type OpenDate = { date: string; open: boolean; hasFreeSlot: boolean };
type Slot = {
  startTime: string;
  session: "MORNING" | "AFTERNOON" | "EVENING";
  doctors: { doctorId: string; doctorName: string; remaining: number }[];
};

const STEP_LABELS = ["選擇門診", "選擇醫師", "選擇日期", "選擇時段", "填寫資料", "確認送出", "完成"];

const CLINIC_ICONS: Record<string, string> = {
  stethoscope: "🩺",
  growth: "📏",
  scale: "⚖️",
  allergy: "🌼",
};

export function BookingWizard({
  clinicTypes,
  loggedIn,
  lineConfigured,
  devLogin,
  checkinGraceMinutes,
  lang = "zh",
}: {
  clinicTypes: ClinicTypeDto[];
  /** 已完成 LINE 登入；未登入時整個精靈不開始（見 LoginGate） */
  loggedIn: boolean;
  lineConfigured: boolean;
  /** 開發／示範環境的 LINE 登入替身是否可用 */
  devLogin: boolean;
  /** 報到保留分鐘數（booking.checkin_grace_minutes） */
  checkinGraceMinutes: number;
  /** 外語小字（?lang=en|ja；院長 2026-12-12 核可對照稿 §3-2） */
  lang?: Lang;
}) {
  const [step, setStep] = useState(1);
  const [clinicType, setClinicType] = useState<ClinicTypeDto | null>(null);
  const [doctorId, setDoctorId] = useState<string>("any");
  const [openDates, setOpenDates] = useState<OpenDate[]>([]);
  const [date, setDate] = useState<string>("");
  const [slots, setSlots] = useState<Slot[]>([]);
  const [startTime, setStartTime] = useState<string>("");
  const [patient, setPatient] = useState({
    name: "",
    phone: "",
    birthDate: "",
    idType: "NATIONAL_ID" as "NATIONAL_ID" | "RESIDENT_CERT" | "PASSPORT",
    idNumber: "",
    visitType: "" as "" | "FIRST_VISIT" | "RETURN_VISIT",
    note: "",
  });
  const [companions, setCompanions] = useState<Companion[]>([]);
  const [agree, setAgree] = useState(false);
  const [requestId, setRequestId] = useState<string>("");
  const [error, setError] = useState<string>("");
  const [result, setResult] = useState<{
    bookingNumber: string;
    status: string;
    linked: boolean;
  } | null>(null);
  const [pending, startTransition] = useTransition();

  const doctorName = useMemo(() => {
    if (doctorId === "any") return "不限醫師（系統安排）";
    return clinicType?.doctors.find((d) => d.id === doctorId)?.name ?? "";
  }, [doctorId, clinicType]);

  // 平日（週一至週五）午診：完成頁加一條「18:00 前返回報到」（官網 2026-10-19 起實施）
  const weekdayAfternoon = useMemo(
    () => isWeekdayAfternoon(date, slots.find((s) => s.startTime === startTime)?.session),
    [date, startTime, slots],
  );

  const goto = useCallback((s: number) => {
    setError("");
    setStep(s);
  }, []);

  // 步驟 1 → 2
  const pickClinicType = (t: ClinicTypeDto) => {
    setClinicType(t);
    setDoctorId("any");
    goto(2);
  };

  // 步驟 2 → 3：載入開放日期
  const pickDoctor = (id: string) => {
    if (!clinicType) return;
    setDoctorId(id);
    startTransition(async () => {
      const r = await fetchOpenDates(clinicType.id, id);
      if (!r.ok) return setError(r.message);
      setOpenDates(r.data ?? []);
      goto(3);
    });
  };

  // 步驟 3 → 4：載入時段
  const pickDate = (d: string) => {
    if (!clinicType) return;
    setDate(d);
    startTransition(async () => {
      const r = await fetchDaySlots(clinicType.id, d, doctorId);
      if (!r.ok) return setError(r.message);
      setSlots(r.data ?? []);
      goto(4);
    });
  };

  const pickSlot = (t: string) => {
    setStartTime(t);
    goto(5);
  };

  const toConfirm = () => {
    if (!patient.name.trim()) return setError("請輸入病人姓名");
    if (!/^09\d{8}$/.test(patient.phone)) return setError("手機號碼格式不正確（09 開頭共 10 碼）");
    if (!patient.birthDate) return setError("請選擇出生日期");
    if (!patient.idNumber.trim()) return setError("請輸入證件號碼");
    for (const [i, c] of companions.entries()) {
      if (!c.name.trim() || !c.birthDate || !c.idNumber.trim())
        return setError(`請填寫第 ${i + 1} 位同行家人的姓名、出生日期與證件號碼`);
    }
    if (!agree) return setError("請先閱讀並勾選同意個資告知事項");
    setRequestId(crypto.randomUUID()); // 進入確認頁時產生一次性編號，防重複送出
    goto(6);
  };

  const submit = () => {
    if (!clinicType || pending) return;
    startTransition(async () => {
      const r = await submitBooking({
        clinicTypeId: clinicType.id,
        doctorId,
        date,
        startTime,
        requestId,
        patient: {
          name: patient.name.trim(),
          phone: patient.phone,
          birthDate: patient.birthDate,
          idType: patient.idType,
          idNumber: patient.idNumber.trim(),
          visitType: patient.visitType || undefined,
          note: patient.note.trim() || undefined,
        },
        companions: companions.length
          ? companions.map((c) => ({
              name: c.name.trim(),
              // 同行家人沿用代表人的聯絡電話（通知一併寄給代表人）
              phone: patient.phone,
              birthDate: c.birthDate,
              idType: c.idType,
              idNumber: c.idNumber.trim(),
            }))
          : undefined,
      });
      if (!r.ok) {
        setError(r.message);
        return;
      }
      setResult(r.data!);
      goto(7);
    });
  };

  // 身分是 LINE 登入，且登入會離開本頁——所以擋在最前面，
  // 不能讓家長把七步驟填完才被導走（回來時填的東西都不見了）。
  if (!loggedIn) return <LoginGate lineConfigured={lineConfigured} devLogin={devLogin} lang={lang} />;

  return (
    <div>
      <StepProgress current={step} total={7} labels={STEP_LABELS} />
      {error && (
        <div className="mb-4">
          <Alert tone="error">{error}</Alert>
        </div>
      )}

      {step === 1 && (
        <div className="space-y-3">
          <h1 className="text-xl font-bold text-sage-700">
            請選擇門診類型
            <Sub k="stepType" lang={lang} />
          </h1>
          {clinicTypes.map((t) => (
            <button
              key={t.id}
              onClick={() => pickClinicType(t)}
              className="w-full text-left rounded-card bg-white border-2 border-sage-200 hover:border-sage-500 p-4 transition flex items-start gap-3"
            >
              <span className="text-3xl" aria-hidden>
                {CLINIC_ICONS[t.icon] ?? "🩺"}
              </span>
              <span>
                <span className="block text-lg font-bold" style={{ color: t.color }}>
                  {t.name}
                </span>
                {t.description && <span className="block text-ink-700 text-sm mt-0.5">{t.description}</span>}
                {t.requiresReview && (
                  <span className="block text-wood-700 text-sm mt-0.5">此門診送出後需櫃檯確認</span>
                )}
              </span>
            </button>
          ))}
        </div>
      )}

      {step === 2 && clinicType && (
        <div className="space-y-3">
          <h1 className="text-xl font-bold text-sage-700">
            請選擇醫師
            <Sub k="stepDoctor" lang={lang} />
          </h1>
          {/* 合規與已公告的固定規則（疫苗但書、篩檢施測規則）；不受後台編輯影響 */}
          {(() => {
            const note = clinicNoteOf(clinicType.code);
            return note ? (
              <Alert tone="warn">
                <p className="font-bold mb-1">{note.title}</p>
                <ul className="list-disc list-inside space-y-0.5">
                  {note.items.map((t) => (
                    <li key={t}>{t}</li>
                  ))}
                </ul>
              </Alert>
            ) : null;
          })()}
          {clinicType.notice && (
            <Alert tone="info">
              {/* 診所自行維護的補充說明，可能是多行 */}
              <span className="whitespace-pre-line">{clinicType.notice}</span>
            </Alert>
          )}
          {clinicType.needsQuestionnaire && clinicType.questionnaireUrl && (
            <Alert tone="warn">
              此門診需先填寫問卷：
              <a
                href={clinicType.questionnaireUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="underline underline-offset-2 font-bold ml-1"
              >
                開啟問卷
              </a>
              （可於看診前完成）
            </Alert>
          )}
          {/* 該門診只有一位醫師時不顯示「不限醫師」——兩個選項結果相同，只會讓家長多想一下 */}
          {clinicType.doctors.length !== 1 && (
            <button
              onClick={() => pickDoctor("any")}
              disabled={pending}
              className="w-full rounded-card bg-white border-2 border-sage-200 hover:border-sage-500 p-4 text-left transition"
            >
              <span className="text-lg font-bold text-sage-700">不限醫師</span>
              <span className="block text-sm text-ink-700">由系統安排當時段仍有名額的醫師</span>
              <span className="block text-sm text-ink-700 mt-1">{DOCTOR_GUIDE.anyDoctor}</span>
            </button>
          )}
          {clinicType.doctors.map((d) => (
            <button
              key={d.id}
              onClick={() => pickDoctor(d.id)}
              disabled={pending}
              className="w-full rounded-card bg-white border-2 border-sage-200 hover:border-sage-500 p-4 text-left transition"
            >
              <span className="text-lg font-bold text-sage-700">{d.name}醫師</span>
              {d.title && <span className="block text-sm text-ink-700">{d.title}</span>}
              {DOCTOR_GUIDE.byName[d.name] && (
                <span className="block text-sm text-ink-700 mt-1">
                  <span className="font-bold text-sage-700">{DOCTOR_GUIDE.label}：</span>
                  {DOCTOR_GUIDE.byName[d.name]}
                </span>
              )}
            </button>
          ))}
          <BackButton lang={lang} onClick={() => goto(1)} />
        </div>
      )}

      {step === 3 && (
        <div className="space-y-3">
          <h1 className="text-xl font-bold text-sage-700">
            請選擇日期
            <Sub k="stepDate" lang={lang} />
          </h1>
          <p className="text-sm text-ink-700">開放今日起 {openDates.length} 天內預約；灰色表示休診或額滿。</p>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
            {openDates.map((d) => {
              const disabled = !d.open || !d.hasFreeSlot;
              return (
                <button
                  key={d.date}
                  onClick={() => !disabled && pickDate(d.date)}
                  disabled={disabled || pending}
                  className={`rounded-xl border-2 px-3 py-3 text-center transition ${
                    disabled
                      ? "bg-sage-50 border-sage-200 text-ink-300"
                      : "bg-white border-sage-200 hover:border-sage-500 text-ink-900"
                  }`}
                >
                  <span className="block font-bold">{formatDateTw(d.date)}</span>
                  <span className="block text-xs mt-0.5">
                    {!d.open ? "休診" : d.hasFreeSlot ? "可預約" : "已額滿"}
                  </span>
                </button>
              );
            })}
          </div>
          <BackButton lang={lang} onClick={() => goto(2)} />
        </div>
      )}

      {step === 4 && (
        <div className="space-y-4">
          <h1 className="text-xl font-bold text-sage-700">
            {formatDateTw(date)}｜請選擇時段
          </h1>
          {(["MORNING", "AFTERNOON", "EVENING"] as const).map((session) => {
            const list = slots.filter((s) => s.session === session);
            if (list.length === 0) return null;
            return (
              <div key={session}>
                <h2 className="font-bold text-wood-700 mb-2">{SESSION_META[session].label}</h2>
                <div className="grid grid-cols-3 sm:grid-cols-4 gap-2">
                  {list.map((s) => {
                    const remaining = s.doctors.reduce((acc, d) => acc + d.remaining, 0);
                    const full = remaining <= 0;
                    return (
                      <button
                        key={s.startTime}
                        onClick={() => !full && pickSlot(s.startTime)}
                        disabled={full}
                        className={`rounded-xl border-2 py-2.5 font-bold transition ${
                          full
                            ? "bg-sage-50 border-sage-200 text-ink-300 line-through"
                            : "bg-white border-sage-200 hover:border-sage-500 text-sage-700"
                        }`}
                      >
                        {s.startTime}
                      </button>
                    );
                  })}
                </div>
              </div>
            );
          })}
          {slots.length === 0 && <Alert tone="warn">此日期目前沒有可預約時段，請返回選擇其他日期。</Alert>}
          <BackButton lang={lang} onClick={() => goto(3)} />
        </div>
      )}

      {step === 5 && (
        <div className="space-y-4">
          <h1 className="text-xl font-bold text-sage-700">
            請填寫看診病人資料
            <Sub k="stepPatient" lang={lang} />
          </h1>
          <Card className="space-y-4">
            <Field label="病人姓名（必填）">
              <input
                type="text"
                value={patient.name}
                onChange={(e) => setPatient({ ...patient, name: e.target.value })}
                className="input"
                autoComplete="name"
              />
            </Field>
            <Field label="手機號碼（必填，櫃檯聯絡用）">
              <input
                type="tel"
                inputMode="numeric"
                placeholder="09xxxxxxxx"
                value={patient.phone}
                onChange={(e) => setPatient({ ...patient, phone: e.target.value.trim() })}
                className="input"
                autoComplete="tel"
              />
            </Field>
            <Field label="出生日期（必填）">
              <input
                type="date"
                value={patient.birthDate}
                onChange={(e) => setPatient({ ...patient, birthDate: e.target.value })}
                className="input"
                max={new Date().toISOString().slice(0, 10)}
              />
            </Field>
            <Field label="證件類型">
              <div className="flex gap-2">
                {(Object.keys(ID_TYPE_LABEL) as (keyof typeof ID_TYPE_LABEL)[]).map((t) => (
                  <button
                    key={t}
                    type="button"
                    onClick={() => setPatient({ ...patient, idType: t as typeof patient.idType })}
                    className={`rounded-xl border-2 px-3 py-2 ${
                      patient.idType === t
                        ? "border-sage-500 bg-sage-500/10 text-sage-700 font-bold"
                        : "border-sage-200 bg-white text-ink-700"
                    }`}
                  >
                    {ID_TYPE_LABEL[t]}
                  </button>
                ))}
              </div>
            </Field>
            <Field
              label={`${ID_TYPE_LABEL[patient.idType]}號碼（必填，用於識別病人，系統加密保存）`}
            >
              <input
                type="text"
                value={patient.idNumber}
                onChange={(e) => setPatient({ ...patient, idNumber: e.target.value.toUpperCase().trim() })}
                className="input"
                autoComplete="off"
              />
            </Field>
            <Field label="初診／複診（選填）">
              <div className="flex gap-2">
                {([
                  ["", "不確定"],
                  ["FIRST_VISIT", "初診"],
                  ["RETURN_VISIT", "複診"],
                ] as const).map(([v, label]) => (
                  <button
                    key={v}
                    type="button"
                    onClick={() => setPatient({ ...patient, visitType: v })}
                    className={`rounded-xl border-2 px-3 py-2 ${
                      patient.visitType === v
                        ? "border-sage-500 bg-sage-500/10 text-sage-700 font-bold"
                        : "border-sage-200 bg-white text-ink-700"
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </Field>
            <Field label="備註（選填，如症狀簡述）">
              <textarea
                value={patient.note}
                onChange={(e) => setPatient({ ...patient, note: e.target.value })}
                className="input min-h-20"
                maxLength={200}
              />
            </Field>
            <label className="flex items-start gap-2 text-sm text-ink-900">
              <input
                type="checkbox"
                checked={agree}
                onChange={(e) => setAgree(e.target.checked)}
                className="mt-1 size-4 accent-sage-500"
              />
              <span>
                我已閱讀並同意
                <Link href="/rules" target="_blank" className="text-sage-600 underline underline-offset-2 mx-1">
                  預約規則與個人資料告知事項
                </Link>
              </span>
            </label>
          </Card>

          {clinicType?.allowCompanions && (
            <Card className="space-y-3">
              <div>
                <h2 className="font-bold text-sage-700">
                  同行看診的家人（選填）
                  <Sub k="companions" lang={lang} />
                </h2>
                <p className="text-sm text-ink-700 mt-1">
                  同一個家庭、同一診次有多位要看診時，由 1 位代表預約 1 個時段即可，
                  到診後一起報到、依序看診，不必每人各佔一個名額。
                </p>
              </div>
              {companions.map((c, i) => (
                <div key={i} className="rounded-xl border border-sage-200 p-3 space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-wood-700">第 {i + 1} 位同行家人</span>
                    <button
                      type="button"
                      onClick={() => setCompanions(companions.filter((_, idx) => idx !== i))}
                      className="text-sm text-ink-500 underline underline-offset-2"
                    >
                      移除
                    </button>
                  </div>
                  <input
                    className="input"
                    placeholder="姓名"
                    value={c.name}
                    onChange={(e) =>
                      setCompanions(
                        companions.map((x, idx) => (idx === i ? { ...x, name: e.target.value } : x)),
                      )
                    }
                  />
                  <div className="grid grid-cols-2 gap-2">
                    <input
                      type="date"
                      className="input"
                      value={c.birthDate}
                      max={new Date().toISOString().slice(0, 10)}
                      onChange={(e) =>
                        setCompanions(
                          companions.map((x, idx) =>
                            idx === i ? { ...x, birthDate: e.target.value } : x,
                          ),
                        )
                      }
                    />
                    <select
                      className="input"
                      value={c.idType}
                      onChange={(e) =>
                        setCompanions(
                          companions.map((x, idx) =>
                            idx === i ? { ...x, idType: e.target.value as Companion["idType"] } : x,
                          ),
                        )
                      }
                    >
                      {(Object.keys(ID_TYPE_LABEL) as (keyof typeof ID_TYPE_LABEL)[]).map((t) => (
                        <option key={t} value={t}>
                          {ID_TYPE_LABEL[t]}
                        </option>
                      ))}
                    </select>
                  </div>
                  <input
                    className="input"
                    placeholder="證件號碼"
                    value={c.idNumber}
                    onChange={(e) =>
                      setCompanions(
                        companions.map((x, idx) =>
                          idx === i ? { ...x, idNumber: e.target.value.toUpperCase().trim() } : x,
                        ),
                      )
                    }
                  />
                </div>
              ))}
              {companions.length < MAX_COMPANIONS && (
                <button
                  type="button"
                  onClick={() =>
                    setCompanions([
                      ...companions,
                      { name: "", birthDate: "", idType: "NATIONAL_ID", idNumber: "" },
                    ])
                  }
                  className="btn-secondary w-full"
                >
                  ＋ 新增同行家人
                </button>
              )}
            </Card>
          )}
          <div className="flex gap-3">
            <BackButton lang={lang} onClick={() => goto(4)} />
            <button onClick={toConfirm} className="btn-primary flex-1 flex-col">
              下一步：確認預約內容
              {t("nextConfirm", lang) && <span lang={lang} className="block text-sm font-normal">{t("nextConfirm", lang)}</span>}
            </button>
          </div>
        </div>
      )}

      {step === 6 && clinicType && (
        <div className="space-y-4">
          <h1 className="text-xl font-bold text-sage-700">
            請確認預約內容
            <Sub k="stepConfirm" lang={lang} />
          </h1>
          <Card>
            <dl className="space-y-2 text-lg">
              <Row label="門診">{clinicType.name}</Row>
              <Row label="醫師">{doctorName}</Row>
              <Row label="日期">{formatDateTw(date)}</Row>
              <Row label="時段">{startTime}</Row>
              <Row label="病人">{patient.name}</Row>
              {companions.length > 0 && (
                <Row label="同行">{companions.map((c) => c.name).join("、")}（共 {companions.length + 1} 位一起看診）</Row>
              )}
              <Row label="手機">{patient.phone}</Row>
            </dl>
          </Card>
          {clinicType.requiresReview && (
            <Alert tone="warn">此門診預約送出後為「待確認」，櫃檯確認後會再通知您。</Alert>
          )}
          <div className="flex gap-3">
            <BackButton lang={lang} onClick={() => goto(5)} />
            <button
              onClick={submit}
              disabled={pending}
              className="btn-primary flex-1 disabled:opacity-50"
            >
              {pending ? "送出中…" : "確認送出預約"}
            </button>
          </div>
        </div>
      )}

      {step === 7 && result && (
        <div className="space-y-4 text-center py-6">
          <div className="text-6xl" aria-hidden>
            🦌🎉
          </div>
          <h1 className="text-2xl font-bold text-sage-700">
            {result.status === "PENDING" ? "預約已送出，待櫃檯確認" : "預約成功！"}
          </h1>
          <Card className="inline-block text-left">
            <p className="text-ink-700 text-sm">您的預約編號</p>
            <p className="text-3xl font-mono font-bold text-rose-500 tracking-wider">
              {result.bookingNumber}
            </p>
            <p className="mt-3 text-ink-900">
              {formatDateTw(date)} {startTime}｜{doctorName}｜{clinicType?.name}
            </p>
            {companions.length > 0 && (
              <p className="mt-1 text-ink-700 text-sm">
                共 {companions.length + 1} 位一起看診：{patient.name}、
                {companions.map((c) => c.name).join("、")}
              </p>
            )}
          </Card>
          {result.linked ? (
            <p className="text-ink-700 text-sm px-4">
              預約通知已透過 LINE 發送。線上預約不等於實際看診號碼，請依現場狀況候診。
            </p>
          ) : (
            <div className="px-4 text-left">
              {/* 罕見：這位病人的病歷在送出的同一瞬間被另一筆預約建立，
                  於是這個帳號沒拿到自動綁定。通知發不出去就必須明講，
                  不能讓家長以為會收到提醒。 */}
              <Alert tone="warn">
                這筆預約已成立，但尚未與您的 LINE 綁定，因此不會收到通知，
                「查詢我的預約」也看不到這一筆。看診當天請照常到櫃檯報到；
                請攜帶健保卡到櫃檯完成綁定，或致電 {CLINIC.phone} 由櫃檯協助。
              </Alert>
            </div>
          )}
          {/* 官網公告：報到才算掛號、時段開始後只保留 N 分鐘、報到要主動告知櫃檯 */}
          <div className="px-4 text-left">
            <Alert tone="warn">
              <p className="font-bold mb-1">看診當天請注意</p>
              <ul className="list-disc list-inside space-y-0.5">
                <li>
                  到櫃檯完成報到才算正式掛號，請於<strong>時段開始後 {checkinGraceMinutes} 分鐘內</strong>報到，
                  建議提早 5–10 分鐘到院。
                </li>
                <li>報到時請主動告知櫃檯您有預約並出示健保卡；系統不會自動跳出通知。</li>
                <li>
                  逾時該筆預約即取消，需重新抽現場號依序候診（
                  <Link href="/rules#missed-number" target="_blank" className="underline underline-offset-2">
                    過號後的候診順位
                  </Link>
                  ）。
                </li>
                {/* 只有平日午診有 18:00 返回時限（官網 2026-10-19 起實施）；其他診次不顯示，免得家長誤會 */}
                {weekdayAfternoon && <li>{AFTERNOON_REGISTRATION.weekdayStepAway}</li>}
                <li>
                  出發前可先查
                  <a
                    href={CLINIC.progressUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="underline underline-offset-2"
                  >
                    即時看診進度
                  </a>
                  ，掌握目前叫到幾號。
                </li>
              </ul>
            </Alert>
          </div>
          {/*
            精靈本來就問了初診／複診，但那欄位過去只進後台名單，家長端毫無回饋。
            勾了初診就把官網的「初診請攜帶」帶出來——問了卻不回應等於白問。
          */}
          {patient.visitType === "FIRST_VISIT" && (
            <div className="px-4 text-left">
              <Alert tone="info">
                <p className="font-bold mb-1">🎒 初診請攜帶</p>
                <ul className="list-disc list-inside space-y-0.5">
                  {FIRST_VISIT_ITEMS.map((t) => (
                    <li key={t}>{t}</li>
                  ))}
                </ul>
              </Alert>
            </div>
          )}
          {clinicType?.needsQuestionnaire && clinicType.questionnaireUrl && (
            <div className="px-4">
              <Alert tone="warn">
                提醒：請於看診前完成
                <a
                  href={clinicType.questionnaireUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="underline underline-offset-2 font-bold mx-1"
                >
                  門診問卷
                </a>
              </Alert>
            </div>
          )}
          <div className="flex flex-col sm:flex-row gap-3 justify-center">
            <Link href="/my" className="btn-secondary">
              查詢我的預約
            </Link>
            <Link href="/" className="btn-primary">
              回首頁
            </Link>
          </div>
        </div>
      )}
    </div>
  );
}

/**
 * 未登入時的入口：線上預約只認 LINE 身分。
 * 沒有 LINE 的家長不是被拒於門外——電話與現場掛號照舊，這裡要講清楚。
 */
function LoginGate({ lineConfigured, devLogin, lang }: { lineConfigured: boolean; devLogin: boolean; lang: Lang }) {
  // 登入會離開本頁：把語言放進登入後返回的路徑
  const next = encodeURIComponent(withLang("/book", lang));
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold text-sage-700">
        線上預約請先以 LINE 登入
        <Sub k="signIn" lang={lang} />
      </h1>
      <Card className="space-y-3 text-center">
        <p className="text-ink-900">
          登入後才能送出預約，並在 LINE 收到預約成立與看診前一天的提醒。
        </p>
        {lineConfigured ? (
          <a
            href={`/api/line/login?next=${next}`}
            className="inline-flex items-center justify-center gap-2 rounded-xl bg-[#06C755] px-6 py-3 font-bold text-white"
          >
            以 LINE 登入
            {t("signIn", lang) && <span lang={lang} className="text-sm font-normal">／{t("signIn", lang)}</span>}
          </a>
        ) : (
          <Alert tone="warn">LINE 登入目前無法使用，請致電 {CLINIC.phone} 預約。</Alert>
        )}
        {devLogin && (
          <a href={`/api/line/dev-login?next=${next}`} className="btn-secondary inline-block">
            測試登入（示範環境專用）
          </a>
        )}
      </Card>
      <Alert tone="info">
        <p className="font-bold mb-1">沒有使用 LINE 也能看診</p>
        <ul className="list-disc list-inside space-y-0.5">
          <li>直接到診所櫃檯抽號（現場掛號）。</li>
          <li>或致電 {CLINIC.phone}，由櫃檯協助登記。</li>
        </ul>
      </Alert>
      <div className="text-center">
        <Link href={withLang("/", lang)} className="text-sm text-ink-500 underline underline-offset-2">
          回首頁
        </Link>
      </div>
    </div>
  );
}

function BackButton({ onClick, lang }: { onClick: () => void; lang: Lang }) {
  return (
    <button onClick={onClick} className="btn-secondary flex-col">
      ← 上一步
      {t("back", lang) && <span lang={lang} className="block text-xs font-normal">{t("back", lang)}</span>}
    </button>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="block text-sm font-medium text-ink-900 mb-1">{label}</span>
      {children}
    </label>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex gap-3">
      <dt className="w-16 text-ink-500 shrink-0">{label}</dt>
      <dd className="font-bold text-ink-900">{children}</dd>
    </div>
  );
}
