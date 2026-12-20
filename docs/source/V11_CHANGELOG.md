# Changelog — BRIEF v1.1

| edit | file | R2 CH-ID |
|---|---|---|
| بازنویسی D1 شامل تقدم منابع قرارداد، ثبت تعارض، آستانه blocking، سقف فرض‌های فعال و مرجع مستقل پذیرش | `V11_CORE_CHARTER.md` | CH-17، CH-18، CH-19، CH-23 |
| بازطبقه‌بندی D-01 تا D-16 با حفظ موارد blocking/assumable و وابستگی‌های R2؛ عدم تبدیل تصمیم باز به گزاره قطعی | `V11_CORE_CHARTER.md` | CH-04، CH-05، CH-06، CH-17، CH-24 |
| افزودن D-17 تا D-22 برای هویت/پروانه، پرداخت per-line، تداوم، تاریخ، staging و مرجع release | `V11_CORE_CHARTER.md` | CH-04، CH-11، CH-13، CH-18، CH-24 |
| اعمال پیش‌فرض فایل رایگان و توقف فروش پولی فایل در ربات تا تصمیم مالک | `V11_CORE_CHARTER.md` | CH-05، CH-11 |
| افزودن هدف، ورودی‌ها، §های لازم، گام‌های فقط‌خواندنی، NOT_ACCESSIBLE، خروجی، معیار خروج و verifier برای A0 | `V11_STAGE_A0.md` | CH-08، CH-19 |
| افزودن هدف، ورودی‌ها، §های لازم، ممیزی read-only، NOT_ACCESSIBLE، خروجی، معیار خروج و verifier برای A | `V11_STAGE_A.md` | CH-08، CH-14، CH-16، CH-19، CH-23 |
| افزودن due diligence provider، backup خارج از میزبان، migration runbook و آزمون دسترسی VPS به Telegram API به گیت ممیزی/انتشار | `V11_STAGE_A.md` | CH-14 |
| افزودن بررسی قیود Bot API و Local Bot API Server به‌عنوان گزینه، نه الزام | `V11_STAGE_A.md` | CH-16 |
| هم‌ترازی Stage A0 تا H با پیش‌شرط/خروجی/گیت‌های مرحله‌ای و مرجع independent verifier | `V11_STAGES_B-H.md` | CH-18، CH-19 |
| ادغام ابزارهای R1-D T1/T2 در B: تفکیک خطوط و wedge بر مبنای segment×line و داده واقعی | `V11_STAGES_B-H.md` | CH-09 |
| ادغام R1-D T3 concierge با معیارهای GO/ITERATE/KILL ازپیش‌ثبت‌شده | `V11_STAGES_B-H.md` | CH-10 |
| ادغام R1-D T4 در B/C با Stars برای فایل دیجیتال درون‌رباتی و ارجاع امکان‌پذیری و طبقه‌بندی به OD_PAY_FILE و OD_PAY_SVC | `V11_STAGES_B-H.md` | CH-11 |
| ادغام R1-D T5 در B/H با فرض‌های برچسب‌دار، ظرفیت و r* | `V11_STAGES_B-H.md` | CH-12 |
| ادغام R1-D T6 در C/G برای تداوم کانال و داده حداقلی رضایت‌محور | `V11_STAGES_B-H.md` | CH-13 |
| بازنویسی AC-01..AC-22 با ستون وضعیت آزمون، وابستگی، اولویت و مدرک؛ حفظ همه statusها در NOT_TESTED و ثبت حکم INCONSISTENT برای AC-09..AC-11 | `V11_AC_MATRIX.md` | CH-01، CH-02 |
| بازتعریف ACهای نامعین 02، 03، 13، 14، 18، 20، 21 و 22 به‌صورت گزارش‌شده و ابطال‌نشده، نه تأییدشده | `V11_AC_MATRIX.md` | CH-02 |
| بازنویسی AC-09 بدون عنوان ثابت «تنظیم دادخواست» و افزودن گیت صلاحیت/پروانه | `V11_AC_MATRIX.md` | CH-03، CH-06 |
| افزودن AC دامنه/DNS، سقف پنج خدمت، اتمیک‌بودن پرداخت/entitlement، گیت حقوقی، گیت پرداخت فایل و تداوم کانال | `V11_AC_MATRIX.md` | CH-03، CH-07، CH-13 |
| افزودن وابستگی AC-06 تا AC-08 به OD_PAY_FILE و بازتعریف خوشه مستقل از فرضیه 16/22 | `V11_AC_MATRIX.md` | CH-03، CH-05، CH-07 |
| بازنویسی state machine فایل: توقف خرید پولی در ربات تا OD_PAY_FILE؛ تفکیک ایجاد order از تأیید پرداخت/entitlement | `V11_DATA_AND_STATES.md` | CH-05، CH-07 |
| حفظ جدایی قرارداد، پرداخت و تحویل در state machine خدمت و نگه‌داشتن مسیرهای باز در OD tokens | `V11_DATA_AND_STATES.md` | CH-06، CH-11 |
| تکمیل Permission Matrix و ثبت کنترل مشاهده مدارک/عدم ادعای محرمانگی مطلق | `V11_DATA_AND_STATES.md` | CH-15 |
| افزودن payments، entitlement version/expiry و اعتبار زمانی businesses به data model | `V11_DATA_AND_STATES.md` | CH-20 |
| افزودن قید اتمیک‌بودن payment verification و entitlement و قیدهای مالی/مسیر پرداخت | `V11_DATA_AND_STATES.md` | CH-07، CH-20، CH-21 |
| افزودن قیود تداوم، consent_records و وابستگی retention/phone به OD tokens | `V11_DATA_AND_STATES.md` | CH-13، CH-20 |
| حفظ قانون Prompt Injection و اعمال دامنه read-only برای A0/A | `V11_DATA_AND_STATES.md` | CH-08، CH-19 |
| نگه‌داشتن جدول R2 Task 4 با ستون‌های پاسخ مالک و مرحله مسدود؛ پاسخ‌ها بدون فایل R2b ثبت نشده‌اند | `V11_OWNER_DECISIONS.md` | CH-01، CH-04، CH-05، CH-06، CH-11، CH-13، CH-14، CH-18، CH-24 |
| موارد شواهد غایب به‌عنوان تأیید خارجی/فنی وارد نشدند؛ تصمیم فایل همچنان فقط با OD_PAY_FILE ارجاع می‌شود | `V11_AC_MATRIX.md`; `V11_OWNER_DECISIONS.md` | CH-25 |
| اتصال آثار اقتصادی leakage به بررسی per-line و ابزار H | `V11_STAGES_B-H.md` | CH-22 |

