# معیارهای پذیرش نسخهٔ ۱

وضعیت‌ها: `PASS`، `FAIL`، `BLOCKED`، `NOT_TESTED`، `OUT_OF_SCOPE`. ستون «وضعیت» نتیجهٔ تست‌های خودکار است و ستون «آزمون دستی» نتیجهٔ آزمون در تلگرام واقعی. وضعیتی فقط با مدرک اجراشده تغییر می‌کند. متن کامل هر معیار در `docs/source/V11_AC_MATRIX.md` است. اولویت AC-04 طبق CLAUDE.md برابر P0 است.

## خلاصه

| AC | معیار (خلاصه) | اولویت | برش | وضعیت | آزمون دستی در تلگرام |
|---|---|---|---|---|---|
| AC-01 | مالکیت BotFather و کنترل امن توکن | P0 | بررسی مالک | NOT_TESTED | — |
| AC-02 | منوی اصلی و همهٔ دکمه‌ها کار کنند | P1 | ۱ | PASS | BLOCKED (توکن واقعی در `.env` نیست) |
| AC-03 | بازگشت به منوی اصلی در همهٔ stateها | P1 | ۱ (در هر برش دوباره) | PASS (برش ۱ تا ۶) | BLOCKED (توکن واقعی در `.env` نیست) |
| AC-04 | مدیر غیرمجاز، callback جعلی و دسترسی خارج از پرونده مسدود | P0 | ۳ | PASS | BLOCKED (توکن واقعی در `.env` نیست) |
| AC-05 | فایل رایگان فقط از مسیر مجاز و با فایل معتبر | P1 | ۱ | PASS | BLOCKED (توکن واقعی در `.env` نیست) |
| AC-06 | فایل پولی بدون پرداخت تأییدشده تحویل نشود | P0 | — | OUT_OF_SCOPE | — |
| AC-07 | تغییر فایل و قیمت بدون اثر بر حقوق قبلی | P1 | — | OUT_OF_SCOPE | — |
| AC-08 | دریافت دوبارهٔ فایل خریداری‌شده | P0 | — | OUT_OF_SCOPE | — |
| AC-09 | ثبت درخواست خدمت مجاز با کد پیگیری یکتا | P0 | ۲ | PASS | BLOCKED (توکن واقعی در `.env` نیست) |
| AC-10 | مدیر مجاز اطلاعات و مدارک پروندهٔ تخصیص‌یافته را با کنترل دسترسی ببیند | P0 | ۳ | PASS | BLOCKED (توکن واقعی در `.env` نیست) |
| AC-11 | صدور پیشنهاد قیمت و درخواست اطلاعات با نقش مجاز | P0 | ۳ | PASS | BLOCKED (توکن واقعی در `.env` نیست) |
| AC-12 | هر انتقال، رویداد و اعلان قابل retry بسازد | P1 | ۴ | PASS | BLOCKED (توکن واقعی در `.env` نیست) |
| AC-13 | جداسازی سفارش‌ها و فایل‌های کاربران؛ رد دسترسی متقاطع | P0 | ۲ | PASS | BLOCKED (توکن واقعی در `.env` نیست) |
| AC-14 | مدیریت خدمات املاک | P1 | — | OUT_OF_SCOPE | — |
| AC-15 | معرفی نمایشگاه خودرو | P2 | — | OUT_OF_SCOPE | — |
| AC-16 | سقف سه خدمت سامانهٔ تجارت | P1 | — | OUT_OF_SCOPE | — |
| AC-17 | تأیید و رد کسب‌وکار | P1 | — | OUT_OF_SCOPE | — |
| AC-18 | تحویل مخزن کامل و دستور build | P0 | ۶ | build و `make check` از clone تازه: PASS؛ تحویل مخزن به مالک: BLOCKED (مخزن remote ندارد؛ push یا bundle با مالک) | — |
| AC-19 | کنترل مالک بر VPS و DB | P0 | بررسی مالک | NOT_TESTED | — |
| AC-20 | backup رمزگذاری‌شده بیرون از VPS و آزمون restore | P0 | ۶ | سازوکار و restore در محیط جدا: PASS؛ نگهداری بیرون از سرور و restore روی رایانهٔ دیگر: BLOCKED (`OD_D10`، `OD_D11`) | BLOCKED (توکن واقعی در `.env` نیست) |
| AC-21 | حفاظت مدارک با مجوز سمت سرور، storage خصوصی و audit؛ بدون ادعای محرمانگی مطلق | P0 | ۵ | PASS (سازوکار و تست‌ها)؛ تصمیم مدت نگهداری BLOCKED (`OD_D13`) | BLOCKED (توکن واقعی در `.env` نیست) |
| AC-22 | راهنمای مدیریت و مستندات فنی | P1 | ۶ | اسناد و فرمان‌هایشان در clone تازه: PASS؛ walkthrough و تحویل ثبت‌شده: NOT_TESTED (جلسهٔ تحویل با مالک، `docs/handover.md`) | — |
| AC-23 | مالکیت دامنه و DNS | P2 | — | OUT_OF_SCOPE | — |
| AC-24 | سقف پنج خدمت حقوقی | P1 | — | OUT_OF_SCOPE | — |
| AC-25 | اتمیک‌بودن order و entitlement | P0 | — | OUT_OF_SCOPE | — |
| AC-26 | intake حقوقی فقط پس از احراز صلاحیت و پروانهٔ ارائه‌دهنده | P0 | ۳ | PASS | BLOCKED (توکن واقعی در `.env` نیست) |
| AC-27 | فایل پولی در ربات فعال نشود؛ پیش‌فرض فایل رایگان؛ بدون کارت‌به‌کارت | P0 | ۱ | PASS | BLOCKED (توکن واقعی در `.env` نیست) |
| AC-28 | طرح تداوم، دادهٔ حداقلی پروندهٔ باز و رضایت تماس | P0 | ۵ | BLOCKED (`OD_L14`، `OD_D13`)؛ runbook، نسخهٔ آفلاین و رضایت نسخه‌دار تلفن آزموده شد (PASS) | BLOCKED (توکن واقعی در `.env` نیست) |

## مدرک برش ۱

همهٔ تست‌ها updateهای تلگرام را از dispatcher واقعی می‌گذرانند، بدون شبکه (شبکهٔ Docker `internal` و مسدودسازی aiohttp)، در برابر PostgreSQL 18.7 روی tmpfs.

| AC | تست‌ها |
|---|---|
| AC-02 | `tests/test_navigation.py`: `test_each_menu_button_edits_to_its_screen_and_back_returns_home`، `test_file_screens_lead_back_home`، `test_commands_always_show_the_menu`، `test_privacy_command`؛ `tests/test_start.py` (خوش‌آمد و دکمه‌ها) |
| AC-03 | `tests/test_navigation.py`: بازگشت از هر صفحه، `/start`، `/menu`، `/cancel`، دکمهٔ قدیمی یا ناشناخته، پیام پاک‌شده (`test_screen_arrives_as_new_message_when_old_one_cannot_be_edited`) یا قدیمی‌تر از ۴۸ ساعت (`test_button_on_message_older_than_48_hours_sends_a_new_screen`)؛ `tests/test_free_files.py`: `test_out_of_range_ids_are_treated_as_old_buttons`، دکمهٔ «دوباره امتحان کنید» |
| AC-05 | `tests/test_free_files.py`: ارسال و ثبت در `file_deliveries`، فایل غیرفعال، شناسهٔ جعلی، checksum خراب (با رویداد `free_file.integrity_failed`)، فایل گم‌شده، کلیک دوباره و هم‌زمان، تلاش دوباره پس از شکست، ارسال نیمه‌کاره، `file_id` ردشده، جدابودن ارسال‌های هر نفر؛ `tests/test_catalog.py`: رد فایل غیر PDF، امضای نادرست و حجم زیاد؛ نام تصادفی؛ نبودن فایل یتیم |
| AC-27 | `tests/test_no_paid_files.py`: جدول کاتالوگ ستون قیمت ندارد، متن‌ها کلمهٔ قیمت و پرداخت ندارند، کد ربات هیچ متد یا update پرداخت ندارد (`test_bot_has_no_payment_path`)؛ `tests/test_catalog.py`: `test_catalogue_rejects_prices_payment_and_bad_fields`؛ `test_models_match_migrations` در `tests/test_migrations.py` |

| تاریخ | فرمان | نتیجه |
|---|---|---|
| ۱۴۰۵/۰۹/۲۹ (2026-12-20) | `make check` | exit 0؛ `51 files already formatted`؛ ruff `All checks passed!`؛ mypy strict `Success: no issues found in 48 source files`؛ `105 passed in 2.77s` |
| ۱۴۰۵/۰۹/۲۹ | `docker compose --profile test run --rm test sh -c 'alembic downgrade base && alembic upgrade head && alembic downgrade base && alembic upgrade head && alembic current'` | exit 0؛ `0001 (head)` (مسیر واقعی فرمان alembic که `make up` و `make migrate` استفاده می‌کنند) |
| ۱۴۰۵/۰۹/۲۹ | `make seed` دو بار روی DB توسعه | بار اول `sample-1: added`، `sample-2: added`؛ بار دوم `already present` |
| ۱۴۰۵/۰۹/۲۹ | `docker compose run --rm bot python -m app.cli check-config` | ۴ مورد مانع production: `TODO_OWNER` در `PRIVACY` و `WELCOME`، ۲ فایل نمونهٔ فعال، رمز DB توسعه |
| ۱۴۰۵/۰۹/۲۹ | اجرای ربات در کانتینر با توکن ساختگی و `TELEGRAM_PROXY_URL` میزبان | تلگرام پاسخ `Unauthorized` داد: کانتینر از راه proxy به تلگرام می‌رسد. توکن ساختگی در log نیامد |
| ۱۴۰۵/۰۹/۲۹ | `make up` | BLOCKED: `BOT_TOKEN` و `OWNER_TELEGRAM_ID` در `.env` مقدار نمونه دارند؛ ربات با پیام `Configuration error in environment variables: BOT_TOKEN (value_error), OWNER_TELEGRAM_ID (int_parsing)` متوقف می‌شود |

