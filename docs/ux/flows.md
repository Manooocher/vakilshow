# جریان‌های گفتگو

متن دقیق هر پیام در `app/texts/fa.py` است و این فایل با نام ثابت به آن اشاره می‌کند تا دو نسخهٔ متفاوت از یک متن پیدا نشود. رفتارها با تست‌های `tests/test_start.py`، `tests/test_navigation.py` و `tests/test_free_files.py` پوشش داده شده‌اند.

## برش ۱ (پیاده‌سازی‌شده)

قواعد کلی:
- فقط چت خصوصی پاسخ می‌گیرد. updateهای گروه و کانال بی‌صدا نادیده گرفته می‌شوند و کاربری ساخته نمی‌شود.
- `/start`، `/menu` و `/cancel` در هر حالتی منوی اصلی را با پیام جدید می‌آورند. `/privacy` صفحهٔ حریم خصوصی را با پیام جدید می‌آورد.
- ناوبری پیام فعلی را ویرایش می‌کند. اگر ویرایش ممکن نباشد (پیام پاک شده یا خیلی قدیمی است)، همان صفحه با پیام جدید می‌آید. «message is not modified» نادیده گرفته می‌شود.
- به هر کلیک پاسخ داده می‌شود (answerCallbackQuery).
- `callback_data`: `m:<home|files|req|priv>`، `f:<file_id>`، `g:<file_id>:<key>`؛ همه زیر ۶۴ بایت (تست `test_callback_data_fits_telegram_limit`).

| # | محرک | پاسخ (ثابت در `fa.py`) | دکمه‌ها | نوع |
|---|---|---|---|---|
| پ۱ | `/start` یا `/start <source>` | `WELCOME` | `BTN_FILES`، `BTN_REQUEST`، `BTN_PRIVACY` | پیام جدید |
| پ۲ | دکمهٔ «منوی اصلی» یا «بازگشت» از صفحه‌های سطح اول / `/menu` | `MAIN_MENU` | همان سه دکمه | ویرایش / پیام جدید |
| — | `/cancel` | `NOTHING_TO_CANCEL` | همان سه دکمه | پیام جدید |
| پ۳ | «فایل‌های رایگان» | `FILES_LIST`، یا `FILES_EMPTY` اگر فایلی نیست | عنوان هر فایل فعال (حداکثر ۲۰)، `BTN_BACK` → پ۲ | ویرایش |
| پ۴ | عنوان فایل | `FILE_DETAIL` (عنوان، توضیح، نوع، حجم با رقم فارسی) | `BTN_GET_FILE`، `BTN_BACK` → پ۳، `BTN_MAIN_MENU` | ویرایش |
| پ۵ | «دریافت فایل» | پاسخ کلیک `FILE_SENDING_TOAST`، سپس سند با caption عنوان، سپس `FILE_SENT` | `BTN_FILES`، `BTN_MAIN_MENU` | پیام جدید |
| پ۶ | «درخواست بررسی قرارداد» | `REQUEST_COMING` (شامل ارجاع کسی که مهلت قانونی دارد: TODO_OWNER) | `BTN_BACK` → پ۲ | ویرایش |
| پ۷ | «حریم خصوصی» | `PRIVACY` | `BTN_BACK` → پ۲ | ویرایش |
| پ۸ | هر متن دیگر | `UNKNOWN_TEXT` (متن ذخیره و log نمی‌شود) | `BTN_MAIN_MENU` | پیام جدید |
| پ۹ | عکس، فایل، صدا و غیره | `NON_TEXT_MESSAGE` (دانلود نمی‌شود) | `BTN_MAIN_MENU` | پیام جدید |
| پ۱۰ | دکمهٔ قدیمی یا ناشناخته | پاسخ کلیک `EXPIRED_BUTTON_TOAST`، سپس پ۲ | همان سه دکمه | ویرایش |
| پ۱۱ | خطای پیش‌بینی‌نشده | `UNEXPECTED_ERROR` (در log فقط نوع خطا) | `BTN_MAIN_MENU` | پیام جدید |

حالت‌های دریافت فایل:

| حالت | پاسخ |
|---|---|
| کلیک دوباره روی همان دکمه (هم‌زمان یا پشت‌سرهم) | پاسخ کلیک `FILE_ALREADY_SENT_TOAST`؛ چیزی دوباره ارسال نمی‌شود |
| کلیک دوباره پس از ارسال ناموفق، یا وقتی ارسال قبلی بیش از ۲ دقیقه نیمه‌کاره مانده | دوباره ارسال می‌شود |
| فایل غیرفعال، شناسهٔ ناموجود یا جعلی | پاسخ کلیک `FILE_UNAVAILABLE_TOAST`؛ فهرست تازه (پ۳) |
| شناسهٔ خارج از بازه (صفر، منفی، بیش از bigint) | مسیر دکمهٔ قدیمی (پ۱۰) |
| فایل روی دیسک نیست یا checksum نمی‌خواند | همان پاسخ بالا؛ رویداد `free_file.integrity_failed` در log |
| خطای تلگرام هنگام ارسال | `FILE_SEND_FAILED` با `BTN_RETRY` (صفحهٔ فایل با کلید تازه) و `BTN_MAIN_MENU`؛ ردیف ارسال `failed` می‌شود. اگر تلگرام `file_id` ذخیره‌شده را رد کرده باشد، پاک می‌شود و تلاش بعدی خود فایل را می‌فرستد |
| کاربر ربات را بسته است | کاربر `blocked_bot` می‌شود؛ پیامی فرستاده نمی‌شود |

