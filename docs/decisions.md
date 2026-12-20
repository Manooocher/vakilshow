# تصمیم‌ها

این فایل بالاترین مرجع پروژه است (پیش از CLAUDE.md و اسناد `docs/source/`). هر ردیف یکی از این‌هاست:
- **OWNER**: تصمیم مالک؛
- **DEFAULT**: پیش‌فرض کاری CLAUDE.md که تا پاسخ مالک اعمال می‌شود؛
- **ENG**: تصمیم مهندسی؛
- **ASSUMPTION**: فرض قابل برگشت، همراه با آنچه آن را تغییر می‌دهد.

## پاسخ‌های مالک

| تاریخ | تصمیم | منبع |
|---|---|---|
| ۱۴۰۵/۰۹/۲۸ (2026-12-19) | پروژه greenfield است: هیچ کد، ربات، سرور یا دادهٔ مشتری وجود ندارد. وضعیت‌های «انجام‌شده» در اسناد برنامه‌ریزی باطل‌اند. بنابراین `OD_AC_STATUS` = «هیچ‌کدام» (H2). | CLAUDE.md |
| ۱۴۰۵/۰۹/۲۹ (2026-12-20) | برنامهٔ برش ۱ تأیید شد: مدل داده (پایین)، ماشین وضعیت (`docs/ux/flows.md`)، گفتگوی برش ۱، نسخه‌ها، حل تناقض‌ها و پیش‌فرض‌های ODها. | تأیید برنامه |
| ۱۴۰۵/۰۹/۲۹ (2026-12-20) | ساخت نازک به‌جای concierge پیش از ساخت (`OD_L07`): همین پروژه. | CLAUDE.md |

## پیش‌فرض‌های کاری (DEFAULT؛ تا پاسخ مالک)

- تنها خدمت نسخهٔ ۱: «بررسی قرارداد ملکی پیش از امضا» (`OD_D03`، `OD_D14`).
- فایل‌ها رایگان‌اند؛ ربات هیچ قیمت، شمارهٔ کارت یا دستور پرداختی برای فایل نشان نمی‌دهد (`OD_PAY_FILE`).
- هزینهٔ خدمت بیرون ربات و طبق قرارداد با وکیل پرداخت می‌شود؛ کارکنان آن را به‌صورت تغییر وضعیت ثبت می‌کنند (`OD_PAY_SVC`).
- فرم دربارهٔ مهلت قانونی می‌پرسد. پرونده‌ای که مهلت قانونی دارد در نسخهٔ ۱ پذیرفته نمی‌شود.
- شمارهٔ تلفن فقط پس از پذیرش پیشنهاد قیمت و با رضایت جدا گرفته می‌شود (`OD_NQ04`).
- تاریخ در UTC ذخیره و به تقویم جلالی و وقت تهران نمایش داده می‌شود؛ قالب پیشنهادی `۱۴۰۵/۰۹/۲۹، ساعت ۱۴:۳۰` (`OD_D20`).
- staging همان Docker Compose محلی با توکن آزمایشی است (`OD_STG`).

## ثبت تصمیم‌های مالک (OD)

| توکن | موضوع | وضعیت | پیش‌فرض یا پاسخ | مسدود می‌کند |
|---|---|---|---|---|
| OD_AC_STATUS | آیا چیزی مستقر شده؟ | OWNER | هیچ (greenfield) | — |
| OD_L08 | مدل ارائهٔ خدمت حقوقی | باز | وکیل دارای پروانه مجری و طرف قرارداد است | برش ۳ و انتشار |
| OD_D03 | عنوان خدمت | DEFAULT | «بررسی قرارداد ملکی پیش از امضا»؛ «تنظیم دادخواست» عرضه نمی‌شود | برش ۲ (متن) |
| OD_D14 | بازار ورودی | DEFAULT | خدمت ملکی بالا | برش ۲ |
| OD_L07 | concierge یا ساخت نازک | OWNER | ساخت نازک | — |
| OD_PAY_FILE | پرداخت فایل | DEFAULT | رایگان | — |
| OD_PAY_SVC | پرداخت خدمت | DEFAULT | بیرون ربات، طبق قرارداد | برش ۳ و ۴ (متن) |
| OD_L36 | حساب دریافت وجه | باز | با مشاور مالیاتی؛ ربات فقط ثبت می‌کند | اولین دریافت واقعی |
| OD_NQ04 | دامنهٔ گرفتن تلفن | DEFAULT | فقط پس از پذیرش پیشنهاد، اختیاری، با رضایت | برش ۳ و ۴ |
| OD_L14 | تداوم در قطع دسترسی | باز | تماس یا پیامک فقط برای پرونده‌های پذیرفته؛ بدون بله | برش ۵ |
| OD_STG | staging | DEFAULT | Compose محلی با توکن آزمایشی | — |
| OD_REL | مرجع تصمیم انتشار | باز | امضای مالک با توصیهٔ سازنده | استقرار |
| OD_D11 | ارائه‌دهندهٔ VPS | باز | — | استقرار و دادهٔ واقعی |
| OD_L27 | بازار سرمایه | DEFAULT | خارج از نسخهٔ ۱ | — |
| OD_D04 | خدمات سامانهٔ تجارت | DEFAULT | خارج از نسخهٔ ۱ | — |
| OD_D05 | خدمات املاک | DEFAULT | خارج از نسخهٔ ۱ | — |
| OD_D06 | خدمات خودرو | DEFAULT | خارج از نسخهٔ ۱ | — |
| OD_D08 | زمان پاسخ (SLA) | DEFAULT | هیچ قول زمانی داده نمی‌شود | برش ۴ (اختیاری) |
| OD_D09 | دامنه و DNS | DEFAULT | لازم نیست (long polling) | — |
| OD_D10 | مقصد backup بیرون از سرور | باز | — | برش ۶ |
| OD_D13 | مدت نگهداری و حذف | باز | — | برش ۵؛ متن حریم خصوصی |
| OD_D15 | نقش‌ها و شناسهٔ کارکنان | DEFAULT | مالک = OWNER، وکیل = ADMIN، اپراتور = OPERATOR | برش ۳ |
| OD_D20 | قالب تاریخ | DEFAULT | `۱۴۰۵/۰۹/۲۹، ساعت ۱۴:۳۰` به وقت تهران | برش ۲ |
| OD_FILE_EXPIRY | انقضای دسترسی فایل | DEFAULT | موضوعیت ندارد | — |
| OD_FILE_VERSION | نسخهٔ فایل | DEFAULT | موضوعیت ندارد | — |

## تصمیم‌های مهندسی (ENG)