بازبینی `verifier` (یک بار، ۱۴۰۵/۰۹/۲۹): یک یافتهٔ P1 (شاخهٔ commit‌شده migration را اجرا نمی‌کرد) و سیزده یافتهٔ P2. P1 در `eb17e83` رفع شد. P2های ۲ تا ۱۰، ۱۲، ۱۳ و ۱۴ در commitهای `fa9aa28`، `ccdbdb4`، `b58a628`، `b9a82c8` و همین سند رفع شدند. یافتهٔ ۱۱ (ارسال دوباره پس از timeout) در `docs/backlog.md` است.

### آزمون دستی در تلگرام (به‌عهدهٔ مالک)

پیش‌نیاز: در `.env` مقدار واقعی `BOT_TOKEN`، `OWNER_TELEGRAM_ID` و `TELEGRAM_PROXY_URL` (اگر کانتینر مستقیم به تلگرام نمی‌رسد). سپس `make up` و `make seed`.

| # | گام | نتیجهٔ مورد انتظار | AC |
|---|---|---|---|
| ۱ | بازکردن `t.me/<نام ربات>?start=tg_channel` و زدن Start | پیام خوش‌آمد با سه دکمه | AC-02 |
| ۲ | «فایل‌های رایگان» → «نمونهٔ آزمایشی ۱» | همان پیام ویرایش می‌شود؛ نوع PDF و حجم با رقم فارسی | AC-02، AC-05 |
| ۳ | «دریافت فایل»، و فوراً دوباره روی همان دکمه | یک PDF و پیام «فرستادیم»؛ کلیک دوم فقط «این فایل همین حالا فرستاده شد.» | AC-05 |
| ۴ | بازکردن PDF | متن «SAMPLE FILE … NO LEGAL CONTENT»؛ هیچ قیمت یا شمارهٔ کارتی در هیچ صفحه‌ای | AC-05، AC-27 |
| ۵ | «بازگشت» و «منوی اصلی» از هر صفحه؛ `/menu`؛ `/cancel` | همیشه به منوی اصلی | AC-03 |
| ۶ | «حریم خصوصی» و «درخواست بررسی قرارداد» | متن‌ها خوانا، راست‌به‌چپ، با جای خالی TODO_OWNER | AC-02 |
| ۷ | فرستادن یک متن و یک عکس | پاسخ «ذخیره نشد» و دکمهٔ منوی اصلی | AC-03 |
| ۸ | کلیک روی دکمهٔ یک پیام قدیمی بالای گفتگو | «این دکمه قدیمی است.» و منوی اصلی | AC-03 |
| ۹ | بستن ربات (Stop) و دوباره Start | `make logs` رویدادهای `user.blocked_bot` و `user.started` را بدون متن نشان می‌دهد | — |
| ۱۰ | `make ps` | سرویس `bot` در وضعیت `healthy` | — |


## مدرک برش ۲

همان محیط برش ۱: updateها از dispatcher واقعی می‌گذرند، بدون شبکه، روی PostgreSQL 18.7. کاربر A شناسهٔ تلگرام ۱۱۱ و کاربر B شناسهٔ ۲۲۲ است.

| AC | تست‌ها |
|---|---|
| AC-09 | `tests/test_request_form.py`: `test_full_flow_records_one_request_with_a_tracking_code` (یک ردیف `pending_review`، پاسخ‌های رمزشده، رویداد تاریخچه، رضایت `intake_terms`، انتقال مدرک، کد تنها در خط خود در `<code>` و در پیام جدید)؛ یکتایی: `test_tracking_codes_use_unambiguous_characters`، `test_two_people_get_different_codes`، `test_a_code_already_taken_is_not_reused` و قید `uq_service_requests_tracking_code`؛ کلیک دوباره و هم‌زمان: `test_pressing_submit_twice_records_one_request`، `test_concurrent_submit_records_one_request` (یک درخواست، یک پیام کد، بدون پیام خطا)؛ فقط خدمت مجاز: `test_service_is_open_only_with_a_verified_valid_licence` (غیرفعال، بی‌پروانه، `pending`، `revoked`، منقضی)، `test_submit_after_the_service_closed_keeps_the_draft`، `test_a_draft_of_a_closed_service_cannot_be_reopened`؛ مهلت قانونی و ثبت ناقص: `test_legal_deadline_stops_the_request`، `test_submit_with_a_deadline_or_missing_answer_is_refused`؛ شکست پیام کد: `test_code_message_failure_shows_the_code_instead_of_an_error` |
| AC-13 | `tests/test_my_requests.py`: `test_my_requests_lists_only_own_requests`، `test_b_cannot_open_a_request_of_a_by_id`، `test_missing_and_foreign_ids_get_the_same_answer`، `test_service_layer_refuses_foreign_reads`، `test_b_cannot_act_on_the_draft_of_a` (ده عمل فرم با شناسهٔ پیش‌نویس A)، `test_b_cannot_remove_a_document_of_a`، `test_b_cannot_see_the_documents_of_a_in_its_own_form`، `test_the_same_file_from_two_people_is_two_documents`، `test_b_cannot_get_the_code_of_a_with_the_submitted_draft_id`، `test_intake_service_never_returns_a_foreign_draft`، `test_refusals_are_logged_with_ids_only_and_no_content`؛ `tests/test_uploads.py`: فایل روی دیسک رمزشده است و فقط با زمینهٔ خودش باز می‌شود، نام فایل در DB رمزشده است |
| AC-03 | `tests/test_request_form.py`: `test_every_step_shows_progress_back_menu_and_cancel`، `test_menu_command_says_the_draft_was_kept`، `test_cancel_command_pauses_the_form_and_keeps_answers`، `test_any_other_button_closes_the_form`، `test_confirm_screen_has_the_main_menu`، `test_second_tap_on_restart_leaves_no_form_open_behind_the_menu`، `test_malformed_form_buttons_take_the_old_button_path`؛ `tests/test_navigation.py` با منوی چهاردکمه‌ای |

مدرک‌های دیگر این برش: `tests/test_uploads.py` (نوع با پسوند و امضا، سقف حجم پیش و پس از دانلود، سقف ۱۰ مدرک با ۱۳ ارسال هم‌زمان، تکراری، خطای دانلود، caption، حذف مدرک و فایل، فایل در مرحلهٔ نادرست یا بیرون از فرم دانلود نمی‌شود، ردیف و فایل با هم می‌مانند یا با هم می‌روند)؛ `tests/test_crypto_and_dates.py` (زمینه، دست‌کاری، کلید دیگر، کلید نامعتبر بی‌آنکه مقدارش چاپ شود؛ نوروز ۱۳۹۹ تا ۱۴۰۹ و پایان سال کبیسه)؛ `tests/test_flows_doc.py` (متن‌های `flows.md` با `fa.py` یکی‌اند)؛ `tests/test_startup_and_health.py` (خدمت و وکیل نمونه و کلید آزمایشی منتشرشده جلوی production را می‌گیرند).

| تاریخ | فرمان | نتیجه |
|---|---|---|
| ۱۴۰۵/۰۹/۲۹ (2026-12-20) | `make check` | exit 0؛ `69 files already formatted`؛ ruff `All checks passed!`؛ mypy strict `Success: no issues found in 66 source files`؛ `244 passed` |
| ۱۴۰۵/۰۹/۲۹ | `docker compose --profile test run --rm test sh -c 'alembic downgrade base && alembic upgrade head && alembic downgrade base && alembic upgrade head && alembic current'` | exit 0؛ `0002 (head)` |
| ۱۴۰۵/۰۹/۲۹ | `make migrate` و `make seed` دو بار روی DB توسعه | بار اول `sample-contract-review: added`؛ بار دوم `already present` |
| ۱۴۰۵/۰۹/۲۹ | `docker compose run --rm bot python -m app.cli check-config` | ۸ مورد مانع production: `TODO_OWNER` در `INTAKE_TERMS`، `OFFICE_CONTACT`، `PRIVACY` و `WELCOME`؛ ۲ فایل نمونه؛ ۱ خدمت نمونه؛ ۱ وکیل نمونه؛ رمز DB توسعه. (کلید آزمایشی را خود ربات هنگام شروع بررسی می‌کند، چون `check-config` کلید را نمی‌خواند) |
| ۱۴۰۵/۰۹/۲۹ | `make up` | BLOCKED: `Configuration error in environment variables: BOT_TOKEN (value_error), OWNER_TELEGRAM_ID (int_parsing), DATA_ENCRYPTION_KEY (missing)` |

بازبینی `verifier` (یک بار، ۱۴۰۵/۰۹/۲۹، روی `71498c3`): بدون P0؛ یک P1 و پانزده P2.

| یافته | رفع |
|---|---|
| F1 (P1): خطای بعد از commit ردیف مدرک، فایل رمزشده را پاک می‌کرد و ردیف بی‌فایل می‌ماند | `58d31d8`: فایل فقط وقتی پاک می‌شود که ردیف commit نشده باشد؛ دو تست برای خطای پیش و پس از commit |
| F2: پس از ثبت، شکست پیام کد «انجام نشد» نشان می‌داد | `d7ae961`: اول پیام کد، بعد بستن پیام مرور؛ اگر پیام کد نرود، کد جای پیام مرور را می‌گیرد |
| F3: مرور ممکن بود از سقف ۴۰۹۶ تلگرام بگذرد و ثبت ناممکن شود | `d7ae961`: نسخهٔ نمایشی شرح کوتاه می‌شود؛ تست با ۲۰۰۰ emoji و تست جا برای متن شرایط |
| F4: دانلودی که بعد از ترک فرم تمام می‌شد، ضمیمه می‌شد و فرم را دوباره باز می‌کرد | `58d31d8` |
| F5: متن دوم در مرحلهٔ ۴ پاسخ نادرست «منتظر متن نیست» می‌گرفت | `d7ae961` |
| F6: کلیک دوم روی «شروع از اول» منو نشان می‌داد ولی فرم باز می‌ماند | `d7ae961` |
| F7، F8: متن‌هایی که بیش از رفتار ربات وعده می‌دادند | `ea164e4` |
| F9: `flows.md` با کد نمی‌خواند | `ea164e4` |
| F10: پیش‌نویس خدمت بسته از «درخواست‌های من» باز می‌شد و مدرک می‌گرفت | `58d31d8` |
| F11: تست‌هایی که کمتر از ادعایشان را ثابت می‌کردند | `d7ae961`، `58d31d8`: هم‌زمانی، caption، «ادامه» جعلی، ثبت B با پیش‌نویس ثبت‌شدهٔ A، برچسب نقش در log |
| F13: نسخهٔ رضایت با تغییر متن شرایط عوض نمی‌شد | `ea164e4`: تستی که hash متن را به `TERMS_VERSION` می‌بندد |
| F14: صفحهٔ تأیید انصراف دکمهٔ منوی اصلی نداشت | `d7ae961` |
| F15: کلید آزمایشی منتشرشده در production رد نمی‌شد | `59fde67` |
| F12: پروانهٔ `verified` بدون ثبت تأییدکننده | برش ۳ (همراه `staff_members`)؛ در `docs/backlog.md` |
| F16: فایل یتیم پس از توقف برنامه؛ PDF با بایت‌های اضافه بعد از `%%EOF` | در `docs/backlog.md` |

