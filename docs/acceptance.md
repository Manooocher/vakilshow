# معیارهای پذیرش نسخهٔ ۱

وضعیت‌ها: `PASS`، `FAIL`، `BLOCKED`، `NOT_TESTED`، `OUT_OF_SCOPE`. ستون «وضعیت» نتیجهٔ تست‌های خودکار است و ستون «آزمون دستی» نتیجهٔ آزمون در تلگرام واقعی. وضعیتی فقط با مدرک اجراشده تغییر می‌کند. متن کامل هر معیار در `docs/source/V11_AC_MATRIX.md` است. اولویت AC-04 طبق CLAUDE.md برابر P0 است.

## خلاصه

| AC | معیار (خلاصه) | اولویت | برش | وضعیت | آزمون دستی در تلگرام |
|---|---|---|---|---|---|
| AC-01 | مالکیت BotFather و کنترل امن توکن | P0 | بررسی مالک | NOT_TESTED | — |
| AC-02 | منوی اصلی و همهٔ دکمه‌ها کار کنند | P1 | ۱ | PASS | BLOCKED (توکن واقعی در `.env` نیست) |
| AC-03 | بازگشت به منوی اصلی در همهٔ stateها | P1 | ۱ (در هر برش دوباره) | PASS (برش ۱ و ۲) | BLOCKED (توکن واقعی در `.env` نیست) |
| AC-04 | مدیر غیرمجاز، callback جعلی و دسترسی خارج از پرونده مسدود | P0 | ۳ | NOT_TESTED | — |
| AC-05 | فایل رایگان فقط از مسیر مجاز و با فایل معتبر | P1 | ۱ | PASS | BLOCKED (توکن واقعی در `.env` نیست) |
| AC-06 | فایل پولی بدون پرداخت تأییدشده تحویل نشود | P0 | — | OUT_OF_SCOPE | — |
| AC-07 | تغییر فایل و قیمت بدون اثر بر حقوق قبلی | P1 | — | OUT_OF_SCOPE | — |
| AC-08 | دریافت دوبارهٔ فایل خریداری‌شده | P0 | — | OUT_OF_SCOPE | — |
| AC-09 | ثبت درخواست خدمت مجاز با کد پیگیری یکتا | P0 | ۲ | PASS | BLOCKED (توکن واقعی در `.env` نیست) |
| AC-10 | مدیر مجاز اطلاعات و مدارک پروندهٔ تخصیص‌یافته را با کنترل دسترسی ببیند | P0 | ۳ | NOT_TESTED | — |
| AC-11 | صدور پیشنهاد قیمت و درخواست اطلاعات با نقش مجاز | P0 | ۳ | NOT_TESTED | — |
| AC-12 | هر انتقال، رویداد و اعلان قابل retry بسازد | P1 | ۴ | NOT_TESTED | — |
| AC-13 | جداسازی سفارش‌ها و فایل‌های کاربران؛ رد دسترسی متقاطع | P0 | ۲ | PASS | BLOCKED (توکن واقعی در `.env` نیست) |
| AC-14 | مدیریت خدمات املاک | P1 | — | OUT_OF_SCOPE | — |
| AC-15 | معرفی نمایشگاه خودرو | P2 | — | OUT_OF_SCOPE | — |
| AC-16 | سقف سه خدمت سامانهٔ تجارت | P1 | — | OUT_OF_SCOPE | — |
| AC-17 | تأیید و رد کسب‌وکار | P1 | — | OUT_OF_SCOPE | — |
| AC-18 | تحویل مخزن کامل و دستور build | P0 | ۶ | NOT_TESTED | — |
| AC-19 | کنترل مالک بر VPS و DB | P0 | بررسی مالک | NOT_TESTED | — |
| AC-20 | backup رمزگذاری‌شده بیرون از VPS و آزمون restore | P0 | ۶ | NOT_TESTED | — |
| AC-21 | حفاظت مدارک با مجوز سمت سرور، storage خصوصی و audit؛ بدون ادعای محرمانگی مطلق | P0 | ۵ | NOT_TESTED | — |
| AC-22 | راهنمای مدیریت و مستندات فنی | P1 | ۶ | NOT_TESTED | — |
| AC-23 | مالکیت دامنه و DNS | P2 | — | OUT_OF_SCOPE | — |
| AC-24 | سقف پنج خدمت حقوقی | P1 | — | OUT_OF_SCOPE | — |
| AC-25 | اتمیک‌بودن order و entitlement | P0 | — | OUT_OF_SCOPE | — |
| AC-26 | intake حقوقی فقط پس از احراز صلاحیت و پروانهٔ ارائه‌دهنده | P0 | ۳ | NOT_TESTED | — |
| AC-27 | فایل پولی در ربات فعال نشود؛ پیش‌فرض فایل رایگان؛ بدون کارت‌به‌کارت | P0 | ۱ | PASS | BLOCKED (توکن واقعی در `.env` نیست) |
| AC-28 | طرح تداوم، دادهٔ حداقلی پروندهٔ باز و رضایت تماس | P0 | ۵ | NOT_TESTED | — |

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

