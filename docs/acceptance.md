# معیارهای پذیرش نسخهٔ ۱

وضعیت‌ها: `PASS`، `FAIL`، `BLOCKED`، `NOT_TESTED`، `OUT_OF_SCOPE`. ستون «وضعیت» نتیجهٔ تست‌های خودکار است و ستون «آزمون دستی» نتیجهٔ آزمون در تلگرام واقعی. وضعیتی فقط با مدرک اجراشده تغییر می‌کند. متن کامل هر معیار در `docs/source/V11_AC_MATRIX.md` است. اولویت AC-04 طبق CLAUDE.md برابر P0 است.

## خلاصه

| AC | معیار (خلاصه) | اولویت | برش | وضعیت | آزمون دستی در تلگرام |
|---|---|---|---|---|---|
| AC-01 | مالکیت BotFather و کنترل امن توکن | P0 | بررسی مالک | NOT_TESTED | — |
| AC-02 | منوی اصلی و همهٔ دکمه‌ها کار کنند | P1 | ۱ | PASS | BLOCKED (توکن واقعی در `.env` نیست) |
| AC-03 | بازگشت به منوی اصلی در همهٔ stateها | P1 | ۱ (در هر برش دوباره) | PASS | BLOCKED (توکن واقعی در `.env` نیست) |
| AC-04 | مدیر غیرمجاز، callback جعلی و دسترسی خارج از پرونده مسدود | P0 | ۳ | NOT_TESTED | — |
| AC-05 | فایل رایگان فقط از مسیر مجاز و با فایل معتبر | P1 | ۱ | PASS | BLOCKED (توکن واقعی در `.env` نیست) |
| AC-06 | فایل پولی بدون پرداخت تأییدشده تحویل نشود | P0 | — | OUT_OF_SCOPE | — |
| AC-07 | تغییر فایل و قیمت بدون اثر بر حقوق قبلی | P1 | — | OUT_OF_SCOPE | — |
| AC-08 | دریافت دوبارهٔ فایل خریداری‌شده | P0 | — | OUT_OF_SCOPE | — |
| AC-09 | ثبت درخواست خدمت مجاز با کد پیگیری یکتا | P0 | ۲ | NOT_TESTED | — |
| AC-10 | مدیر مجاز اطلاعات و مدارک پروندهٔ تخصیص‌یافته را با کنترل دسترسی ببیند | P0 | ۳ | NOT_TESTED | — |
| AC-11 | صدور پیشنهاد قیمت و درخواست اطلاعات با نقش مجاز | P0 | ۳ | NOT_TESTED | — |
| AC-12 | هر انتقال، رویداد و اعلان قابل retry بسازد | P1 | ۴ | NOT_TESTED | — |
| AC-13 | جداسازی سفارش‌ها و فایل‌های کاربران؛ رد دسترسی متقاطع | P0 | ۲ | NOT_TESTED | — |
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