### آزمون دستی برش ۲ در تلگرام (به‌عهدهٔ مالک)

پیش‌نیاز: پیش‌نیاز برش ۱، به‌علاوهٔ `DATA_ENCRYPTION_KEY` در `.env` (ساخت با `./compose run --rm bot python -m app.cli generate-key`). سپس `make up`، `make migrate` و `make seed`.

| # | گام | نتیجهٔ مورد انتظار | AC |
|---|---|---|---|
| ۱ | منوی اصلی → «درخواست بررسی قرارداد» → «شروع» | معرفی خدمت نمونه، سپس «مرحلهٔ ۱ از ۵» با دکمه‌های نقش، بازگشت، منوی اصلی و انصراف | AC-09، AC-03 |
| ۲ | پاسخ مرحله‌ها، نوشتن شرح، فرستادن یک PDF و یک عکس، «ادامه» | هر پاسخ همان پیام را ویرایش می‌کند؛ پاسخ به متن و فایل پیام جدید است؛ مرور همهٔ پاسخ‌ها را نشان می‌دهد | AC-09 |
| ۳ | «ثبت درخواست» و فوراً دوباره | یک پیام جدید با کد `XXXX-XXXX` تنها در یک خط که با یک لمس کپی می‌شود؛ کلیک دوم فقط «این درخواست قبلاً ثبت شده است.» | AC-09 |
| ۴ | «درخواست‌های من» → درخواست | کد، وضعیت «در انتظار بررسی»، زمان ثبت به تاریخ شمسی و ساعت تهران | AC-09 |
| ۵ | با حساب تلگرام دوم: «درخواست‌های من» | فهرست خالی؛ کد حساب اول هیچ‌جا دیده نمی‌شود | AC-13 |
| ۶ | فرم را تا مرحلهٔ ۳ پر کنید، `/menu` بزنید، ربات را با `./compose restart bot` دوباره راه بیندازید، دوباره «درخواست بررسی قرارداد» | «درخواست نیمه‌تمام» با مرحلهٔ فعلی؛ «ادامه» همان‌جا را باز می‌کند | AC-09 |
| ۷ | در مرحلهٔ ۴ به منو بروید و یک متن بفرستید | متن ذخیره نمی‌شود و پاسخ «ذخیره نشد» می‌آید | AC-03 |
| ۸ | فرستادن فایل Word یا فایل بزرگ‌تر از ۱۵ مگابایت در مرحلهٔ ۵ | پیام خطا با راه درست؛ چیزی ذخیره نمی‌شود | — |
| ۹ | پاسخ «بله» به مهلت قانونی | متن ارجاع به دفتر؛ ثبت ممکن نیست تا پاسخ عوض شود | — |
| ۱۰ | `./compose exec bot ls /data/uploads` و `make logs` | فایل‌ها نام تصادفی دارند و محتوایشان خوانا نیست؛ log فقط شناسه و نام رویداد دارد، بدون متن شرح یا نام فایل | AC-13 |


## مدرک برش ۳

همان محیط برش‌های ۱ و ۲. مالک شناسهٔ تلگرام ۹۰۰۰۰۱، وکیل خدمت ۹۰۰۰۰۲، مراجع A ۱۱۱ و مراجع B ۲۲۲. `make_service` وکیل را به ارائه‌دهنده وصل می‌کند و پروانه را با OWNER تأیید می‌کند، پس هر تست از همان trigger گیت پروانه می‌گذرد. اعلان‌ها با اجرای واقعی worker (`run_once`) فرستاده می‌شوند.

| AC | تست‌ها |
|---|---|
| AC-04 | `tests/test_staff_access.py`: `test_staff_command_from_a_customer_looks_like_unknown_text` (با رویداد `staff.access_denied`)، `test_forged_staff_buttons_from_a_customer_are_treated_as_expired` (ده دکمهٔ جعلی `s:`؛ هیچ اثری از پرونده و هیچ ردیف دسترسی)، `test_deactivated_staff_lose_the_panel_at_once`، `test_operator_and_editor_see_no_cases` (پرونده، مدرک با ردیف `denied`، صف، پرسش، تیم)، `test_lawyer_of_one_service_cannot_open_another_services_case_by_id` (کاربر A پروندهٔ B را با شناسه می‌خواهد: نمایش، مدرک، پرسش، پیشنهاد، رد؛ و صف)، `test_search_does_not_find_a_case_outside_ones_services`، `test_owner_cannot_quote_or_reject_even_with_forged_buttons`، `test_lawyer_cannot_use_owner_buttons`، `test_customer_cannot_open_someone_elses_question_or_offer` (`a:`، `o:` و `in:` جعلی)، `test_document_of_a_draft_is_never_shown_to_staff`، `test_a_removed_lawyer_rejoining_as_plain_admin_sees_none_of_the_old_cases`، `test_a_removed_lawyer_can_be_linked_again_with_a_lawyer_invite`، `test_customer_cannot_press_the_buttons_of_someone_elses_live_input`، `test_a_lawyer_removed_mid_press_cannot_finish_a_change`؛ `tests/test_texts.py`: `test_slice3_callback_data_fits_at_its_largest` و `request_detail` با دو شناسهٔ بزرگ |
| AC-10 | `tests/test_case_view.py`: `test_lawyer_opens_the_case_from_the_queue_as_a_protected_message` (`protect_content` و ردیف حذف ۲۴ساعته)، `test_document_is_sent_decrypted_protected_and_logged` (بایت‌ها برابر اصل، نام `<کد>-1.pdf`، ردیف `sent`، نام اصلی در log نیست)، `test_missing_or_altered_file_is_reported_and_logged`، `test_telegram_error_while_sending_a_document`، `test_owner_sees_every_case_and_may_ask_but_not_quote`، `test_staff_home_shows_counts_and_the_owner_sees_the_telegram_line`، `test_search_by_tracking_code_opens_the_case`، `test_long_texts_are_shortened_to_fit_one_message`؛ و ردیف‌های `denied` در AC-04 |
| AC-11 | `tests/test_information_request.py`: `test_question_round_trip` (پرسش رمزشده، رویداد کارمند، اعلان به مراجع، پاسخ متن و فایل، بازگشت به `pending_review`، اعلان به وکیل، پاسخ در پرونده، هیچ متنی در log)، `test_question_is_sent_once_on_a_double_tap`، `test_rewrite_and_cancel`، `test_files_are_not_downloaded_while_staff_type`، `test_answer_kept_when_leaving_and_empty_answer_refused`، `test_answer_after_the_request_was_rejected_is_refused`؛ `tests/test_quotes.py`: `test_quote_steps_and_offer_to_the_customer` (رقم فارسی، مبلغ نادرست، دامنهٔ رمزشده، اعتبار ۷ روز، متن «پذیرش یعنی قرارداد نیست»)، `test_accept_then_share_own_phone` (شمارهٔ دیگری رد؛ شمارهٔ خود رمزشده با رضایت `phone_contact` نسخهٔ ۱؛ در log نیست)، `test_phone_can_be_declined_and_is_not_asked_again`، `test_decline_closes_the_request`، `test_accept_counts_once_and_decline_after_accept_is_refused`، `test_worker_expires_an_offer_and_both_sides_are_told` (و پیشنهاد دوباره)، `test_accepting_a_late_offer_expires_it_in_the_same_step`، `test_quote_refused_when_the_licence_is_no_longer_valid`، `test_quote_only_from_review_or_after_expiry`، `test_reject_with_a_reason` |
| AC-26 | `tests/test_licence_gate.py`: `test_full_path_from_cli_to_an_open_service` (CLI → دعوت → پیوستن → تأیید → فعال‌سازی، با audit)، `test_revoking_the_licence_closes_the_service`، `test_deactivating_the_lawyer_closes_their_services`، `test_expired_licence_cannot_be_verified`، `test_only_the_owner_verifies_in_the_service_layer`، `test_service_open_needs_an_active_linked_lawyer`، `test_trigger_refuses_activation_without_a_verified_licence`، `test_trigger_refuses_verification_by_anyone_but_the_owner`، `test_petition_drafting_is_refused_everywhere` (CLI، CHECK در DB و گیت)، `test_petition_ban_is_not_fooled_by_spelling` (پنج نوشتار)، `test_ordinary_service_texts_pass_the_folded_ban`، `test_migration_turns_verified_by_nobody_into_pending`؛ دعوت: `test_invites_expire_and_are_not_referrals`، `test_operator_invite_from_the_team_screen`، `test_owner_sync_from_configuration`؛ `tests/test_startup_and_health.py`: خدمت نمونه فقط پس از تأیید و فعال‌سازی باز است |
| AC-03 | `tests/test_case_view.py`: `test_every_slice3_screen_has_a_way_out_and_menu_closes_inputs` (شانزده صفحهٔ کارکنان و صفحهٔ پاسخ مراجع؛ `/menu` همیشه منوی اصلی و هیچ ورودی متمرکز نمی‌ماند)؛ `tests/test_information_request.py`: `test_answer_kept_when_leaving_and_empty_answer_refused` |