| `[FIX-01؛ R4 L-19]` افزودن قید بررسی موردی دامنه GDPR: اصلاح برداشت از ماده 3(1)، ثبت مواد 3(2)/27 و بازماندن اثر بر کنترل‌کننده غیراروپایی | `V11_STAGE_A.md` | CH-23 |
| `[FIX-02؛ R4 L-24]` محدودکردن قاعده شواهد به وضعیت AC و حذف تقدم عمومی منابع از منشور | `V11_CORE_CHARTER.md` | CH-17 |
| `[FIX-03؛ R4 L-31، C-T4-5]` اتصال تک‌تک مفاهیم §8.1 به قاعده تصمیم؛ منع تعادل صوری بدون داده | `V11_STAGES_B-H.md` | CH-24 |
| `[FIX-04؛ R4 L-33]` افزودن کنترل پایان عمر Python 3.10 و ثبت وضعیت aiogram/PostgreSQL به‌عنوان حل‌نشده تا مشاهده شواهد | `V11_STAGE_A.md` | CH-23 |
| `[FIX-05؛ R4 L-35]` افزودن وضعیت موقت Bale/Eitaa/Rubika و trade-off تحلیل پیام‌های عمومی به ارزیابی کانال پشتیبان | `V11_STAGES_B-H.md` | — (R2 Task 1؛ بدون CH-ID مستقل در Task 5) |
| `[FIX-06؛ R4 N-B-04]` تصریح اینکه ماتریس §43 فرضیه است و انتخاب نهایی به OD_D14/مالک وابسته می‌ماند | `V11_STAGES_B-H.md` | CH-19 |
| `[FIX-07؛ R4 N-B-05]` تفکیک تقدم تحلیلی «قبل از هر پیشنهاد» از ترتیب نمایش قالب §50 | `V11_CORE_CHARTER.md` | — (R2 Task 2؛ بدون CH-ID مستقل در Task 5) |
| `[FIX-08؛ R4 N-A2-01]` ثبت تکلیف مالیاتی/حساب تجاری به‌عنوان بررسی حقوقی؛ حذف ادعای قطعی الزام داخلی و انتساب ۱۴۰۴ | `V11_STAGES_B-H.md` | CH-21 |
| `[FIX-09؛ R4 N-A2-02]` افزودن قید مشروط «حداقل ۱۵ روز» فقط برای سناریوی مهاجرت به میزبان داخلی | `V11_STAGE_A.md` | — (R2 Task 2؛ بدون CH-ID مستقل در Task 5) |
| `[FIX-10؛ R4 N-A2-03]` ادغام یادداشت `kill switch` در سناریوی تداوم L-14 و غیرقطعی نگه‌داشتن تعبیر «اینترنت طبقاتی» | `V11_STAGES_B-H.md` | CH-13 |