| # | تصمیم | دلیل |
|---|---|---|
| ENG-01 | Python 3.14، aiogram 3.34 (با extra `proxy`)، SQLAlchemy 2.1، asyncpg 0.32، Alembic 1.20، pydantic-settings 2.16، PostgreSQL 18.7؛ همه در `uv.lock` | سازگاری در PyPI در ۲۰۲۶-۱۲-۲۰ بررسی شد و `make check` روی همین imageها سبز است |
| ENG-02 | imageهای پایه از `public.ecr.aws/docker/library/` (همان imageهای رسمی Docker) | Docker Hub از این شبکه pull را رد می‌کند («RBAC: access denied») |
| ENG-03 | تست‌ها داخل کانتینر روی شبکهٔ `internal` بدون راه خروج اجرا می‌شوند؛ PostgreSQL تست روی tmpfs است | تست‌ها نمی‌توانند به تلگرام وصل شوند؛ دادهٔ توسعه دست نمی‌خورد |
| ENG-04 | log فقط نام رویداد و شناسه است. هر مقدار متنی که فاصله، `/` یا رشتهٔ ۵ رقمی یا بیشتر داشته باشد حذف می‌شود؛ کد فقط مقدارهای ثابت (کد رویداد، نام نوع خطا، کد منبع) می‌فرستد. توکن و رمز DB و رشتهٔ کامل آدرس proxy از هر خطی پاک می‌شوند؛ پیام خطای کتابخانه ممکن است میزبان و پورت proxy را نشان دهد (نه نام کاربری و رمز آن را، اگر در خود URL نیامده باشد). از خطاها فقط نوع و frameها ثبت می‌شود. log کانتینر ربات چرخشی است: ۵ فایل ۱۰ مگابایتی | پیام خطا ممکن است متن کاربر یا URL حاوی توکن داشته باشد |
| ENG-05 | خطای پیکربندی فقط نام متغیر و نوع خطا را می‌گوید، نه مقدار | خطای pydantic مقدار ورودی را چاپ می‌کرد |
| ENG-06 | از پروفایل تلگرام هیچ نام یا username ذخیره نمی‌شود | کمینه‌سازی داده |
| ENG-07 | جلوگیری از ارسال تکراری فایل: کلید تصادفی در دکمه که با هر بار نمایش صفحه عوض می‌شود، با قید یکتای `(user_id, idempotency_key)`. تلاشی که `failed` شد، یا `pending` که بیش از ۲ دقیقه مانده (برنامه وسط ارسال متوقف شده)، با همان دکمه دوباره انجام می‌شود | کلیک دوباره رد می‌شود، درخواست عمداً تکراری از صفحهٔ تازه کار می‌کند و شکست موقت کسی را گیر نمی‌اندازد |
| ENG-08 | هر handler ماژول، router خود را در `build_router()` می‌سازد | یک dispatcher تازه برای هر تست، بدون وضعیت مشترک |
| ENG-09 | ناوبری بدون FSM و فقط با `callback_data` است. FSM در حافظه تا برش ۲ استفاده نمی‌شود و در برش ۲ با PostgreSQL جایگزین می‌شود | برش ۱ فرم ندارد |
| ENG-10 | تنظیمات دو لایه دارد: `CoreSettings` (DB، پوشهٔ فایل، log) و `Settings` (توکن، شناسهٔ مالک، proxy) | migration، healthcheck و `make seed` بدون توکن کار می‌کنند |
| ENG-11 | heartbeat هر ۳۰ ثانیه؛ `getMe` هر ۶۰ ثانیه. healthcheck اگر heartbeat کهنه‌تر از ۳ دقیقه یا آخرین تماس موفق با تلگرام کهنه‌تر از ۵ دقیقه باشد، `unhealthy` می‌دهد | قطعی دیده شود؛ تلگرام updateها را حداکثر ۲۴ ساعت نگه می‌دارد |
| ENG-12 | updateهای در انتظار هنگام شروع پاک نمی‌شوند | پیام‌های زمان خاموشی پردازش می‌شوند |
| ENG-13 | فایل رایگان فقط PDF است: پسوند `.pdf`، امضای `%PDF-`، نشانهٔ `%%EOF`، حداکثر ۴۵ مگابایت (سقف ارسال Bot API ۵۰ مگابایت است) | AC-05 |
| ENG-14 | `file_id` تلگرام فایل رایگان پس از اولین ارسال نگه داشته می‌شود؛ checksum فقط هنگام ارسال بایت‌ها بررسی می‌شود. اگر تلگرام `file_id` را رد کند (مثلاً بعد از عوض‌شدن توکن ربات)، پاک می‌شود و تلاش بعدی خود فایل را می‌فرستد | ارسال‌های بعدی سریع‌اند؛ `file_id` به یک ربات تعلق دارد |
| ENG-15 | عنوان و توضیح فایل رایگان نمی‌تواند کلمه‌های قیمت و پرداخت یا عدد ۱۶ رقمی کارت داشته باشد؛ کد فایل الگوی ثابت دارد؛ اگر ثبت در DB شکست بخورد فایل از دیسک پاک می‌شود. production با `TODO_OWNER` در متن فایل‌های فعال شروع نمی‌شود | AC-27 از مسیر کاتالوگ هم برقرار بماند |
| ENG-16 | شناسهٔ فایل در دکمه باید بین ۱ و بزرگ‌ترین bigint باشد؛ هر چیز دیگر مسیر «دکمهٔ قدیمی» را می‌رود | دکمهٔ جعلی خطای DB و log خطا نسازد |
| ENG-17 | اگر تلگرام هنگام شروع در دسترس نباشد (`set_my_commands`)، رویداد `telegram.unreachable_at_start` ثبت و polling شروع می‌شود؛ توکن ردشده با رویداد `telegram.token_rejected` برنامه را متوقف می‌کند | حلقهٔ restart زمان شروع heartbeat را مدام تازه می‌کرد و قطعی پنهان می‌ماند |
| ENG-18 | رمزگذاری در حالت سکون با AES-256-GCM (کتابخانهٔ `cryptography` 51). هر blob: نسخهٔ قالب، شمارهٔ کلید، nonce تصادفی ۱۲ بایتی، متن رمزشده و tag. سرآیند به‌همراه یک «زمینه» (مثل `service_requests.answers:<کد پیگیری>` یا `attachments.file:<نام تصادفی>`) به‌عنوان AAD بسته می‌شود، پس blob کپی‌شده در ردیف یا فایل دیگر باز نمی‌شود. کلید از `DATA_ENCRYPTION_KEY` می‌آید و کنار داده نیست؛ بدون کلید معتبر ربات شروع نمی‌شود | CLAUDE.md: مدارک و متن آزاد پیش از رسیدن به دیسک یا DB رمز شوند |
| ENG-19 | پیشرفت فرم در جدول `form_drafts` است (هر نفر برای هر خدمت یک پیش‌نویس)، نه FSM حافظه. ستون `is_focused` می‌گوید متن یا فایل بعدی پاسخ فرم است یا نه. middleware بیرونی `FormFocusMiddleware` با هر دکمهٔ غیر فرم یا هر فرمان آن را خاموش می‌کند | پیش‌نویس با restart از بین نمی‌رود و متنی که بیرون از فرم فرستاده شده پاسخ حساب نمی‌شود |
| ENG-20 | هر تغییر پیش‌نویس ردیف را با `SELECT … FOR UPDATE` و شرط `user_id` قفل می‌کند. ثبت نهایی در یک transaction است: کد پیگیری، ردیف درخواست، انتقال مدارک، رویداد با کلید `submit:<draft_id>` (یکتا در `request_status_events.idempotency_key`)، رضایت و حذف پیش‌نویس. کلیک دوم همان درخواست را با کلید رویداد پیدا می‌کند | AC-09؛ کلیک دوباره و update تکراری یک درخواست می‌سازند |
| ENG-21 | کد پیگیری ۸ نویسه از `23456789ABCDEFGHJKLMNPQRSTUVWXYZ` (بدون 0، 1، O و I) به شکل `XXXX-XXXX`، با قید یکتا؛ اگر تکراری بود دوباره ساخته می‌شود | خوانا و یک‌لمسی قابل کپی؛ حدود ۴۰ بیت، حدس‌زدنش سخت است (ولی دسترسی به آن وابسته نیست: AC-13 با مالکیت کنترل می‌شود) |
| ENG-22 | مدرک: PDF، JPEG یا PNG؛ پسوند و امضای محتوا هر دو باید بخوانند (PDF با `%PDF-` و `%%EOF`). سقف ۱۵ مگابایت (پیش از دانلود از حجم اعلام‌شده و بعد از دانلود از بایت‌ها)، ۱۰ مدرک برای هر پیش‌نویس که زیر قفل شمرده می‌شود، قید یکتا `(draft_id, telegram_file_unique_id)`. فایل رمزشده با نام تصادفی ۳۲ نویسه‌ای و مجوز 0600 نوشته می‌شود؛ نام اصلی رمزشده در DB است و caption ذخیره نمی‌شود. حداکثر ۳ دانلود هم‌زمان | CLAUDE.md؛ سقف دانلود Bot API ۲۰ مگابایت است |
| ENG-23 | مدرک تا ثبت به `draft_id` و بعد از ثبت به `request_id` تعلق دارد؛ قید `ck_attachments_one_parent` دقیقاً یکی را می‌خواهد. ستون `owner_user_id` در هر دو حالت هست | ERD مدرک را فقط به درخواست وصل می‌کرد، ولی مدرک پیش از وجود درخواست بارگذاری می‌شود |
| ENG-24 | (بازنگری برش ۳) جدول `staff_members`، ستون `providers.staff_member_id` (یکتا) و کلید خارجی `provider_licences.verified_by` در برش ۳ اضافه شدند. `service_requests.assigned_staff_id` ساخته نشد: پرونده از راه خدمتش به وکیل می‌رسد (خدمت → ارائه‌دهنده → کارمند ADMIN متصل). تخصیص به اپراتور در backlog است | برش ۲ کارمندی نداشت؛ ستون بی‌استفاده نمی‌سازیم |
| ENG-25 | تراکنشی که چیزی ننوشته با `commit` بسته می‌شود، نه `rollback` | rollback همهٔ شیءهای session (از جمله کاربر جاری در handler) را منقضی می‌کرد و خواندن بعدی در aiogram خطای `MissingGreenlet` می‌داد |
| ENG-26 | متن‌های `docs/ux/flows.md` در بلوک‌های ```` ```fa:NAME ```` آمده‌اند و `tests/test_flows_doc.py` برابری هر بلوک با ثابت هم‌نام در `app/texts/fa.py` را بررسی می‌کند | سند و کد از هم جدا نمی‌شوند؛ مالک متن را یک جا ویرایش می‌کند |
| ENG-27 | دسترسی کارکنان در service بررسی می‌شود (`staff.case_scope`): OWNER همهٔ پرونده‌ها؛ ADMIN متصل به ارائه‌دهنده فقط پرونده‌های خدمت‌های همان ارائه‌دهنده؛ بقیه هیچ. پرونده یا مدرک بیرون از دامنه همان پاسخ «پیدا نشد» را می‌گیرد که شناسهٔ ناموجود، و رویداد `case.access_denied` یا ردیف `denied` در `document_access_logs` ثبت می‌شود. کسی که کارمند فعال نیست، دکمهٔ `s:` را مثل دکمهٔ قدیمی می‌بیند و `/staff` را مثل متن ناشناخته | AC-04، AC-10؛ وجود پنل و پرونده به غریبه لو نمی‌رود. (پس از بازبینی verifier) غیرفعال‌کردن وکیل پیوندش را با ارائه‌دهنده هم قطع می‌کند و پیوستن دوباره با دعوت ساده هیچ پرونده‌ای برنمی‌گرداند؛ فقط دعوت وکیلِ همان ارائه‌دهنده پیوند را برمی‌گرداند. هر تغییر وضعیت، ردیف کارمند را زیر قفل دوباره می‌خواند |
| ENG-28 | گیت پروانه (AC-26) در DB هم هست (محدودیت: trigger فقط تأیید و تأییدکننده را می‌پاید؛ تغییر `valid_until`، `provider_id` یا شمارهٔ پروانهٔ تأییدشده با SQL مستقیم هنوز ممکن است و در backlog است): trigger `services_activation_gate` فعال‌شدن خدمت (یا عوض‌شدن ارائه‌دهندهٔ خدمت فعال) را رد می‌کند مگر ارائه‌دهنده به ADMIN فعال وصل باشد و پروانهٔ `verified` با `verified_by` و `valid_until` ≥ امروز تهران داشته باشد؛ trigger `provider_licences_verifier` فقط OWNER فعال را تأییدکننده می‌پذیرد؛ CHECK `verified_has_verifier`؛ CHECK `no_petition_drafting` روی عنوان و توضیح خدمت. service همین‌ها را پیش از DB می‌سنجد تا پیام روشن بدهد. migration 0003 پروانه‌های `verified` بی‌تأییدکننده را `pending` و همهٔ خدمت‌ها را غیرفعال می‌کند | دور زدن گیت با SQL یا کد دیگر هم ممکن نباشد؛ داده‌های برش ۲ (پروانهٔ نمونه) دوباره از دست OWNER بگذرند |
| ENG-29 | انقضای پروانه پس از فعال‌سازی: خدمت فعال می‌ماند ولی `is_open` و ثبت پیشنهاد هر دو هر بار پروانه را دوباره می‌سنجند، پس خدمت با پروانهٔ منقضی درخواست نمی‌گیرد و پیشنهاد نمی‌دهد | trigger فقط هنگام تغییر ردیف اجرا می‌شود، نه با گذشت زمان |
| ENG-30 | هر تغییر وضعیت اول ردیف درخواست و بعد پرسش یا پیشنهاد را قفل می‌کند (یک ترتیب، بدون deadlock). کلید یکتای رویداد: `ask:{rid}:v{version}`، `quote:{rid}:v{version}`، `reject:{rid}:v{version}`، `answer:{info_id}`، `accept:{qid}`، `decline:{qid}`، `expire:{qid}`. index یکتای جزئی: یک پرسش باز و یک پیشنهاد باز برای هر درخواست، یک OWNER فعال | CLAUDE.md: هر تغییر وضعیت idempotent و پشتیبانی‌شده با قید DB |
| ENG-31 | صف اعلان (outbox): ردیف `notifications` در همان تراکنش تغییر وضعیت نوشته می‌شود و فقط کلید قالب و شناسه‌ها را دارد؛ متن هنگام ارسال ساخته می‌شود. worker هر ۵ ثانیه حداکثر ۲۰ ردیف را با `SKIP LOCKED` و مهلت ۲ دقیقه برمی‌دارد و بیرون از تراکنش می‌فرستد. فاصلهٔ تلاش‌ها ۳۰ ثانیه، ۲ دقیقه، ۱۰ دقیقه، ۱ ساعت؛ پس از ۵ تلاش `failed`. `Forbidden` → `undeliverable` و کاربر `blocked_bot` (به کارکنان در پرونده و صفحهٔ اول نشان داده می‌شود)؛ `chat not found` → `undeliverable`؛ `RetryAfter` بدون شمردن تلاش. اعلان کارکنان به وکیل خدمت می‌رود و اگر غیرفعال باشد به OWNER؛ گیرنده هنگام ارسال دوباره تعیین می‌شود، پس وکیلی که پیش از ارسال برداشته شد پیام نمی‌گیرد. شمارش «پیام به مراجع نرسید» فقط پیام‌های خود مراجع را می‌شمارد | CLAUDE.md. این بخش از برش ۴ جلو آمد چون برش ۳ بدون اعلان کار نمی‌کند |
| ENG-32 | اگر برنامه بین ارسال و ثبت نتیجه متوقف شود، اعلان پس از پایان مهلت دوباره فرستاده می‌شود (ممکن است تکراری برسد) | پیام تکراری بهتر از پیام نرسیده است |
| ENG-33 | پرونده و مدرک برای کارکنان با `protect_content` فرستاده می‌شوند و ردیف `pending_message_deletions` می‌گیرند؛ worker ۲۴ ساعت بعد پاک می‌کند. ردیف قدیمی‌تر از ۴۸ ساعت `too_old` می‌شود؛ پیام از قبل پاک‌شده `gone`؛ حداکثر ۵ تلاش. هر نمایش مدرک (`sent`، `denied`، `failed`) در `document_access_logs` ثبت می‌شود. فایل مدرک پیش از ارسال با hash بررسی و رمزگشایی می‌شود و با نام `<کد پیگیری>-<شماره>.<پسوند>` می‌رود، نه نام اصلی | CLAUDE.md؛ AC-10 |
| ENG-34 | ورودی‌های متنی کارکنان و مراجع (پرسش، مبلغ و دامنه، جست‌وجو، پاسخ، تلفن) در جدول عمومی `pending_inputs` با دادهٔ رمزشده‌اند، هر نفر حداکثر یکی. شروع ورودی تازه شناسهٔ تازه می‌سازد، پس دکمه‌های ورودی قبلی (`in:<id>`) چیزی پیدا نمی‌کنند. middleware: دکمهٔ `in:` فقط فرم را از تمرکز خارج می‌کند، دکمهٔ فرم فقط ورودی را، دکمه یا فرمان دیگر هر دو را. فایل در ورودی کارکنان دانلود نمی‌شود | پیشرفت در PostgreSQL، نه حافظه؛ یک جدول به‌جای پنج |
| ENG-35 | دعوت کارکنان: توکن `secrets.token_urlsafe(24)`، فقط SHA-256 آن ذخیره می‌شود، ۲۴ ساعت اعتبار، یک‌بارمصرف (قفل ردیف). لینک `https://t.me/<ربات>?start=inv_<توکن>`. `/start inv_…` منبع ورود ثبت نمی‌کند. OWNER از `OWNER_TELEGRAM_ID` هنگام شروع همگام می‌شود؛ OWNER قبلی غیرفعال و در audit ثبت می‌شود | OD_D15 و تناقض ۲۰ |
| ENG-36 | پروندهٔ طولانی (شرح ۲۰۰۰، پرسش ۱۰۰۰، پاسخ ۲۰۰۰ و دامنه ۱۰۰۰ نویسه) در یک پیام تلگرام جا نمی‌شود؛ نمایش پرونده متن‌ها را کوتاه می‌کند و «…» می‌گذارد. دادهٔ ذخیره‌شده کامل است | سقف ۴۰۹۶ نویسهٔ تلگرام |
| ENG-37 | `audit_logs` هر کار مدیریتی را ثبت می‌کند (دعوت، پیوستن، غیرفعال‌سازی، تأیید و لغو پروانه، فعال و غیرفعال‌سازی خدمت، افزودن وکیل و خدمت از CLI) با شناسه‌ها، بدون متن | ردپای تصمیم‌های OWNER |
| ENG-38 | ممنوعیت «تنظیم دادخواست» روی شکل یکسان‌شدهٔ متن بررسی می‌شود: ي، ك و ى عربی به فارسی، و فاصله، نیم‌فاصله، NBSP، نشانه‌های جهت و کشیده حذف. همین در CHECK با `translate()` (migration 0004) | نوشتن با نیم‌فاصله یا حروف عربی ممنوعیت را دور می‌زد (verifier F5) |
| ENG-39 | (برش ۴) جدول‌های تازه: `agreements` (تاریخ امضا `signed_on` به تاریخ تهران و `payment_first`؛ متن یا شمارهٔ قرارداد ذخیره نمی‌شود)، `payments` (شمارهٔ مرجع رمزشده؛ مبلغ ذخیره نمی‌شود؛ index یکتای جزئی یک پرداخت `verified` برای هر درخواست)، `deliveries` (یادداشت رمزشده، `delivered_at`)، `support_tickets` (index یکتای جزئی یک پیش‌نویس برای هر نفر) و `support_messages` (متن رمزشده). فایل نتیجه و فایل تیکت در همان `attachments` با `delivery_id`، `ticket_id` و `support_message_id`؛ CHECK `one_parent` اکنون `num_nonnulls(draft_id, request_id, ticket_id) = 1` است | یک جدول فایل با همان رمزگذاری، hash و ثبت دیدن؛ قرارداد و پرداخت بیرون ربات‌اند و ربات فقط «دیده شد» را ثبت می‌کند |
| ENG-40 | کلیدهای یکتای رویداد درخواست در برش ۴: `agreement:`، `payment:`، `deliver:`، `close:` و `stop:{rid}:v{version}`، `cancel:{rid}`. تیکت تاریخچهٔ رویداد ندارد: هر پیام تیکت کلید یکتای `support_messages.idempotency_key = input:{pending_input_id}` دارد و ورودی پیش‌نویس در همان تراکنش قفل و حذف می‌شود (migration 0006؛ verifier برش ۴، F-1)؛ ارجاع، برداشتن و بستن زیر قفل ردیف تیکت با بررسی وضعیت قبلی انجام می‌شوند. کلیدهای اعلان (نه رویداد): `tmsg:{message_id}`، `refer:{ticket_id}:v{version}`، `tclose:{ticket_id}`، `licence:{id}:{valid_until}:{threshold}`، `down:{since}`؛ هر کلید اعلان با `:{recipient_user_id}` یکتا می‌شود. ترتیب قفل: ردیف کارمند، ورودی، درخواست، سپس پرسش، پیشنهاد، نتیجه یا تیکت | ENG-30؛ جدول رویداد تیکت (چه کسی کی ارجاع داد یا بست) در backlog |
| ENG-41 | فایل‌های نتیجه و فایل‌های پاسخ پرسش تا «فرستادن» `pending` می‌مانند و نه مراجع آن را می‌بیند نه کارکنان؛ فرستادن آن‌ها را در همان تراکنش `accepted` می‌کند (verifier F2). متن نیمه‌نوشتهٔ پاسخ پرسش رمزشده روی `information_requests.answer_enc` می‌ماند، نه در ورودی، پس پذیرفتن پیشنهاد دیگر آن را پاک نمی‌کند (F16)؛ کارکنان پاسخ را فقط وقتی پرسش `answered` است می‌بینند | پاسخ نیمه‌کاره نباید به پرونده برسد و نباید گم شود |
| ENG-42 | فایل نتیجه مال مراجع است (`owner_user_id` = مراجع، `uploaded_by = 'staff'`) و بدون `protect_content` فرستاده می‌شود؛ هر بار از «درخواست‌های من» دوباره دریافت‌شدنی است. فایلی که روی دیسک نیست یا hash نمی‌خواند `RESULT_FILE_MISSING` می‌گیرد و بقیه فرستاده می‌شوند | نتیجهٔ کار را مراجع باید بتواند نگه دارد و بازارسال کند |
| ENG-43 | تیکت: کد `S-` و ۶ نویسه از الفبای کد پیگیری. دیدن: OWNER و OPERATOR همه؛ ADMIN وکیل فقط تیکتی که به او ارجاع شده (مسئولش است)؛ CONTENT_EDITOR هیچ. ارجاع فقط برای تیکتِ وصل به درخواست و به وکیلِ فعال همان خدمت. کارمندی که به تیکتِ بی‌مسئول پاسخ دهد مسئولش می‌شود. اعلان تیکت به مسئول فعال، وگرنه همهٔ اپراتورهای فعال، وگرنه OWNER؛ اگر گیرنده هنگام ارسال دیگر تیکت را نمی‌بیند، اعلان به OWNER می‌رود. اپراتور و OWNER با «جست‌وجو» کد تیکت را هم پیدا می‌کنند. تیکت مثل پرونده protected فرستاده و ۲۴ ساعت بعد پاک می‌شود؛ دیدن فایل تیکت در `document_access_logs` | AC-04 و CLAUDE.md؛ کار اپراتور در نسخهٔ ۱ همین پشتیبانی است (A-21) |
| ENG-44 | خواندن‌های فقط-OWNER (تیم، وکیل‌ها، ارائه‌دهنده، خدمت، پروانه) نقش بیننده را در service می‌سنجند و رد شدن را با `staff.role_denied` ثبت می‌کنند (verifier F8). trigger `provider_licences_verifier` نسخهٔ ۲ (migration 0005) تغییر `provider_id`، شمارهٔ پروانه، مرجع صدور و `valid_until` را در پروانه‌ای که `verified` می‌ماند رد می‌کند (F6)؛ تمدید با `python -m app.cli add-licence` پروانهٔ تازهٔ `pending` می‌سازد که OWNER در ربات تأیید می‌کند (F7) | محدودیت ENG-28 برطرف شد |
| ENG-45 | یادآوری پروانه را worker هر ساعت بررسی می‌کند: پروانهٔ `verified` با ۳۰ یا ۷ روز مانده، هر آستانه یک بار؛ اگر پروانهٔ تأییدشدهٔ بعدی همان ارائه‌دهنده هست، یادآوری نمی‌شود. اعلان خاموشی هنگام شروع، وقتی آخرین heartbeat بیش از ۱۰ دقیقه پیش است؛ خط «ممکن است پیام‌ها گم شده باشند» از ۲۰ ساعت (`UPDATES_AT_RISK_AFTER`)، نه ۲۴، تا ساعت نادقیق را بپوشاند | CLAUDE.md: «Record a heartbeat so an outage is visible» |
| ENG-46 | upsert روی index یکتای جزئی شرط را به‌صورت متن ثابت (`text("status = 'draft'")`) می‌دهد. با پارامتر، PostgreSQL پس از پنجمین اجرا روی یک اتصال به plan عمومی می‌رود و index را پیدا نمی‌کند (`no unique or exclusion constraint matching the ON CONFLICT`) | خطایی که فقط در اجرای ششم دیده می‌شد؛ آزمون `test_changing_the_category_many_times_keeps_one_draft` |

