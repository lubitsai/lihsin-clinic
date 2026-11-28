-- 每診次第一個時段不開放民眾預約的門診類型旗標（院長 2026-11-29：減重特別門診）。
-- 既有資料庫的減重特別門診同時開啟（seed 只在初次建置時寫入，不會補上）。
ALTER TABLE "clinic_types" ADD COLUMN "skip_first_slot_of_session" BOOLEAN NOT NULL DEFAULT false;
UPDATE "clinic_types" SET "skip_first_slot_of_session" = true WHERE "code" = 'WEIGHT';