مدرک‌های دیگر این برش: `tests/test_notifications.py` (اعلان «درخواست تازه» در همان تراکنش ثبت با فقط شناسه؛ ارسال یک‌باره؛ بازگشت به OWNER وقتی وکیل غیرفعال است؛ مسدودکردن ربات → `undeliverable` و `blocked_bot` و هشدار در پرونده و صفحهٔ اول کارکنان؛ فاصلهٔ تلاش ۳۰ ثانیه، ۲ دقیقه، ۱۰ دقیقه، ۱ ساعت و `failed` پس از ۵ تلاش؛ `RetryAfter`؛ `chat not found`؛ حذف پیام‌های protected پس از ۲۴ ساعت با نتیجه‌های `deleted`، `gone` و `too_old`)؛ `tests/test_crypto_and_dates.py` و `test_jalali_dates_for_the_cli` (تاریخ شمسی CLI).

| تاریخ | فرمان | نتیجه |
|---|---|---|
| ۱۴۰۵/۰۹/۲۹ (2026-12-20) | `make check` پیش از بازبینی | exit 0؛ `97 files already formatted`؛ ruff `All checks passed!`؛ mypy strict `Success: no issues found in 94 source files`؛ `302 passed in 45.14s` |
| ۱۴۰۵/۰۹/۲۹ | `make check` پس از رفع یافته‌های verifier | exit 0؛ `98 files already formatted`؛ ruff `All checks passed!`؛ mypy strict `Success: no issues found in 95 source files`؛ `314 passed in 44.32s` |
| ۱۴۰۵/۰۹/۲۹ | `docker compose --profile test run --rm test sh -c 'alembic downgrade base && alembic upgrade head && alembic downgrade base && alembic upgrade head && alembic current'` | exit 0؛ `0003 (head)`؛ پس از migration 0004 دوباره: exit 0؛ `0004 (head)` |
| ۱۴۰۵/۰۹/۲۹ | روی DB توسعه: `alembic downgrade base`، `alembic upgrade head`، `alembic current` (با `docker compose run --rm migrate`) | هر سه exit 0؛ `0003 (head)`. DB توسعه که فقط دادهٔ نمونه داشت خالی و دوباره ساخته شد |
| ۱۴۰۵/۰۹/۲۹ | `make migrate` پس از 0004 | exit 0؛ `alembic current` → `0004 (head)` |
| ۱۴۰۵/۰۹/۲۹ | `make seed` پس از آن، و دوباره | بار اول `sample-1`، `sample-2` و `sample-contract-review: added`؛ بار دوم `already present` |
| ۱۴۰۵/۰۹/۲۹ | `python -m app.cli add-lawyer --name … --licence-number 5555 --issuer … --valid-until 1406/09/30` | `added lawyer id=2; the licence waits for the OWNER to verify it` |
| ۱۴۰۵/۰۹/۲۹ | همان با `--valid-until 1404/12/30` (۳۰ اسفند در سال غیرکبیسه) | exit 2؛ `rejected: --valid-until must be a Jalali date such as 1406/12/29` |
| ۱۴۰۵/۰۹/۲۹ | `python -m app.cli set-service … --title "تنظیم دادخواست"` | exit 2؛ `rejected: a service offering «تنظیم دادخواست» is not allowed` |
| ۱۴۰۵/۰۹/۲۹ | `docker compose run --rm bot python -m app.cli check-config` | exit 1؛ ۷ مورد مانع production: `TODO_OWNER` در `AGREEMENT_NEXT_STEP`، `INTAKE_TERMS`، `OFFICE_CONTACT`، `PRIVACY` و `WELCOME`؛ ۲ فایل نمونه؛ رمز DB توسعه. خدمت نمونه دیگر فهرست نمی‌شود چون پس از migration 0003 غیرفعال است |
| ۱۴۰۵/۰۹/۲۹ | `make up` | BLOCKED: `container intake-bot-bot-1 is unhealthy`؛ log ربات: `Configuration error in environment variables: BOT_TOKEN (value_error), OWNER_TELEGRAM_ID (int_parsing), DATA_ENCRYPTION_KEY (missing)`. سرویس `bot` پس از آن با `docker compose stop bot` متوقف شد |

بازبینی `verifier` (یک بار، ۱۴۰۵/۰۹/۲۹، روی `cb9b09d`): بدون P0؛ یک P1 و پانزده P2. verifier خودش `make check` را اجرا کرد (`302 passed`) و یافته‌ها را با تست‌های موقت بیرون از مخزن بازتولید کرد.

| یافته | رفع |
|---|---|
| F1 (P1): وکیل غیرفعال‌شده با دعوت سادهٔ ADMIN همهٔ پرونده‌های ارائه‌دهندهٔ قبلی را دوباره می‌دید | `82d3fea`: غیرفعال‌سازی پیوند ارائه‌دهنده را قطع می‌کند؛ پیوستن دوباره پیوند کهنه را پاک می‌کند؛ دو تست |
| F3: اعلان کارکنان به وکیلی می‌رفت که پیش از ارسال برداشته شده بود | `04159b8`: گیرنده هنگام ارسال دوباره تعیین می‌شود؛ تست |
| F4: پیام نرسیده به کارکنان «پیام به مراجع نرسید» شمرده می‌شد | `04159b8`؛ تست |
| F5: ممنوعیت «تنظیم دادخواست» با نیم‌فاصله، ي عربی، دو فاصله یا NBSP دور زده می‌شد | `5448a5d` و migration 0004؛ تست پنج نوشتار |
| F9: `QUOTE_ACCEPT_CONFIRM` اطمینان حقوقی می‌داد («تعهدی برای پرداخت ندارید») | `8c79e0d`: فقط روند را می‌گوید. دو متن دیگر این یافته (`PRIVACY` و «فقط برای همین درخواست» در متن تلفن) برای تصمیم مالک ماند |
| F10: تست `in:` جعلی شناسهٔ ورودی حذف‌شده را می‌زد و چیزی را ثابت نمی‌کرد | `095a7ba`: تست با ورودی زندهٔ A |
| F12: وکیلی که وسط کلیک غیرفعال شد می‌توانست کار را تمام کند | `c116dde`: ردیف کارمند زیر قفل دوباره خوانده می‌شود؛ تست |
| F2، F6، F7، F8، F11، F13، F14، F15، F16 | در `docs/backlog.md` با برش پیشنهادی |

### آزمون دستی برش ۳ در تلگرام (به‌عهدهٔ مالک)

پیش‌نیاز: پیش‌نیاز برش ۲، و یک حساب تلگرام دوم برای نقش وکیل (و ترجیحاً سومی برای مراجع). سپس `make up`، `make migrate` و `make seed`.

| # | گام | نتیجهٔ مورد انتظار | AC |
|---|---|---|---|
| ۱ | با حساب مالک: `/staff` | «پنل کارکنان»، نقش «مالک»، آخرین ارتباط با تلگرام، دکمه‌های «صف درخواست‌ها»، «جست‌وجوی کد پیگیری»، «کارکنان» و «وکیل‌ها و خدمت‌ها» | AC-10 |
| ۲ | با حساب مراجع: `/staff` | همان پاسخ متن ناشناخته؛ هیچ نشانی از پنل | AC-04 |
| ۳ | مالک: «وکیل‌ها و خدمت‌ها» → خدمت نمونه | «غیرفعال» و فهرست کمبودها: پروانه تأیید نشده، وکیل به حساب تلگرام وصل نیست. «فعال کردن» رد می‌شود | AC-26 |
| ۴ | مالک: وکیل نمونه → «لینک دعوت برای این وکیل»؛ لینک را به حساب دوم بفرستید و آن را باز کنید | حساب دوم «به کارکنان دفتر پیوستید» با نقش «مدیر پرونده»؛ مالک اعلان پیوستن می‌گیرد. باز کردن دوبارهٔ لینک با حساب دیگر: «این لینک دعوت معتبر نیست…» | AC-26 |
| ۵ | مالک: «تأیید پروانه» → «بله، تأیید می‌کنم»، سپس خدمت → «فعال کردن» | «پروانه تأیید شد» و «خدمت فعال شد». حساب مراجع حالا فرم را می‌بیند | AC-26 |
| ۶ | مراجع یک درخواست ثبت می‌کند | وکیل اعلان «درخواست تازه» با دکمهٔ «باز کردن پرونده» می‌گیرد | AC-10 |
| ۷ | وکیل پرونده را باز می‌کند و «مدرک ۱» را می‌زند | پیام و فایل قابل بازارسال یا ذخیره نیستند (protected)؛ پس از ۲۴ ساعت پاک می‌شوند | AC-10 |
| ۸ | وکیل «درخواست اطلاعات» → پرسش → «فرستادن پرسش»؛ مراجع «پاسخ دادن»، متن و یک فایل، «فرستادن پاسخ» | در «درخواست‌های من» وضعیت «منتظر پاسخ شما» و بعد «در انتظار بررسی»؛ پاسخ و مدرک تازه در پرونده | AC-11 |
| ۹ | وکیل «پیشنهاد هزینه»: مبلغ با رقم فارسی، دامنه، «۷ روز»، «فرستادن پیشنهاد» | مراجع پیشنهاد را با مبلغ و دامنه و دکمه‌های پذیرش و نپذیرفتن می‌گیرد | AC-11 |
| ۱۰ | مراجع «پذیرفتن» → «بله، می‌پذیرم» → «فرستادن شمارهٔ من» | «گام بعد» (TODO_OWNER)، سؤال تلفن با دکمهٔ پایین، سپس «شماره ذخیره شد» و منوی اصلی؛ وکیل تلفن را در پرونده می‌بیند | AC-11 |
| ۱۱ | با درخواست دومی از مراجع: مراجع ربات را Stop کند و وکیل یک پرسش بفرستد | پس از چند ثانیه، پرونده «هشدار: ۱ پیام به مراجع نرسید…» و صفحهٔ اول کارکنان «پیام‌هایی که به مراجع نرسید: ۱» نشان می‌دهند | — |
| ۱۲ | مالک: «کارکنان» → وکیل → «غیرفعال کردن» → تأیید | «دسترسی برداشته شد.»؛ خدمت غیرفعال می‌شود؛ `/staff` وکیل دیگر کار نمی‌کند. (برای کار دوباره، دعوت تازه لازم است) | AC-04، AC-26 |
| ۱۳ | `make logs` | فقط نام رویداد و شناسه؛ هیچ پرسش، پاسخ، مبلغ، دامنه یا تلفنی | — |