| ENG-47 | (پس از بازبینی verifier برش ۴) پیشنهاد یا پرسشی که پیش از فرستادن اعلانش با لغو مراجع بسته شد فرستاده نمی‌شود: worker آن را `failed` با `last_error = 'obsolete'` می‌بندد و شمارش «پیام به مراجع نرسید» آن را نمی‌شمارد. کد تیکت تازه و تأیید لغو درخواست پیام جدیدند و صفحهٔ قبلی به یادداشتی تبدیل می‌شود که به آن اشاره می‌کند (مثل ثبت درخواست). نمای تیکت کارکنان پاسخ‌ها و اعلان بستنی را که به مراجع نرسید نشان می‌دهد. تیکتی که مسئولش غیرفعال شد دوباره «برداشتنی» است و پاسخ کارکنان آن را به پاسخ‌دهنده می‌سپارد. downgrade از 0005 اعلان‌های در انتظار با قالب‌های برش ۴ را `failed` و فایل‌های نتیجه را `quarantine` می‌کند | پیام گمراه‌کننده به مراجع؛ CLAUDE.md دربارهٔ کد و تغییر وضعیت در پیام جدید و نشان‌دادن پیام نرسیده به کارکنان |

## ASSUMPTIONها

| # | فرض | چه چیزی آن را تغییر می‌دهد |
|---|---|---|
| A-01 | (تغییر پس از بازبینی verifier) منبع ورود فقط از فهرست `REFERRAL_SOURCES` در env پذیرفته می‌شود؛ پیش‌فرض `tg_channel,ig_bio,offline_event`. هر چیز دیگر با مقدار `other` ثبت می‌شود و خود مقدار ذخیره نمی‌شود. الگوی آزاد کنار گذاشته شد چون `ali_rezaei_0912...` را می‌پذیرفت | مالک کدهای لینک‌های واقعی را اعلام کند |
| A-02 | فایل رایگان بدون `protect_content` فرستاده می‌شود تا قابل بازارسال باشد | اگر مالک بخواهد فایل‌ها بازارسال نشوند |
| A-03 | رمز DB توسعه مقدار پیش‌فرض دارد و فقط روی شبکهٔ داخلی Docker است. production با آن شروع نمی‌شود | — |
| A-04 | کانتینر از این شبکه به `api.telegram.org` نمی‌رسد (DNS آدرس فیلترشده می‌دهد). متغیر اختیاری `TELEGRAM_PROXY_URL` اضافه شد؛ اتصال از proxy میزبان (`http://192.168.110.1:20809`) با توکن ساختگی آزموده شد و تلگرام پاسخ داد | اگر سرور نهایی دسترسی مستقیم داشته باشد، متغیر خالی می‌ماند |
| A-05 | فهرست فایل‌ها حداکثر ۲۰ مورد نشان می‌دهد و صفحه‌بندی ندارد | بیش از ۲۰ فایل فعال |
| A-06 | وضعیت پایانی `cancelled_by_office` برای انصراف بعد از پذیرش پیشنهاد (ردیف ۱۶ ماشین وضعیت) | پاسخ مالک دربارهٔ انصراف بعد از قرارداد |
| A-07 | ربات در گروه‌ها کاری نمی‌کند. مالک باید در BotFather افزودن به گروه را خاموش کند | — |
| A-08 | مرحله‌های فرم و گزینه‌ها پیشنهاد سازنده است: نقش (خریدار، فروشنده، مستأجر، موجر، نقش دیگر)، نوع قرارداد (خرید و فروش، اجاره، پیش‌فروش ساختمان، مشارکت در ساخت، نوع دیگر)، مهلت قانونی (بله/خیر)، شرح ۲۰ تا ۲۰۰۰ نویسه، مدارک (دست‌کم یک فایل)، مرور و ثبت | مالک یا وکیل گزینه‌ها یا مرحله‌ها را تغییر دهد (`form_version` در درخواست ثبت می‌شود) |
| A-09 | نام شخص پرسیده نمی‌شود و تلفن فقط بعد از پذیرش پیشنهاد (برش ۳) | وکیل برای بررسی اولیه نام لازم داشته باشد |
| A-10 | پاسخ «بله» به مهلت قانونی ثبت را متوقف می‌کند و متن ارجاع با راه تماس دفتر (`OFFICE_CONTACT`، TODO_OWNER) نشان داده می‌شود. پیش‌نویس می‌ماند و شخص می‌تواند پاسخ را عوض کند | مالک برای پرونده‌های مهلت‌دار مسیر دیگری بخواهد |
| A-11 | دکمهٔ «درخواست بررسی قرارداد» اولین خدمت فعال را باز می‌کند. فهرست خدمات وقتی لازم است که بیش از یکی فعال شود | فعال‌شدن خدمت دوم (backlog) |
| A-12 | `/cancel` و «منوی اصلی» وسط فرم پیش‌نویس را نگه می‌دارند و فقط فرم را می‌بندند. حذف فقط با دکمهٔ «انصراف از درخواست» و تأیید (اگر پاسخی داده شده) | — |
| A-13 | «درخواست‌های من» حداکثر ۲۰ درخواست آخر را نشان می‌دهد | بیش از ۲۰ درخواست برای یک نفر |
| A-14 | (برش ۴) مراجع درخواست را فقط پیش از پذیرفتن پیشنهاد لغو می‌کند (`pending_review`، `needs_information`، `awaiting_customer_acceptance`، `quote_expired`)، با تأیید. پرسش باز بسته و پیشنهاد باز `withdrawn` می‌شود و وکیل اعلان می‌گیرد. بعد از پذیرش، توقف کار با دفتر است | پاسخ مالک دربارهٔ انصراف بعد از قرارداد |
| A-15 | پیش‌نویس تا ثبت یا انصراف می‌ماند. مدت نگهداری پیش‌نویس رهاشده با `OD_D13` در برش ۵ تعیین می‌شود | پاسخ مالک به `OD_D13` |
| A-16 | عکس فشرده‌شدهٔ تلگرام پذیرفته می‌شود (JPEG). HEIC، Word و فایل‌های دیگر رد می‌شوند و متن خطا راه درست را می‌گوید | وکیل فرمت دیگری لازم داشته باشد |
| A-17 | چرخش کلید رمزگذاری ساخته نشده؛ شمارهٔ کلید در هر blob هست تا بعداً ممکن باشد. کلید باید جدا از backup سرور نگه داشته شود؛ گم‌شدن آن یعنی ازدست‌رفتن همهٔ مدارک و شرح‌ها | برش ۶ (backup و restore) |
| A-18 | دلیل‌های نپذیرفتن درخواست پیشنهاد سازنده است: بیرون از دامنهٔ خدمت، مهلت قانونی، تعارض منافع، ظرفیت. توضیح آزاد ساخته نشد | مالک یا وکیل فهرست را عوض کند (`REJECT_REASONS` و متن‌های `REASON_*`) |
| A-19 | اعتبار پیشنهاد ۳، ۷ یا ۱۴ روز است؛ مبلغ به تومان، عدد صحیح بزرگ‌تر از صفر و کمتر از ۱۰^۱۲؛ دامنهٔ کار ۱۰ تا ۱۰۰۰ نویسه | پاسخ مالک |
| A-20 | متن رضایت تلفن (`PHONE_ASK`، نسخهٔ ۱، نوع `phone_contact`) پیشنهاد سازنده است. فقط شمارهٔ خود فرستنده پذیرفته می‌شود (دکمهٔ «فرستادن شمارهٔ من»)؛ شمارهٔ دیگری رد می‌شود. تماسی که بی‌پرسش برسد ذخیره نمی‌شود | مالک متن را عوض کند (نسخه باید بالا برود) |
| A-21 | OPERATOR و CONTENT_EDITOR در نسخهٔ ۱ هیچ پرونده‌ای نمی‌بینند. از برش ۴ کار OPERATOR تیکت‌های پشتیبانی است (ENG-43) و تیکتِ مربوط به درخواست را به وکیل ارجاع می‌دهد. ADMINی که به ارائه‌دهنده وصل نیست پرونده نمی‌بیند | تخصیص پرونده به اپراتور (backlog) |
| A-22 | OWNER همهٔ پرونده‌ها و مدارک را می‌بیند و می‌تواند پرسش بفرستد، ولی پیشنهاد هزینه و نپذیرفتن درخواست فقط کار وکیل خدمت است | OD_L08 (وکیل مجری و طرف قرارداد است) |
| A-23 | وکیل و خدمت فقط با CLI وارد می‌شوند (`add-lawyer` با پروانهٔ `pending`، `set-service` که خدمت را غیرفعال می‌سازد). تأیید پروانه، دعوت وکیل و فعال‌سازی فقط در پنل OWNER داخل ربات است. تغییر ارائه‌دهندهٔ خدمت آن را غیرفعال می‌کند؛ تغییر متن خدمت فعال نیازی به فعال‌سازی دوباره ندارد | ویرایش خدمت از داخل ربات (backlog) |
| A-24 | لینک دعوت بدون `protect_content` فرستاده می‌شود تا OWNER بتواند آن را برای وکیل بازارسال کند | — |
| A-25 | `/staff` در فهرست فرمان‌های ربات نیست تا مراجع آن را نبیند | — |
| A-26 | پرونده‌ای که پیشنهادش منقضی شد در صف «تازه» می‌آید تا وکیل پیشنهاد تازه بدهد | — |
| A-27 | فایل پاسخ پس از فرستادن حذف‌شدنی نیست؛ شخص می‌تواند فایل درست را هم بفرستد | اگر وکیل بخواهد |
| A-28 | صفحهٔ پرونده حداکثر ۸۰ دکمهٔ مدرک دارد (۱۰ مدرک فرم و بقیه از پاسخ‌ها) | بیش از ۸۰ مدرک در یک پرونده |
| A-29 | «گام بعد» پس از پذیرش پیشنهاد (`AGREEMENT_NEXT_STEP`) TODO_OWNER است و production با آن شروع نمی‌شود | متن مالک دربارهٔ قرارداد و پرداخت بیرون ربات |
| A-30 | دلیل‌های توقف کار پیشنهاد سازنده است: قرارداد امضا نشد، هزینه پرداخت نشد، مراجع انصراف داد، دفتر نمی‌تواند ادامه دهد. دلیل به مراجع گفته می‌شود | مالک یا وکیل فهرست را عوض کند (`STOP_REASONS` و `STOP_REASON_*`) |
| A-31 | ثبت قرارداد و پرداخت کار وکیل خدمت یا OWNER است؛ فرستادن نتیجه و بستن فقط کار وکیل خدمت؛ توقف کار هر دو | OD_L08 |
| A-32 | تاریخ قرارداد امروز، دیروز یا تاریخ شمسی تایپ‌شده است؛ نه در آینده و نه پیش از ثبت درخواست. شمارهٔ مرجع پرداخت ۳ تا ۶۴ نویسه است و مبلغ پرسیده نمی‌شود | مالک بخواهد مبلغ ثبت شود |
| A-33 | نتیجه یک یادداشت ۱۰ تا ۲۰۰۰ نویسه و حداکثر ۵ فایل است. پیش‌نویس نتیجه با «انصراف» می‌ماند. فایل پیش‌نویس نتیجه حذف‌شدنی نیست | وکیل بخواهد |
| A-34 | دسته‌های پشتیبانی (ربات، یک درخواست، حریم خصوصی، موضوع دیگر) و سقف‌ها پیشنهاد سازنده است: ۳ تیکت باز برای هر نفر، ۳۰ پیام در هر تیکت (پیام‌های مراجع و کارکنان با هم شمرده می‌شوند؛ وقتی ۳۰ پیام هست، مراجع پیام تازه نمی‌فرستد ولی کارکنان هنوز پاسخ می‌دهند تا گفت‌وگو بسته شود)، پیام مراجع ۱۰ تا ۲۰۰۰ نویسه با حداکثر ۳ فایل، پاسخ کارکنان ۲ تا ۲۰۰۰ نویسه و فقط متن | پاسخ مالک |
| A-35 | «انصراف» در نوشتن تیکت فقط از نوشتن بیرون می‌آید و پیش‌نویس می‌ماند، پس تأیید لازم ندارد. متن نیمه‌نوشتهٔ پیام تیکت (نه پیش‌نویس تیکت تازه) در ورودی است و اگر ورودی دیگری جایش را بگیرد پاک می‌شود | شکایت کاربر |