پیش‌نیاز: پیش‌نیاز برش ۱، به‌علاوهٔ `DATA_ENCRYPTION_KEY` در `.env` (ساخت با `docker compose run --rm bot python -m app.cli generate-key`). سپس `make up`، `make migrate` و `make seed`.

| # | گام | نتیجهٔ مورد انتظار | AC |
|---|---|---|---|
| ۱ | منوی اصلی → «درخواست بررسی قرارداد» → «شروع» | معرفی خدمت نمونه، سپس «مرحلهٔ ۱ از ۵» با دکمه‌های نقش، بازگشت، منوی اصلی و انصراف | AC-09، AC-03 |
| ۲ | پاسخ مرحله‌ها، نوشتن شرح، فرستادن یک PDF و یک عکس، «ادامه» | هر پاسخ همان پیام را ویرایش می‌کند؛ پاسخ به متن و فایل پیام جدید است؛ مرور همهٔ پاسخ‌ها را نشان می‌دهد | AC-09 |
| ۳ | «ثبت درخواست» و فوراً دوباره | یک پیام جدید با کد `XXXX-XXXX` تنها در یک خط که با یک لمس کپی می‌شود؛ کلیک دوم فقط «این درخواست قبلاً ثبت شده است.» | AC-09 |
| ۴ | «درخواست‌های من» → درخواست | کد، وضعیت «در انتظار بررسی»، زمان ثبت به تاریخ شمسی و ساعت تهران | AC-09 |
| ۵ | با حساب تلگرام دوم: «درخواست‌های من» | فهرست خالی؛ کد حساب اول هیچ‌جا دیده نمی‌شود | AC-13 |
| ۶ | فرم را تا مرحلهٔ ۳ پر کنید، `/menu` بزنید، ربات را با `docker compose restart bot` دوباره راه بیندازید، دوباره «درخواست بررسی قرارداد» | «درخواست نیمه‌تمام» با مرحلهٔ فعلی؛ «ادامه» همان‌جا را باز می‌کند | AC-09 |
| ۷ | در مرحلهٔ ۴ به منو بروید و یک متن بفرستید | متن ذخیره نمی‌شود و پاسخ «ذخیره نشد» می‌آید | AC-03 |
| ۸ | فرستادن فایل Word یا فایل بزرگ‌تر از ۱۵ مگابایت در مرحلهٔ ۵ | پیام خطا با راه درست؛ چیزی ذخیره نمی‌شود | — |
| ۹ | پاسخ «بله» به مهلت قانونی | متن ارجاع به دفتر؛ ثبت ممکن نیست تا پاسخ عوض شود | — |
| ۱۰ | `docker compose exec bot ls /data/uploads` و `make logs` | فایل‌ها نام تصادفی دارند و محتوایشان خوانا نیست؛ log فقط شناسه و نام رویداد دارد، بدون متن شرح یا نام فایل | AC-13 |