## مدرک برش ۴

همان محیط برش ۳. اپراتور ۹۰۰۰۱۰ و ویرایشگر محتوا ۹۰۰۰۱۱. اعلان‌ها با اجرای واقعی worker (`run_once`) فرستاده می‌شوند. هر انتقال از راه دکمه‌های واقعی تلگرام ساختگی انجام می‌شود، نه با فراخوانی مستقیم service.

| AC | تست‌ها |
|---|---|
| AC-12 | `tests/test_fulfilment.py`: `test_full_path_each_step_has_its_event_and_notice` (پذیرش → قرارداد با پرداخت پیش از شروع → پرداخت → نتیجه با دو فایل → بستن؛ برای هر گام رویداد `request_status_events` با وضعیت قبل و بعد، یک ردیف `notifications` با همان `request_id` که worker می‌فرستد و `sent` می‌شود، و متن دقیق اعلان؛ مرجع پرداخت و یادداشت نتیجه رمزشده؛ فایل‌های نتیجه پس از فرستادن `accepted` و مال مراجع؛ «دریافت نتیجه» یادداشت و دو فایل را بدون `protect_content` می‌فرستد)، `test_agreement_without_payment_first_starts_the_work`، `test_a_failed_result_notice_is_retried` (خطای شبکه → `pending` با ۱ تلاش و تلاش بعدی ۳۰ ثانیه بعد → `sent` با ۲ تلاش)، `test_stop_with_a_reason_from_each_open_state` (سه وضعیت، هر کدام با دلیل در `reason_code`، کلیک دوبار یک رویداد، سه اعلان، دلیل در «درخواست‌های من»، توقف دوباره ممکن نیست)، `test_customer_cancels_before_acceptance_and_not_after` (پیشنهاد باز `withdrawn`، رویداد با کلید `cancel:{rid}`، اعلان به وکیل، بعد از پذیرش رد)، `test_cancel_closes_an_open_question`، `test_result_needs_a_note_files_wait_and_are_capped` (فایل‌ها تا فرستادن `pending`، سقف ۵، یادداشت لازم، کلیک دوبار یک رویداد و یک اعلان)، `test_only_the_lawyer_delivers_and_closes_the_owner_may_stop`، `test_agreement_date_must_be_real_not_future_not_before_submission`، `test_payment_reference_length_and_rewrite`، `test_a_missing_result_file_is_reported_and_the_rest_sent`؛ تیکت: `tests/test_support.py`: `test_new_ticket_steps_encryption_and_staff_notice`، `test_staff_answer_reaches_the_customer_and_customer_replies` (پاسخ کارکنان → `SUPPORT_REPLY_NOTICE`، پیام مراجع → `TICKET_CUSTOMER_REPLIED_STAFF`)، `test_closing_by_staff_tells_the_customer_and_blocks_new_messages`، `test_who_sees_which_ticket_and_referral_to_the_lawyer` (`TICKET_REFERRED_STAFF`)؛ اعلان‌های مالک: `tests/test_slice4_extras.py`: `test_licence_reminders_at_30_and_7_days_once_each`، `test_no_reminder_after_a_renewal_is_verified`، `test_owner_told_after_an_outage` (۵ دقیقه هیچ، ۲ ساعت بدون خط گم‌شدن، ۲۱ ساعت با آن) |
| AC-04 (دادهٔ برش ۴) | `tests/test_fulfilment.py`: `test_another_persons_request_cannot_be_cancelled_or_its_result_fetched` (کاربر B نتیجه و لغو درخواست A را با شناسه می‌خواهد: «پیدا نشد»، هیچ فایل و یادداشتی، وضعیت بی‌تغییر)؛ `tests/test_support.py`: `test_another_persons_ticket_is_not_found` (چهار دکمهٔ `tk:` جعلی)، `test_request_category_lists_only_own_requests` (دکمهٔ `in:` جعلی با شناسهٔ درخواست B)، `test_who_sees_which_ticket_and_referral_to_the_lawyer` (وکیل و ویرایشگر تیکتِ ارجاع‌نشده را نمی‌بینند؛ وکیل پس از ارجاع فقط همان را)، `test_staff_answer_reaches_the_customer_and_customer_replies` (تیکت protected، ردیف حذف ۲۴ساعته، دیدن فایل در `document_access_logs`)؛ `tests/test_fulfilment.py`: `test_only_the_lawyer_delivers_and_closes_the_owner_may_stop`؛ `tests/test_slice4_extras.py`: `test_slice4_case_actions_refused_for_other_staff` (اپراتور، ویرایشگر، وکیل خدمت دیگر و مراجع، شش دکمهٔ جعلی برش ۴؛ وضعیت بی‌تغییر و هیچ کد پیگیری نشان داده نمی‌شود)، `test_owner_only_reads_refuse_other_roles_in_the_service` (F8، با فراخوانی مستقیم service)؛ `tests/test_licence_gate.py`: `test_a_verified_licence_keeps_its_facts` (F6) |
| AC-03 | `tests/test_slice4_extras.py`: `test_every_slice4_screen_has_a_way_out_and_menu_closes_inputs` (ده صفحهٔ کارکنان و هفت صفحهٔ مراجع و مرحلهٔ نوشتن تیکت؛ `/menu` همیشه منوی اصلی و هیچ ورودی متمرکز نمی‌ماند)؛ `tests/test_navigation.py` با دکمهٔ «پشتیبانی» |

مدرک‌های دیگر این برش: `tests/test_slice4_extras.py`: `test_answer_files_stay_hidden_until_the_answer_is_sent` (F2)، `test_accepting_an_offer_keeps_a_half_written_answer` (F16)، `test_phone_replies_without_a_question_or_for_a_known_number` (F14)، `test_add_licence_from_the_cli` (F7؛ تاریخ گذشته و ارائه‌دهندهٔ ناموجود رد)، `test_slice4_callback_data_fits_at_its_largest`؛ `tests/test_licence_gate.py`: `test_a_verified_licence_keeps_its_facts` (F6)؛ `tests/test_support.py`: `test_open_ticket_and_message_limits`، `test_customer_closes_own_ticket`، `test_take_and_search_by_ticket_code`، `test_changing_the_category_many_times_keeps_one_draft` (ENG-46: بدون اصلاح، اجرای ششم خطا می‌داد)، `test_concurrent_taps_on_send_answer_store_one_reply` (سه کلیک هم‌زمان؛ با بازسازی کد قبلی ۳ پاسخ ذخیره شد و تست شکست خورد)، `test_a_redelivered_send_after_the_reply_was_stored_does_nothing`، `test_a_ticket_left_with_a_removed_lawyer_can_be_taken_and_failures_are_shown`؛ `tests/test_fulfilment.py`: `test_an_offer_withdrawn_by_a_cancel_is_not_sent_and_not_counted_as_failed`.

| تاریخ | فرمان | نتیجه |
|---|---|---|
| ۱۴۰۵/۰۹/۲۹ (2026-12-20) | `make check` پیش از بازبینی | exit 0؛ `107 files already formatted`؛ ruff `All checks passed!`؛ mypy strict `Success: no issues found in 104 source files`؛ `347 passed in 46.77s` |
| ۱۴۰۵/۰۹/۲۹ | `docker compose --profile test run --rm test sh -c 'alembic downgrade base && alembic upgrade head && alembic downgrade base && alembic upgrade head && alembic current'` | exit 0؛ `0005 (head)`. `tests/test_migrations.py` همین رفت‌وبرگشت را در `make check` هم انجام می‌دهد |
| ۱۴۰۵/۰۹/۲۹ | `make migrate`، سپس `docker compose run --rm migrate alembic current` | exit 0؛ `0005 (head)` |
| ۱۴۰۵/۰۹/۲۹ | `make check` پس از رفع یافته‌های verifier | exit 0؛ `108 files already formatted`؛ ruff `All checks passed!`؛ mypy strict `Success: no issues found in 105 source files`؛ `353 passed in 51.40s` |
| ۱۴۰۵/۰۹/۲۹ | همان رفت‌وبرگشت migration پس از 0006 | exit 0؛ `0006 (head)` |
| ۱۴۰۵/۰۹/۲۹ | `make migrate` پس از 0006 | exit 0؛ `alembic current` → `0006 (head)` |
| ۱۴۰۵/۰۹/۲۹ | `python -m app.cli add-licence --provider-id 1 --licence-number 7777 --issuer … --valid-until 1407/09/30` | `added licence id=3 (pending: verify it in /staff)` |
| ۱۴۰۵/۰۹/۲۹ | همان با `--provider-id 999` | exit 2؛ `rejected: no provider with id 999` |
| ۱۴۰۵/۰۹/۲۹ | همان با `--valid-until 1400/01/01` | پیش از اصلاح پذیرفته شد (`licence id=4`، پروانهٔ `pending` منقضی که تأییدشدنی نیست؛ در DB توسعه مانده). پس از `5f2fed4` رد می‌شود؛ آزمون `test_add_licence_from_the_cli` |
| ۱۴۰۵/۰۹/۲۹ | `docker compose run --rm bot python -m app.cli check-config` | exit 1؛ همان ۷ مورد برش ۳ (TODO_OWNER در پنج متن، ۲ فایل نمونه، رمز DB توسعه) |

بازبینی `verifier` (یک بار، ۱۴۰۵/۰۹/۲۹، روی `e5ea1b0`): بدون P0؛ یک P1 و دوازده P2، به‌علاوهٔ یک پرسش. verifier خودش `make check` را اجرا کرد (`347 passed`) و یافته‌ها را با تست موقتی که بعد پاک کرد بازتولید کرد.