## تناقض‌های اسناد و راه حل آن‌ها (تأییدشده در برنامه)

| # | تناقض | راه حل |
|---|---|---|
| 1 | D4.2/D4.3 جریانی برای فایل رایگان ندارند | (CLAUDE.md) تحویل مستقیم + ثبت در `file_deliveries`؛ بدون order و entitlement |
| 2 | D5 هشت نقش دارد، BRIEF §18.1 چهار نقش | (CLAUDE.md) چهار نقش. وکیل = ADMIN متصل به `providers`. نقش‌های D5 به این شکل نگاشت می‌شوند: Case Reviewer/Service Provider/Finance Verifier = ADMIN؛ Support Agent = OPERATOR؛ Catalog Admin = CONTENT_EDITOR؛ Security Admin = OWNER |
| 3 | AC-04 در R3 اولویت P1 دارد | P0 (CLAUDE.md) |
| 4 | R3 وضعیت `INCONSISTENT` و `ACCESSIBLE` دارد | فقط PASS، FAIL، BLOCKED، NOT_TESTED و OUT_OF_SCOPE |
| 5 | D6 جدول پروانه، قرارداد، اعلان و پیش‌نویس ندارد | افزوده شد (بخش ۱) |
| 6 | §13.3 `awaiting_payment_or_agreement` دارد و لغو و انقضای پیشنهاد ندارد | وضعیت‌های D4.1 + لغو مراجع پیش از پذیرش + `quote_expired` |
| 7 | D4.1 وضعیت‌های گذرای سیستمی دارد (`submitted`، `quoted`، `accepted_quote`، `agreement_signed`، `payment_verified`، `ready_for_delivery`) | رویداد ثبت‌شده در تاریخچه می‌شوند، نه وضعیت ماندگار. کارکنان کلیک کمتری دارند و حالت «گیرکرده» پیش نمی‌آید |
| 8 | D4.1 `needs_information → submitted` | `→ pending_review` (`submitted` دیگر وضعیت نیست) |
| 9 | D4.1 راه پایانی برای انصراف بعد از پذیرش ندارد | ASSUMPTION: `cancelled_by_office` با دلیل الزامی (ردیف ۱۶) |
| 10 | §13.2 راه تماس و رضایت را در مرحلهٔ ۲ فرم می‌خواهد | (CLAUDE.md) تلفن فقط بعد از پذیرش پیشنهاد با رضایت جدا (`OD_NQ04` = فقط پذیرفته‌شده) |
| 11 | §13.2 تاریخ و مهلت‌ها را جمع می‌کند | فرم فقط بله/خیر «مهلت قانونی» می‌پرسد. «بله» یعنی ثبت انجام نمی‌شود و متن ارجاع (TODO_OWNER) نمایش داده می‌شود |
| 12 | §9 و §12.1: فایل پولی و رایگان، نمایش قیمت | فایل‌ها رایگان‌اند. کاتالوگ اصلاً ستون قیمت ندارد (AC-27) |
| 13 | §24 `users.phone`، `username` و `display_name` | ذخیره نمی‌شوند. تلفن در `contact_details` رمزگذاری‌شده و فقط با رضایت. نام خطاب در صورت نیاز در پاسخ‌های فرم رمزشده می‌آید |
| 14 | §24 `summary`، `details` و `original_name` متن آشکار | رمزگذاری‌شده (`answers_enc`، `original_name_enc`). جدول `request_answers` حذف شد |
| 15 | §10 منو هفت گزینه دارد (کانال، املاک، خودرو، تجارت) | فقط گزینه‌های داخل دامنهٔ نسخهٔ ۱. معرفی کانال تا رسیدن لینک کانال (D-02) در backlog می‌ماند |
| 16 | D5 «احراز مجدد مدیر» برای دیدن مدارک می‌خواهد | ربات تلگرام راه احراز مجدد ندارد. جایگزین: نقش + مجوز همان پرونده + چت خصوصی + پیام protected + log دسترسی + توصیهٔ رمز دومرحله‌ای به کارکنان |
| 17 | §54 تست در staging را شرط «انجام» می‌داند؛ `OD_STG` باز است | معیار «انجام» در CLAUDE.md حاکم است. staging = Compose محلی با توکن آزمایشی (پیش‌فرض `OD_STG`) |
| 18 | §21 ساختار پوشه‌های زیاد و ماژول‌های خارج از دامنه | ساختار سادهٔ بخش ۴ (handler / service / repository) |
| 19 | §23.1 `backup_job` و ClamAV | backup در برش ۶. ClamAV نه: مدارک فقط رمزشده نگه داشته می‌شوند، اجرا نمی‌شوند و نوعشان با امضای محتوا بررسی می‌شود (در backlog) |
| 20 | §18.3 whitelist مدیران در پیکربندی؛ `OD_D15` باز | OWNER از `OWNER_TELEGRAM_ID`. بقیه را OWNER در برش ۳ داخل ربات اضافه می‌کند و audit ثبت می‌شود |
| 21 | Stage A0/A (ممیزی فقط‌خواندنی) و `OD_AC_STATUS` | پاسخ داده شده: greenfield (CLAUDE.md، ۲۰۲۶-۱۲-۱۹) → «هیچ‌کدام» (H2). مرحله‌های A0/A موضوعیت ندارند |
| 22 | R3 مسیر اسناد را `docs/source/` می‌داند، فایل‌ها در `docs/` بودند؛ `V11_*` تکراری‌اند | انتقال با `mv`. `V11_*` مثل `V11_MULTI_FILE` نسخهٔ تکراری R3 حساب می‌شوند |
| 23 | AC-24 (سقف پنج خدمت) در R3 هست اما در CLAUDE.md خارج از دامنه | OUT_OF_SCOPE. کاتالوگ داده‌محور است ولی سقف پیاده نمی‌شود |
| 25 | ERD مدرک را فقط به `service_requests` وصل می‌کند | مدرک تا ثبت به پیش‌نویس تعلق دارد (ENG-23) |
| 26 | §13.2 «شرایط» را پیش از ثبت می‌خواهد ولی متنش را ندارد | متن `INTAKE_TERMS` با TODO_OWNER در صفحهٔ مرور می‌آید و ثبت، رضایت `intake_terms` نسخهٔ ۱ را در `consent_records` ثبت می‌کند |
| 24 | AC-26 گیت پروانه را برش ۳ می‌سازد، ولی فرم برش ۲ بدون خدمت فعال تست‌پذیر نیست | برش ۲ ثبت را فقط برای خدمت فعال می‌پذیرد. یک وکیل و پروانهٔ نمونه با `is_sample` ساخته می‌شود که production با آن شروع نمی‌شود |
| 27 | AC-10 از «پروندهٔ تخصیص‌یافته» می‌گوید ولی BRIEF و R3 سازوکار تخصیص ندارند | تخصیص = وکیلِ خدمتِ پرونده (ENG-24، ENG-27). OWNER همه را می‌بیند |
| 28 | D4.1 درخواست اطلاعات را به ADMIN یا OPERATOR می‌دهد | فقط وکیل خدمت و OWNER (A-21، A-22) |
| 29 | برش ۴ در CLAUDE.md «notifications» دارد ولی برش ۳ بدون اعلان کار نمی‌کند | outbox، worker و حذف پیام‌های protected در برش ۳ ساخته شدند (ENG-31، ENG-33). برش ۴ اعلان‌های وضعیت‌های باقی‌مانده و تیکت را اضافه می‌کند |