ثبت منبع ورود: `t.me/<bot>?start=<source>`. فقط کدهای فهرست `REFERRAL_SOURCES` ثبت می‌شوند (پیش‌فرض `tg_channel`، `ig_bio`، `offline_event`). هر چیز دیگر با مقدار `other` ثبت می‌شود و خود مقدار ذخیره نمی‌شود. برای هر (کاربر، منبع) یک ردیف ثبت می‌شود و `first_source_code` فقط بار اول پر می‌شود.

بستن و بازکردن ربات (`my_chat_member`): وضعیت کاربر `blocked_bot` یا `active` می‌شود. `/start` هم کاربر را `active` می‌کند.

فهرست بررسی هر برش: صفحهٔ حریم خصوصی (`PRIVACY`) باید با دادهٔ تازه‌ای که آن برش ذخیره می‌کند به‌روز شود.

## ماشین وضعیت درخواست خدمت (طراحی‌شده؛ پیاده‌سازی در برش‌های ۲ تا ۴)

وضعیت‌های ماندگار در `service_requests.status`: `pending_review`, `needs_information`, `awaiting_customer_acceptance`, `awaiting_agreement`, `awaiting_payment`, `in_progress`, `delivered`, `closed`، و پایانی‌ها: `rejected`, `cancelled`, `quote_rejected`, `quote_expired`, `cancelled_by_office`.
پیش‌نویس (`draft`) در `form_drafts` است، نه در این جدول.

هر انتقال در یک تراکنش: قفل ردیف (`SELECT … FOR UPDATE` + `version`)، بررسی نقش و وضعیت قبلی در service، ثبت `request_status_events` با `idempotency_key` یکتا، و ردیف `notifications` در همان تراکنش. تکرار همان کلیک یا update، با قید یکتا رد می‌شود و پاسخ «قبلاً انجام شد» می‌گیرد.

| # | از | به | چه کسی | شرط (guard) | اعلان |
|---|---|---|---|---|---|
| 1 | (پیش‌نویس) | `pending_review` | مراجع | همهٔ مراحل فرم کامل؛ رضایت شرایط؛ «مهلت قانونی دارم» = خیر؛ خدمت فعال (وکیل با پروانهٔ تأییدشدهٔ OWNER)؛ پیش‌نویس در همان تراکنش حذف | به مراجع: کد پیگیری (پیام جدید). به کارکنان: درخواست جدید |
| 2 | `pending_review` | `needs_information` | ADMIN یا OPERATOR | متن پرسش خالی نیست | به مراجع: پرسش (پیام جدید) |
| 3 | `needs_information` | `pending_review` | مراجع (فقط مالک درخواست) | پاسخ متنی یا فایل معتبر ثبت شده | به کارکنان |
| 4 | `pending_review` | `awaiting_customer_acceptance` | ADMIN وکیلِ همان خدمت | مبلغ > ۰، دامنه، `expires_at`؛ پروانه هنوز معتبر؛ فقط یک پیشنهاد باز | به مراجع: پیشنهاد با دکمهٔ پذیرش/رد (پیام جدید) |
| 5 | `pending_review` یا `needs_information` | `rejected` | ADMIN | دلیل از فهرست + توضیح اختیاری | به مراجع |
| 6 | `awaiting_customer_acceptance` | `awaiting_agreement` | مراجع | پیشنهاد جاری و منقضی‌نشده؛ کلیک پذیرش + تأیید | به کارکنان؛ به مراجع: گام بعد و درخواست اختیاری تلفن با رضایت جدا |
| 7 | `awaiting_customer_acceptance` | `quote_rejected` | مراجع | کلیک رد + تأیید | به کارکنان |
| 8 | `awaiting_customer_acceptance` | `quote_expired` | سیستم (worker) | `now > expires_at` | به مراجع و کارکنان |
| 9 | `quote_expired` | `awaiting_customer_acceptance` | ADMIN | پیشنهاد تازه با شرایط ردیف ۴ | به مراجع |
| 10 | `pending_review` / `needs_information` / `awaiting_customer_acceptance` | `cancelled` | مراجع | پیش از پذیرش پیشنهاد؛ تأیید لغو | به کارکنان؛ تأیید به مراجع |
| 11 | `awaiting_agreement` | `awaiting_payment` | ADMIN یا OPERATOR | امضای قرارداد بیرون ربات ثبت شد (تاریخ، مرجع) | به مراجع |
| 12 | `awaiting_agreement` | `in_progress` | ADMIN | قرارداد ثبت شد و طبق قرارداد پرداخت پیش از شروع لازم نیست (با ذکر دلیل) | به مراجع |
| 13 | `awaiting_payment` | `in_progress` | ADMIN یا OWNER | پرداخت از مسیر مستقل تأیید و مرجع آن ثبت شد؛ عکس رسید به‌تنهایی کافی نیست | به مراجع |
| 14 | `in_progress` | `delivered` | ADMIN وکیلِ همان خدمت | خروجی (فایل یا یادداشت) ثبت شد | به مراجع: نتیجه (پیام جدید) |
| 15 | `delivered` | `closed` | ADMIN | پایان کار تأیید شد | به مراجع |
| 16 | `awaiting_agreement` / `awaiting_payment` / `in_progress` | `cancelled_by_office` | ADMIN | دلیل الزامی (انصراف یکی از طرفین بعد از پذیرش) — ASSUMPTION | به مراجع |

وضعیت‌های گذرای R3 (`submitted`, `quoted`, `accepted_quote`, `agreement_signed`, `payment_verified`, `ready_for_delivery`) به‌جای وضعیت، رویداد ثبت‌شده در تاریخچه‌اند (`request.submitted`, `quote.issued`, `quote.accepted`, `agreement.executed`, `payment.verified`). `on_hold` و `disputed` به backlog می‌روند.

---