| یافته | رفع |
|---|---|
| F-1 (P1): پاسخ کارکنان به تیکت با کلیک هم‌زمان چند بار ذخیره و به مراجع فرستاده می‌شد | ورودی پیش‌نویس در همان تراکنش قفل و حذف می‌شود و `support_messages.idempotency_key` یکتا (migration 0006)؛ دو تست |
| F-2: پیشنهاد یا پرسشی که مراجع پیش از ارسال اعلانش درخواست را لغو کرده بود باز هم فرستاده می‌شد | ENG-47؛ تست |
| F-3: `RESULT_FILE_MISSING` قول ارسال دوباره می‌داد؛ «پاسخ در همین ربات می‌آید» و «نتیجه همچنان در دسترس است» | متن‌ها اصلاح شد |
| F-4: کد تیکت و تأیید لغو با ویرایش پیام می‌آمدند | پیام جدید؛ صفحهٔ قبلی یادداشت می‌شود؛ تست‌ها |
| F-5: پاسخ پشتیبانیِ نرسیده به کارکنان نشان داده نمی‌شد | هشدار در نمای تیکت؛ تست |
| F-6: ENG-40 کلیدهای اعلان تیکت را رویداد می‌نامید | ENG-40 اصلاح شد؛ جدول رویداد تیکت در backlog |
| F-7: کدها وسط سطر | کد پیگیری در ارجاع و «درخواست مرتبط» و شمارهٔ مرجع پرداخت هر کدام در سطر خود با `<code>` |
| F-8: تست مدعی F8 آن را ثابت نمی‌کرد؛ دکمه‌های برش ۴ برای نقش‌های دیگر تست نداشتند | دو تست تازه (بالا) |
| F-9: پیام نتیجه دکمهٔ بازگشت نداشت | «درخواست‌های من» و «منوی اصلی»؛ تست |
| F-10: تیکتِ وکیلِ غیرفعال‌شده برداشتنی نبود | برداشتن و پاسخ آن را به کارمند فعال می‌سپارد؛ تست |
| F-11: «این پرونده پیدا نشد» برای تیکت | `TICKET_NOT_FOUND_STAFF_TOAST` |
| F-12: downgrade از 0005 اعلان‌های برش ۴ را بی‌پایان در صف می‌گذاشت و فایل نتیجه مدرک مراجع می‌شد | downgrade آن‌ها را `failed` و فایل نتیجه را `quarantine` می‌کند |
| F-13 (پرسش): ثبت قرارداد، پرداخت، نتیجه و بستن اعتبار پروانه را دوباره نمی‌سنجند | تصمیم مالک؛ در backlog |

### آزمون دستی برش ۴ در تلگرام (به‌عهدهٔ مالک)

پیش‌نیاز: پیش‌نیاز برش ۳ تا گام ۱۰ (درخواستی که مراجع پیشنهادش را پذیرفته). برای پشتیبانی، ترجیحاً حساب سومی با نقش اپراتور (از «کارکنان» → دعوت اپراتور).

| # | گام | نتیجهٔ مورد انتظار | AC |
|---|---|---|---|
| ۱ | وکیل پرونده را باز می‌کند → «ثبت قرارداد» → «امروز» → «بله، پرداخت پیش از شروع لازم است» → «ثبت قرارداد» | پرونده «منتظر پرداخت»؛ مراجع پیام تازهٔ «قرارداد ثبت شد» با گام پرداخت می‌گیرد | AC-12 |
| ۲ | وکیل «ثبت دریافت هزینه» → شمارهٔ مرجع → «ثبت دریافت» | پرونده «در حال انجام»؛ مراجع «دریافت هزینه ثبت شد» | AC-12 |
| ۳ | وکیل «فرستادن نتیجه» → یادداشت → یک PDF → «مرور و فرستادن» → «فرستادن به مراجع» | مراجع پیام تازه با یادداشت و دکمهٔ «دریافت فایل‌های نتیجه»؛ فایل قابل بازارسال است | AC-12 |
| ۴ | مراجع از «درخواست‌های من» همان درخواست → «دریافت نتیجه» | یادداشت و فایل دوباره می‌رسند | AC-12 |
| ۵ | وکیل «بستن پرونده» → تأیید | مراجع «پرونده بسته شد»؛ در «درخواست‌های من» وضعیت «بسته شد» | AC-12 |
| ۶ | با درخواست دیگر، پیش از پیشنهاد: مراجع «لغو درخواست» → تأیید | «درخواست لغو شد» با کد؛ وکیل اعلان لغو می‌گیرد؛ پرونده «مراجع لغو کرد» | AC-12 |
| ۷ | با درخواست سوم پس از پذیرش: وکیل «توقف کار» → یک دلیل → تأیید | مراجع پیام توقف با همان دلیل و دکمهٔ پشتیبانی؛ دلیل در «درخواست‌های من» | AC-12 |
| ۸ | مراجع «پشتیبانی» → «پیام تازه» → «دربارهٔ ربات» → متن → «ادامه» → «فرستادن به پشتیبانی» | کد `S-…` در پیام تازه؛ اپراتور (یا مالک اگر اپراتوری نیست) اعلان «تیکت تازه» می‌گیرد | AC-12 |
| ۹ | اپراتور تیکت را باز می‌کند → «پاسخ» → متن → «فرستادن پاسخ» | تیکت protected است؛ مراجع پیام «پاسخ پشتیبانی» با متن پاسخ می‌گیرد | AC-12 |
| ۱۰ | با حساب وکیل: تیکتی که به او ارجاع نشده را از جست‌وجو یا دکمهٔ قدیمی باز کنید | «پیدا نشد» | AC-04 |
| ۱۱ | ربات را با `make down` بیش از ۱۰ دقیقه خاموش کنید و دوباره `make up` | مالک «ربات مدتی خاموش بود…» با دو زمان می‌گیرد | AC-12 |
| ۱۲ | در هر صفحهٔ تازه `/menu` | منوی اصلی؛ نوشتن متن بعد از آن به ورودی قبلی نمی‌رود | AC-03 |
| ۱۳ | `make logs` | فقط نام رویداد و شناسه؛ هیچ یادداشت نتیجه، شمارهٔ مرجع، متن تیکت یا تلفنی |  — |

## مدرک برش ۵

همان محیط برش ۴. مدت‌های نگهداری در تست‌ها به‌صورت صریح تنظیم می‌شوند (۱۰، ۳۰ و ۲۰ روز، فقط برای آزمون؛ مدت واقعی تصمیم مالک است) و پاک‌سازی با «اکنون»ِ جلوتر اجرا می‌شود، نه با دستکاری تاریخ‌ها.

| AC | تست‌ها |
|---|---|
| AC-21 | بازبینی تهدید: `docs/security/threat-review.md`. حذف به درخواست شخص: `tests/test_privacy.py`: `test_deletion_erases_what_we_store_and_keeps_an_unlinked_skeleton` (درخواست در بررسی لغو، محتوا NULL، مدارک و فایل تیکت `deleted` و از دیسک پاک، تیکت بسته و پیام‌ها پاک، شناسهٔ تلگرام NULL، رضایت و لینک ورود و پیش‌نویس پاک، `erasure_records`؛ اعلان لغو به وکیل می‌رسد و هیچ پیامی به شخص نه)، `test_a_second_tap_or_an_old_button_changes_nothing`، `test_another_persons_button_deletes_nothing` (کاربر B دکمهٔ تأیید A را می‌زند)، `test_deletion_waits_while_the_office_is_working` (با دکمهٔ تأیید کهنه هم)، `test_a_changed_number_of_pending_requests_asks_again`، `test_active_staff_are_refused`. نگهداری: `tests/test_retention.py`: `test_unset_periods_erase_nothing`، `test_each_period_erases_only_what_is_old_enough_once` (اجرای آزمایشی چیزی را عوض نمی‌کند؛ هر مورد یک بار)، `test_an_erased_result_is_not_sent_and_staff_see_the_skeleton`، `test_orphan_files_and_unsent_result_files_are_removed`، `test_an_unfinished_input_is_dropped_after_the_draft_period`. ذخیره‌سازی خصوصی: `test_uploads_are_private_random_and_encrypted` (0700، 0600، نام ۳۲ نویسهٔ تصادفی، بدون بایت‌های PDF و بدون نام اصلی روی دیسک). گزارش دسترسی: `tests/test_access_log.py`: `test_views_and_refusals_are_logged_and_the_owner_reads_them` (دیدن، مدرک، تلاش ردشدهٔ اپراتور؛ گزارش کلی و گزارش یک پرونده)، `test_ticket_views_and_actions_are_kept` (F-6)؛ `tests/test_offline_copy.py`: `test_only_the_owner_reaches_the_privacy_panel` (چهار دکمهٔ جعلی وکیل) |
| AC-28 | `docs/runbooks/continuity.md`؛ `tests/test_offline_copy.py`: `test_the_page_holds_nothing_readable_and_opens_with_the_password` (کد، تلفن و نام وکیل در فایل نیست؛ ۶۰۰٬۰۰۰ تکرار؛ رمز نادرست رد)، `test_the_owner_gets_a_copy_from_the_panel` (بدون `protect_content`؛ ردیف `offline_copies` و `access_logs`)، `test_without_a_password_there_is_no_copy`، `test_the_daily_copy_goes_only_when_the_list_changed`، `test_the_cli_writes_a_private_copy_and_logs_it`، `test_the_cli_retention_dry_run_changes_nothing`، `test_a_short_offline_password_is_refused`؛ `test_the_pages_own_script_decrypts_it` در image آزمون skip می‌شود (Node ندارد) و روی میزبان با `tests/offline_js_check.py` اجرا شد (جدول پایین). رضایت نسخه‌دار تماس: `phone_contact` نسخهٔ ۱ از برش ۳ (`tests/test_quotes.py::test_accept_then_share_own_phone`)؛ تلفن فقط با همین رضایت در نسخهٔ آفلاین می‌آید |
| AC-03 | `tests/test_privacy.py::test_every_deletion_screen_leads_back_to_the_menu` (ح۲ → ح۱ → منو، `/privacy`، `/menu`)؛ صفحهٔ «اطلاعات شما حذف شد» دکمهٔ منوی اصلی دارد (`test_deletion_erases_…`)؛ صفحه‌های پنل مالک «بازگشت» و «پنل کارکنان» دارند (`test_views_and_refusals_…`)؛ `tests/test_navigation.py` با صفحهٔ حریم خصوصی تازه |