---

## مدل دادهٔ نسخهٔ ۱ (ERD؛ تأییدشده)

قواعد:
- `ENC` = رمزگذاری‌شده با AES-256-GCM پیش از نوشتن در DB (کلید از `DATA_ENCRYPTION_KEY` در env، با شناسهٔ کلید در سرآیند ciphertext برای چرخش کلید). از برش ۲ فعال می‌شود؛ برش ۱ هیچ دادهٔ متن آزاد یا مدرکی ذخیره نمی‌کند.
- فایل‌های آپلودی کاربر روی دیسک فقط به‌صورت رمزگذاری‌شده و با نام تصادفی (`storage_key`) ذخیره می‌شوند. فایل‌های رایگان کاتالوگ محتوای عمومی‌اند و رمزگذاری نمی‌شوند، ولی checksum دارند.
- `file_id` تلگرامِ مدارک کاربر نگه داشته نمی‌شود (با توکن ربات قابل دانلود دوباره است)؛ فقط `file_unique_id` برای جلوگیری از ثبت تکراری.
- از پروفایل تلگرام هیچ نام یا username ذخیره نمی‌شود. تلفن فقط بعد از پذیرش پیشنهاد قیمت، با رضایت جدا، در جدول جدا و رمزگذاری‌شده.
- همهٔ زمان‌ها `timestamptz` در UTC.
- جدول‌های برش ۱ با ★ مشخص‌اند؛ بقیه در برش خودشان با migration جدا ساخته می‌شوند، اما شکلشان همین است.

```mermaid
erDiagram
  users ||--o{ referral_events : "entered via"
  users ||--o{ file_deliveries : receives
  free_files ||--o{ file_deliveries : "delivered as"
  users ||--o| staff_members : "may be"
  staff_members ||--o| providers : "lawyer is"
  providers ||--o{ provider_licences : holds
  providers ||--o{ services : provides
  users ||--o{ form_drafts : fills
  services ||--o{ form_drafts : for
  users ||--o{ service_requests : submits
  services ||--o{ service_requests : of
  service_requests ||--o{ request_status_events : history
  service_requests ||--o{ attachments : has
  service_requests ||--o{ information_requests : asks
  service_requests ||--o{ quotes : priced
  service_requests ||--o| agreements : "contract with lawyer"
  service_requests ||--o{ payments : "recorded by staff"
  users ||--o{ consent_records : gives
  users ||--o{ contact_details : "phone after quote"
  consent_records ||--|| contact_details : "required for"
  users ||--o{ support_tickets : opens
  support_tickets ||--o{ support_messages : contains
  users ||--o{ notifications : "recipient"
  attachments ||--o{ document_access_logs : "viewed in"
  staff_members ||--o{ document_access_logs : viewer
  users ||--o{ deletion_requests : requests
  deletion_requests ||--o{ deletion_actions : performs

  users {
    bigint id PK "★"
    bigint telegram_user_id UK
    text status "active|blocked_bot|deleted"
    text first_source_code "nullable"
    timestamptz created_at
    timestamptz last_seen_at
  }
  referral_events {
    bigint id PK "★"
    bigint user_id FK
    text source_code "UK(user_id,source_code)"
    timestamptz created_at
  }
  free_files {
    bigint id PK "★"
    text code UK
    text title
    text description
    text display_filename
    text mime_type
    int size_bytes
    text sha256
    text storage_key UK "random name"
    text telegram_file_id "cache, nullable"
    bool is_active
    bool is_sample "production refuses to start if active"
    int sort_order
  }
  file_deliveries {
    bigint id PK "★"
    bigint user_id FK
    bigint free_file_id FK
    text idempotency_key "UK(user_id,idempotency_key)"
    text status "pending|sent|failed"
    timestamptz created_at
    timestamptz sent_at
  }
  service_heartbeats {
    text name PK "★"
    timestamptz started_at
    timestamptz last_beat_at
    timestamptz last_telegram_ok_at
  }
  staff_members {
    bigint id PK
    bigint user_id FK,UK
    text role "OWNER|ADMIN|OPERATOR|CONTENT_EDITOR"
    bool is_active
    bigint created_by FK
  }
  providers {
    bigint id PK
    bigint staff_member_id FK,UK "lawyer = ADMIN"
    text display_name
  }
  provider_licences {
    bigint id PK
    bigint provider_id FK
    text licence_number
    text issuing_body
    date valid_until
    text status "pending|verified|revoked"
    bigint verified_by FK "must be OWNER"
    timestamptz verified_at
  }
  services {
    bigint id PK
    text code UK
    text title
    text description
    text out_of_scope
    text required_documents
    bigint provider_id FK "required when active"
    bool is_active "only with verified licence"
    int form_version
    int sort_order
  }
  form_drafts {
    bigint id PK
    bigint user_id FK "UK(user_id,service_id)"
    bigint service_id FK
    int step
    bytea answers_enc "ENC"
    timestamptz updated_at
  }
  service_requests {
    bigint id PK
    text tracking_code UK "random, Latin, no 0/O/1/I"
    bigint user_id FK
    bigint service_id FK
    text status
    int form_version
    bytea answers_enc "ENC: all free text and answers"
    bool deadline_declared
    bigint assigned_staff_id FK
    int version "optimistic lock"
    timestamptz submitted_at
  }
  request_status_events {
    bigint id PK
    bigint request_id FK
    text from_status
    text to_status
    text actor_type "customer|staff|system"
    bigint actor_staff_id FK
    bytea reason_enc "ENC"
    text idempotency_key UK
    timestamptz created_at
  }
  attachments {
    bigint id PK
    bigint request_id FK
    bigint owner_user_id FK
    text uploaded_by "customer|staff"
    text storage_key UK "file on disk: ENC"
    bytea original_name_enc "ENC"
    text mime_type
    int size_bytes
    text sha256_ciphertext
    text telegram_file_unique_id "UK(request_id,..)"
    text status "quarantine|accepted|rejected|deleted"
  }
  information_requests {
    bigint id PK
    bigint request_id FK
    bigint asked_by FK
    bytea question_enc "ENC"
    bytea answer_enc "ENC"
    timestamptz answered_at
  }
  quotes {
    bigint id PK
    bigint request_id FK "one open quote per request"
    numeric amount
    text currency
    bytea scope_enc "ENC"
    timestamptz expires_at
    text status "sent|accepted|rejected|expired|withdrawn"
    bigint created_by FK
  }
  agreements {
    bigint id PK
    bigint request_id FK,UK
    bigint quote_id FK
    text status "required|signed|cancelled"
    bytea reference_enc "ENC"
    bigint recorded_by FK
    timestamptz signed_at
  }
  payments {
    bigint id PK
    bigint request_id FK
    numeric amount
    text currency
    text status "pending|verified|rejected|refunded|cancelled"
    bytea reference_enc "ENC"
    bigint verified_by FK
    timestamptz verified_at
  }
  consent_records {
    bigint id PK
    bigint user_id FK "UK(user,type,version)"
    text consent_type
    int version
    timestamptz accepted_at
    timestamptz withdrawn_at
  }
  contact_details {
    bigint id PK
    bigint user_id FK
    bigint request_id FK
    bigint consent_record_id FK "NOT NULL"
    bytea phone_enc "ENC"
  }
  support_tickets {
    bigint id PK
    text ticket_code UK
    bigint user_id FK
    text category
    text status
    bigint assigned_staff_id FK
  }
  support_messages {
    bigint id PK
    bigint ticket_id FK
    text sender_type
    bytea body_enc "ENC"
    bigint attachment_id FK
  }
  notifications {
    bigint id PK
    bigint recipient_user_id FK
    text template_key "no free text stored"
    jsonb params "ids, codes, amounts only"
    text status "pending|sent|failed|undeliverable"
    int attempts
    timestamptz next_attempt_at
    text idempotency_key UK
  }
  document_access_logs {
    bigint id PK "append-only"
    bigint attachment_id FK
    bigint staff_id FK
    text action
    text result
    timestamptz occurred_at
  }
  pending_message_deletions {
    bigint id PK
    bigint chat_id
    bigint message_id
    timestamptz delete_due_at "sent_at + 24h"
    timestamptz done_at
    int attempts
  }
  audit_logs {
    bigint id PK "append-only"
    text actor_type
    bigint actor_staff_id FK
    text action
    text target_type
    bigint target_id
    jsonb metadata "ids only"
  }
  deletion_requests {
    bigint id PK
    bigint user_id FK
    text status
    timestamptz requested_at
    timestamptz completed_at
  }
  deletion_actions {
    bigint id PK
    bigint deletion_request_id FK
    text target_type
    bigint target_id
    text result
  }
```

جدول‌هایی که CLAUDE.md خواسته و D6 نداشت: `provider_licences`، `agreements`، `notifications`، `form_drafts` (همه بالا هستند). جدول‌های پرداخت پولی فایل (`file_orders`، `entitlements`، قیمت در کاتالوگ) عمداً ساخته نمی‌شوند.

---