پس از بازبینی verifier: `tests/test_privacy.py::test_an_expired_offer_is_cancelled_with_what_staff_were_writing` (F1، F6؛ پرسش و پاسخ، دامنهٔ پیشنهاد و ورودی نیمه‌کارهٔ وکیل پاک می‌شوند)، `tests/test_retention.py::test_an_expired_offer_stays_open` (F1)، `test_a_draft_ticket_being_written_is_kept` (F9)، `test_an_erased_result_is_not_sent_and_staff_see_the_skeleton` با تلفن، پرداخت پیش از شروع و نتیجه (F5: تلفن از DB در نسخهٔ آفلاین، سپس `contact_details`، `scope_enc`، `reference_enc`، `note_enc` و `reason_enc` پاک)، `tests/test_offline_copy.py::test_the_service_itself_refuses_other_roles` (F2: وکیل، اپراتور و OWNER غیرفعال در خود service)، `test_the_cli_export_to_stdout_holds_only_the_page` (F3)، `test_uploads_and_free_files_must_be_separate_folders` (F12). سه تست F1 و F9 و تست F3 با کد پیش از اصلاح اجرا شدند و شکست خوردند.

مدرک‌های دیگر: `tests/test_access_log.py`: `test_the_staff_home_is_protected_and_deleted_later` (F15)، `test_the_48_hour_limit_counts_from_the_send_time` (F13)، `test_slice_5_buttons_fit_in_64_bytes`؛ `tests/test_notifications.py::test_protected_messages_are_deleted_after_a_day` با `sent_at`.

| تاریخ | فرمان | نتیجه |
|---|---|---|
| ۱۴۰۵/۰۹/۳۰ (2026-12-21) | `make check` پیش از بازبینی | exit 0؛ `119 files already formatted`؛ ruff `All checks passed!`؛ mypy strict `Success: no issues found in 116 source files`؛ `379 passed, 1 skipped in 83.12s` (skip: تست Node) |
| ۱۴۰۵/۰۹/۳۰ | `docker compose --profile test run --rm test sh -c 'alembic downgrade base && alembic upgrade head && alembic downgrade base && alembic upgrade head && alembic current'` | exit 0؛ `0007 (head)` |
| ۱۴۰۵/۰۹/۳۰ | downgrade 0007 → 0006 روی DB آزمون با یک کاربر حذف‌شده و یک پیام تیکت پاک‌شده، سپس upgrade | کاربر حذف‌شده `telegram_user_id = -1`، پیام blob صفربایتی؛ دوباره `0007 (head)`؛ سپس DB آزمون از نو ساخته شد |
| ۱۴۰۵/۰۹/۳۰ | `make migrate`، سپس `docker compose run --rm migrate alembic current` | exit 0؛ `0007 (head)` |
| ۱۴۰۵/۰۹/۳۰ | `uv run python -m tests.offline_js_check ~/.nvm/versions/node/v22.23.5/bin/node` (میزبان) | `decrypted 1 row(s); wrong password refused`: اسکریپت خود صفحه با WebCrypto ِNode 22 فایل را باز کرد |
| ۱۴۰۵/۰۹/۳۰ | تمرین runbook: فایل `test_the_cli_writes_a_private_copy_and_logs_it` با `--basetemp` نگه داشته و با Node باز شد | فایل 0600، ۳۹۴۹ بایت؛ با رمز ۱ ردیف و ۷ ستون؛ با رمز نادرست `WRONG`؛ کد پیگیری در متن فایل نیست. با `.env` توسعه ممکن نبود: آن `.env` توکن، شناسهٔ مالک و کلید واقعی ندارد |
| ۱۴۰۵/۰۹/۳۰ | `docker compose run --rm bot python -m app.cli check-config` | exit 1؛ ۱۰ مورد: TODO_OWNER در چهار متن (`PRIVACY` دیگر نه؛ A-41)، ۲ فایل نمونه، رمز DB توسعه، سه مدت نگهداری، `OFFLINE_COPY_PASSWORD` |
| ۱۴۰۵/۰۹/۳۰ | `make check` پس از رفع یافته‌های verifier | exit 0؛ `119 files already formatted`؛ ruff `All checks passed!`؛ mypy strict `Success: no issues found in 116 source files`؛ `387 passed, 1 skipped in 238.03s` |
| ۱۴۰۵/۰۹/۳۰ | همان رفت‌وبرگشت migration | exit 0؛ `0007 (head)` (این اصلاح‌ها migration تازه ندارند) |

بازبینی `verifier` (یک بار، ۱۴۰۵/۰۹/۳۰، روی `3f1bd50`): یک P0، یک P1 و ده P2. verifier خودش `make check` (`379 passed, 1 skipped`)، رفت‌وبرگشت migration و بررسی Node را اجرا کرد و F1 و F3 را با تست موقتی که بعد پاک کرد بازتولید کرد.

| یافته | رفع |
|---|---|
| F1 (P0): `quote_expired` پایان‌یافته حساب می‌شد، در حالی که وکیل می‌تواند دوباره پیشنهاد بدهد. حذف آن را لغو نمی‌کرد و وکیل باخبر نمی‌شد، پاک‌سازی محتوایش را پاک می‌کرد و در نسخهٔ آفلاین نمی‌آمد | به گروه «در بررسی» رفت؛ A-37، flows.md (و فهرست وضعیت‌های پایانی آن که از برش ۳ نادرست بود) و runbook اصلاح شد؛ دو تست |
| F2 (P1): فهرست پرونده‌های باز با تلفن‌ها در service نقش را نمی‌سنجید | `open_cases` خواننده می‌گیرد: OWNER فعال، `"bot"` یا `"server"`؛ ردشدن در `access_logs`؛ تست در سطح service برای پنل، گزارش و فهرست |
| F3: `export-open-cases -` خط گزارش را ته صفحه می‌نوشت و فایل با umask پیش‌فرض ساخته می‌شد | گزارش فرمان به stderr؛ runbook با `umask 077`؛ تست |
| F4: اثر انگشت نسخهٔ آفلاین با HMAC سریع، حدس رمز را از روی نسخه‌ای از DB آسان می‌کرد | کلید HMAC با PBKDF2 ۶۰۰٬۰۰۰ تکراری؛ در thread جدا |
| F5: تست‌ها بیشتر ستون‌های پاک‌شده را نمی‌سنجیدند | تست‌های بالا |
| F6: ورودی نیمه‌کارهٔ کارکنان دربارهٔ درخواست یا تیکت پاک‌شده می‌ماند | با محتوای درخواست یا تیکت پاک می‌شود؛ تست |
| F7: حذف با کارهای هم‌زمان خود شخص قفل مشترک ندارد (بازتولید نشده) | در backlog و بازبینی تهدید |
| F8: ردشدن در handler در `access_logs` نمی‌آید؛ دو بار زدن دو نسخه می‌فرستد | متن بازبینی تهدید دقیق شد؛ backlog |
| F9: پاک‌سازی می‌توانست پیش‌نویس تیکتی را که شخص هنوز می‌نوشت پاک کند | متن و فایل تازهٔ پیش‌نویس هم «در حال استفاده» است؛ تست |
| F10: flows.md ارسال دوبارهٔ خودکار پس از شکست دکمهٔ مالک را وعده می‌داد | متن مطابق کد شد |
| F11: نسخه‌های آفلاین رسیده کد درخواست لغوشده را تا نسخهٔ بعد دارند؛ `delivered` هرگز بسته نمی‌شود | یک سطر به `DELETE_CONFIRM`؛ `delivered` در backlog برای تصمیم مالک |
| F12: یکی‌بودن `UPLOADS_DIR` و `FILES_DIR` فایل‌های رایگان را به پاک‌سازی می‌داد | تنظیمات آن را رد می‌کند؛ تست |

### آزمون دستی برش ۵ در تلگرام (به‌عهدهٔ مالک)

پیش‌نیاز: پیش‌نیاز برش ۴؛ در `.env`: `OFFLINE_COPY_PASSWORD` (دست‌کم ۱۲ نویسه) و برای آزمون مدت‌های کوتاه مثل `RETENTION_DRAFT_DAYS=1`. یک حساب مراجع جدا برای حذف.

| # | گام | نتیجهٔ مورد انتظار | AC |
|---|---|---|---|
| ۱ | منوی اصلی → «حریم خصوصی» | فهرست داده‌ها، سه مدت نگهداری و دکمهٔ «حذف اطلاعات من» | AC-21 |
| ۲ | با مراجعی که درخواست در بررسی دارد: «حذف اطلاعات من» | فهرست آنچه پاک می‌شود و می‌ماند، و اینکه ۱ درخواست لغو می‌شود | AC-21 |
| ۳ | «بله، اطلاعاتم حذف شود» | پیام تازهٔ «اطلاعات شما حذف شد»؛ وکیل اعلان لغو می‌گیرد؛ پرونده در پنل «محتوای این پرونده پاک شده است» | AC-21 |
| ۴ | همان دکمه را دوباره بزنید | «اطلاعاتی از شما برای حذف نمانده است.» | AC-21 |
| ۵ | با مراجعی که پیشنهادش را پذیرفته: «حذف اطلاعات من» | «حذف اطلاعات شما الان ممکن نیست» با کد درخواست | AC-21 |
| ۶ | مالک: `/staff` → «حریم خصوصی و نگهداری» → «گزارش دسترسی» | دیدن‌های گام‌های بالا با نقش، زمان و کد | AC-21 |
| ۷ | مالک: یک پرونده → «دسترسی‌ها به این پرونده» | فقط دیدن‌های همان پرونده و مدارکش | AC-21 |
| ۸ | مالک: «فرستادن نسخهٔ آفلاین»؛ فایل را روی رایانه ذخیره و در مرورگر بدون اینترنت باز کنید | پرسش رمز؛ با رمز درست جدول درخواست‌های باز، با رمز نادرست پیام خطا | AC-28 |
| ۹ | با حساب وکیل همان دکمه‌ها (از پیام‌های قدیمی مالک forward نمی‌شوند؛ با `/staff` وکیل دکمه‌ای ندارد) | دکمه‌ای نیست | AC-21 |
| ۱۰ | یک روز بعد از گام ۸ و پس از ثبت درخواست تازه | نسخهٔ خودکار با «این نسخه خودکار فرستاده شد» | AC-28 |
| ۱۱ | `./compose run --rm bot python -m app.cli retention --dry-run` | شمار آنچه پاک می‌شد؛ چیزی پاک نمی‌شود | AC-21 |
| ۱۲ | در هر صفحهٔ تازه `/menu` | منوی اصلی | AC-03 |
| ۱۳ | `make logs` | فقط نام رویداد و شناسه؛ هیچ رمز، تلفن یا متنی | AC-21 |

## مدرک برش ۶

همهٔ آنچه در این بخش آمده در ۱۴۰۵/۱۰/۰۳ (2026-12-24) روی همین رایانه و با دادهٔ ساختگی اجرا شد. گزارش‌های جلسهٔ پیشین برش ۶ مدرک حساب نشدند؛ هر ادعا دوباره اجرا یا با کد سنجیده شد. هیچ مرحله‌ای در تلگرام واقعی آزموده نشد (توکن واقعی در `.env` نیست).

### فرمان‌ها و نتیجه‌ها

| # | چه | فرمان و جا | نتیجه |
|---|---|---|---|
| ۱ | همهٔ بررسی‌ها روی کد نهایی | `make check` روی `533bd1e` (پس از آن فقط سند تغییر کرد) | exit 0؛ «137 files already formatted»، ruff «All checks passed!»، mypy «Success: no issues found in 133 source files»، `616 passed, 1 skipped`. آزمونِ ردشده `test_offline_copy.py:72` است: node در image آزمون نیست |
| ۲ | رفت‌وبرگشت migration | در container آزمون روی `25bd79d`: `alembic downgrade base`، `upgrade head`، دوباره همین دو، `downgrade -1`، `upgrade head` | exit 0؛ نسخه‌ها به ترتیب: خالی، `0008 (head)`، خالی، `0008 (head)`، `0007`، `0008 (head)` |
| ۳ | ساخت از clone تازه (AC-18) | clone تازهٔ `01f2e54` با پروژهٔ Compose خودش؛ دقیقاً `cp .env.example .env` و `make check` | exit 0؛ `616 passed, 1 skipped` |
| ۴ | «First run» در README (AC-18، AC-22) | clone تازهٔ `25bd79d` بی image: `make migrate`، سپس `./compose run --rm --no-deps -T bot python -m app.cli generate-key` | هر دو exit 0؛ خروجی فرمان کلید فقط یک سطر (کلید ۴۴ نویسه‌ای) بود |
| ۵ | پشتیبان‌گیری و آزمون بازیابی (AC-20) | همان clone، `.env` آزمایشی و کلید پشتیبان ساختگی، ۶ نفر ساختگی با `tests/proof_seed.py`؛ `make backup`، `make restore-test`، `make backup-list`، `make backup-copy` | پشتیبان ۱۸۴۳۸۹ بایت، ۶۹ ردیف، ۱۲ فایل. «restore check passed: 69 rows in 34 tables, 11 documents (11 opened with the data key), 6 case descriptions and 20 encrypted values in all opened, 1 free files». فهرست: «restore ok 2026-12-24». checksum فایل کپی‌شده با sha256 فهرست یکی بود |
| ۶ | بازیابی واقعی طبق runbook روی «سرور تازه» (AC-20، AC-22) | clone دوم بی image، همان `DATA_ENCRYPTION_KEY`: `./compose build bot`، `./compose up -d db`، فرمان بازیابی گام ۳ با فایل کپی‌شده، سپس `make migrate` | بازیابی exit 0 با همان خط «restore check passed»؛ در پایگاه دادهٔ بازیابی‌شده ۶ درخواست و ۱۱ مدرک؛ migrate پس از آن exit 0 |
| ۷ | نبودن متن آشکار روی دیسک | در همان clone: `/proc/mounts` در container ربات؛ نام متغیرهای محیط container بازیابی | `/tmp` از نوع `tmpfs`. از متغیرهای حساس فقط `DATA_ENCRYPTION_KEY` و `DATA_ENCRYPTION_KEY_ID` به محیط بازیابی رسید؛ `BOT_TOKEN` و `BACKUP_PUBLIC_KEY` نه |
| ۸ | جدایی پروژهٔ Compose هر checkout | clone تازه روی شاخهٔ `slice-6` پس از `83af4d8`، هم‌زمان با بالا بودن محیط توسعه: `make migrate`، seed، `make backup`، `make restore-test`، با `docker events` | آزمون بازیابی گذشت (۶۹ ردیف، ۱۱ مدرک). شناسه و زمان ساخت containerهای توسعه و فهرست volumeها پیش و پس یکی بود. در ۴۴۴ رویداد، volumeهای توسعه را فقط container ربات خود این پروژه mount کرد؛ containerهای آزمون بازیابی هیچ رویداد volume نداشتند. در اجراهای ۳ تا ۷ هم وضعیت محیط توسعه پیش و پس یکی بود |
| ۹ | محیط توسعه پس از جدایی | `make up` در این checkout با volumeهای موجود | `db` سالم، migrate exit 0 (`0008`)، دادهٔ قبلی سر جایش. ربات دوباره شروع می‌شود چون `.env` پیکربندی معتبر ندارد؛ گزارشش فقط نام متغیرها و نوع خطاست |
| ۱۰ | پیام خطای پیکربندی بی مقدار | `tests/test_config_no_echo.py`: هر فیلد با مقدار نشان‌دار، در `load()` و در هشت نقطهٔ ورود (ربات، `check-config`، `add-lawyer`، `backup`، `retention`، `restore`، healthcheck، `alembic upgrade head`) | همه گذشت. همین آزمون نشت `migrations/env.py` را یافت (`input_value=...`) که در `ed13a80` رفع شد |
| ۱۱ | سنجش نقش و مالکیت در service | `tests/test_service_access.py` (ENG-63): هر تابع عمومی service با هر نقش و یک OWNER غیرفعال | پیش از اصلاح ۲۰ تابع شکست خوردند؛ پس از `e4dc162`، ۱۰۹ آزمون گذشت |
| ۱۲ | گیت production برای `PRIVACY` | `tests/test_startup_and_health.py` | تا hash متن در `fa.LEGAL_REVIEW` ثبت نشود production شروع نمی‌شود؛ با تغییر متن دوباره بسته می‌شود (`589d195`) |

### بازبینی `verifier`

یک بار روی `a144117`، با سه بررسی خواستهٔ مالک: سنجش نقش در service، باز شدن دست‌کم یک فایل و یک شرح پرونده با کلیدی جدا از پشتیبان، و نوشته نشدن متن آشکار روی دیسک. verifier در نسخهٔ جدای خودش `make check` (`492 passed, 1 skipped`) و پشتیبان‌گیری و بازیابی واقعی را اجرا کرد. نتیجه: چهار P1 (S6-V1 تا V4) و چهارده P2. بررسی ۱ گذشت؛ بررسی ۲ و ۳ شکست خوردند (V1، V2، V5). همهٔ P1ها با آزمون رفع شدند (`4bb8381`، `9087b75`، `01f2e54`) و چند P2 هم (`9087b75`، `e1af5bb`). verifier فقط همین اصلاح‌ها را روی `01f2e54` دوباره سنجید: V1 تا V5 و V7 تأیید شد، بی P0 یا P1 تازه، با سه P2 تازه (V19 تا V21). فهرست کامل با وضعیت هر یافته: `docs/backlog.md`، «برش ۶».

### وضعیت معیارها

| AC | وضعیت | مدرک |
|---|---|---|
| AC-18 | build از clone تازه PASS؛ تحویل BLOCKED | ردیف ۳ و ۴. مخزن هنوز remote ندارد؛ push یا `git bundle` با تأیید مالک (`docs/handover.md`) |
| AC-20 | سازوکار PASS؛ بیرون از سرور BLOCKED | ردیف ۵ تا ۸ و `tests/test_backup.py`. جای پشتیبان بیرون از سرور (`OD_D10`) و بازیابی روی رایانهٔ دیگر (`OD_D11`) با مالک است؛ بازیابی واقعی در clone دوم روی همین رایانه اجرا شد |
| AC-22 | اسناد PASS؛ تحویل NOT_TESTED | README، `docs/admin-guide.md`، runbookها و `docs/handover.md` هست و فرمان‌هایشان در ردیف ۴ تا ۶ اجرا شد. walkthrough و «تحویل ثبت‌شده» جلسهٔ تحویل با مالک است |
| AC-03 | PASS (خودکار) | `test_every_slice6_screen_has_a_way_out`: پنل پشتیبان → صفحهٔ کارکنان → منوی اصلی، و دکمهٔ هر دو هشدار، و `/menu` |

### آزمون دستی برش ۶ در تلگرام (به‌عهدهٔ مالک)

پیش‌نیاز: پیش‌نیاز برش ۵؛ در `.env`: `BACKUP_PUBLIC_KEY` (با `backup-keygen` روی رایانهٔ خودتان ساخته شود).

| # | گام | نتیجهٔ مورد انتظار | AC |
|---|---|---|---|
| ۱ | مالک: `/staff` → «پشتیبان‌گیری» | آخرین پشتیبان موفق (یا «هنوز ساخته نشده است») و آخرین آزمون بازیابی | AC-20 |
| ۲ | `make backup`، سپس دوباره صفحهٔ گام ۱ | پشتیبان تازه با تاریخ، اندازه و شمار ردیف و فایل | AC-20 |
| ۳ | `make restore-test BACKUP=… KEY_FILE=…` پس از ثبت دست‌کم یک درخواست با مدرک | «restore test: ok»؛ صفحهٔ گام ۱ «درست بود» | AC-20 |
| ۴ | با حساب وکیل همان دکمه | در صفحهٔ کارکنان وکیل دکمهٔ «پشتیبان‌گیری» نیست | AC-04 |
| ۵ | یک حساب مراجع در یک دقیقه پیام‌ها و کلیک‌های بسیار بفرستد | یک بار «پیام‌ها یا کلیک‌های شما پشت سر هم رسیده است…»، بعد سکوت تا پایان دقیقه | — |
| ۶ | ربات را به یک گروه اضافه کنید | ربات بی هیچ پیامی بیرون می‌رود | — |
| ۷ | در هر صفحهٔ تازه `/menu` | منوی اصلی | AC-03 |
