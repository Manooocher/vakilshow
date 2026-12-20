"""Every text a person sees in the bot. The owner reviews wording here, in one place.

Rules (see CLAUDE.md, conversation design):
- each line starts with a Persian word, so right-to-left text stays readable;
- Persian digits in prose; correct نیم‌فاصله;
- no promise of an outcome, response time, case acceptance or absolute confidentiality;
- TODO_OWNER marks content only the owner can write. Production refuses to start while any remains.

Templates use str.format with named fields. Values are HTML-escaped by the caller.
"""

# Buttons
BTN_FILES = "فایل‌های رایگان"
BTN_REQUEST = "درخواست بررسی قرارداد"
BTN_PRIVACY = "حریم خصوصی"
BTN_BACK = "بازگشت"
BTN_MAIN_MENU = "منوی اصلی"
BTN_GET_FILE = "دریافت فایل"
BTN_RETRY = "دوباره امتحان کنید"

# Bot command descriptions (shown in Telegram's command menu)
COMMAND_START = "شروع"
COMMAND_MENU = "منوی اصلی"
COMMAND_PRIVACY = "حریم خصوصی"


# P2: main menu
MAIN_MENU = "منوی اصلی\n\nیکی از گزینه‌ها را انتخاب کنید."
NOTHING_TO_CANCEL = "کاری در جریان نیست.\n\nیکی از گزینه‌ها را انتخاب کنید."

# P3: free files list
FILES_LIST = (
    "فایل‌های رایگان\n"
    "\n"
    "این فایل‌ها برای آگاهی عمومی است و جای مشورت با وکیل را نمی‌گیرد.\n"
    "فایل مورد نظر را انتخاب کنید."
)
FILES_EMPTY = "فایل‌های رایگان\n\nهنوز فایلی در این بخش نیست."

# P4: file detail. {title} and {description} come from the catalogue.
FILE_DETAIL = "{title}\n\n{description}\n\nنوع فایل: {kind}\nحجم: {size}"
FILE_KIND_PDF = "PDF"
SIZE_BYTES = "{n} بایت"
SIZE_KB = "{n} کیلوبایت"
SIZE_MB = "{n} مگابایت"

# Delivery
FILE_SENDING_TOAST = "در حال ارسال…"
FILE_SENT = "فایل «{title}» را فرستادیم.\n\nاگر کار دیگری دارید، یکی از گزینه‌ها را انتخاب کنید."
FILE_ALREADY_SENT_TOAST = "این فایل همین حالا فرستاده شد."
FILE_UNAVAILABLE_TOAST = "این فایل دیگر در دسترس نیست."
FILE_SEND_FAILED = "ارسال فایل انجام نشد.\n\nلطفاً کمی بعد دوباره امتحان کنید."


# P10, P11
EXPIRED_BUTTON_TOAST = "این دکمه قدیمی است."
UNEXPECTED_ERROR = "مشکلی پیش آمد و کار انجام نشد.\n\nلطفاً دوباره امتحان کنید."

# Sample catalogue entries (development only; production refuses to start while they are active)
SAMPLE_1_TITLE = "نمونهٔ آزمایشی ۱ (بدون محتوای حقوقی)"
SAMPLE_2_TITLE = "نمونهٔ آزمایشی ۲ (بدون محتوای حقوقی)"
SAMPLE_DESCRIPTION = "این فایل فقط برای آزمایش ربات است و محتوای حقوقی ندارد."

# Sample legal service (development only; production refuses to start while it is active)
SAMPLE_PROVIDER_NAME = "وکیل نمونه (آزمایشی)"
SAMPLE_SERVICE_TITLE = "بررسی قرارداد ملکی پیش از امضا (نمونهٔ آزمایشی)"
SAMPLE_SERVICE_DESCRIPTION = (
    "این خدمت نمونه فقط برای آزمایش ربات است و هیچ وکیلی آن را بررسی نمی‌کند."
)
SAMPLE_SERVICE_OUT_OF_SCOPE = "همه چیز؛ این نمونه خدمت واقعی ندارد."
SAMPLE_SERVICE_DOCUMENTS = "یک فایل PDF یا عکس آزمایشی، بدون اطلاعات واقعی."

# Buttons added in slice 2
BTN_MY_REQUESTS = "درخواست‌های من"
BTN_START_FORM = "شروع"
BTN_RESUME = "ادامهٔ درخواست"
BTN_RESTART = "شروع از اول"
BTN_CONTINUE = "ادامه"
BTN_REMOVE_DOC = "حذف مدرک {n}"
BTN_SUBMIT = "ثبت درخواست"
BTN_CANCEL_REQUEST = "انصراف از درخواست"
BTN_CONFIRM_DISCARD = "بله، پاک شود"
BTN_KEEP = "نه، برگردیم"
BTN_DRAFT_ENTRY = "درخواست نیمه‌تمام: ادامه"

# P1: /start
WELCOME = (
    "سلام. به ربات دفتر وکالت TODO_OWNER[نام دفتر] خوش آمدید.\n"
    "\n"
    "این ربات فایل‌های رایگان آموزشی دفتر را برایتان می‌فرستد.\n"
    "همچنین درخواست بررسی قرارداد ملکی پیش از امضا را برای دفتر ثبت می‌کند.\n"
    "\n"
    "این ربات نظر حقوقی نمی‌دهد.\n"
    "ثبت درخواست به این معنا نیست که دفتر پرونده را پذیرفته است.\n"
    "\n"
    "یکی از گزینه‌های زیر را انتخاب کنید."
)

# Leaving a form keeps the draft (D15, D20)
MAIN_MENU_DRAFT_KEPT = (
    "منوی اصلی\n"
    "\n"
    "پاسخ‌های درخواست شما ذخیره شد. هر وقت خواستید، از «درخواست بررسی قرارداد» ادامه دهید.\n"
    "\n"
    "یکی از گزینه‌ها را انتخاب کنید."
)
FORM_PAUSED = (
    "پر کردن فرم متوقف شد.\n"
    "\n"
    "پاسخ‌های درخواست شما ذخیره شد. هر وقت خواستید، از «درخواست بررسی قرارداد» ادامه دهید یا آن را پاک کنید.\n"
    "\n"
    "یکی از گزینه‌ها را انتخاب کنید."
)

# D1: no service open. OFFICE_CONTACT fills {contact} everywhere.
REQUEST_CLOSED = (
    "درخواست بررسی قرارداد\n"
    "\n"
    "این بخش فعلاً درخواست تازه نمی‌پذیرد.\n"
    "\n"
    "اگر برای کارتان مهلت قانونی دارید، منتظر این بخش نمانید و مستقیم با دفتر تماس بگیرید: {contact}\n"
    "\n"
    "لطفاً مدرکی در این گفتگو نفرستید."
)
OFFICE_CONTACT = "TODO_OWNER[راه تماس مستقیم با دفتر]"

# D2, D3: service intro and saved draft. {title} etc. come from the services table.
SERVICE_INTRO = (
    "{title}\n"
    "\n"
    "{description}\n"
    "\n"
    "این خدمت شامل این موارد نمی‌شود:\n"
    "{out_of_scope}\n"
    "\n"
    "مدارکی که لازم است:\n"
    "{required_documents}\n"
    "\n"
    "پیش از شروع بدانید:\n"
    "این ربات نظر حقوقی نمی‌دهد.\n"
    "ثبت درخواست به این معنا نیست که دفتر پرونده را پذیرفته است.\n"
    "رمز عبور، کد یک‌بارمصرف یا اطلاعات بانکی نفرستید.\n"
    "\n"
    "فرم پنج مرحلهٔ کوتاه دارد. پاسخ‌ها ذخیره می‌شوند و می‌توانید بعداً ادامه دهید."
)
DRAFT_FOUND = (
    "درخواست نیمه‌تمام\n"
    "\n"
    "یک درخواست نیمه‌تمام دارید.\n"
    "آخرین تغییر: {updated}\n"
    "مرحلهٔ فعلی: {step}\n"
    "\n"
    "ادامه می‌دهید یا از اول شروع می‌کنید؟"
)
STEP_OF = "{n} از ۵"
STEP_REVIEW_NAME = "مرور و ثبت"

# D4-D7: choice steps. Option labels are the builder's proposal for the owner to review.
STEP_ROLE = "مرحلهٔ ۱ از ۵: نقش شما\n\nشما در این قرارداد چه نقشی دارید؟"
ROLE_BUYER = "خریدار"
ROLE_SELLER = "فروشنده"
ROLE_TENANT = "مستأجر"
ROLE_LANDLORD = "موجر"
ROLE_OTHER = "نقش دیگر"
STEP_CONTRACT = "مرحلهٔ ۲ از ۵: نوع قرارداد\n\nقرارداد از چه نوعی است؟"
CONTRACT_SALE = "خرید و فروش"
CONTRACT_LEASE = "اجاره"
CONTRACT_PRESALE = "پیش‌فروش ساختمان"
CONTRACT_PARTNERSHIP = "مشارکت در ساخت"
CONTRACT_OTHER = "نوع دیگر"
STEP_DEADLINE = (
    "مرحلهٔ ۳ از ۵: مهلت قانونی\n"
    "\n"
    "آیا کار شما مهلت قانونی دارد؟\n"
    "منظور تاریخی است که اگر بگذرد، ممکن است حقی را از دست بدهید؛ مثل مهلت اعتراض یا مهلت طرح دعوا.\n"
    "\n"
    "این ربات برای زمان پاسخ قولی نمی‌دهد. برای همین کارهایی را که مهلت قانونی دارند از این راه نمی‌پذیرد."
)
DEADLINE_YES = "بله، مهلت دارد"
DEADLINE_NO = "نه، مهلتی ندارد"
CURRENT_CHOICE = "انتخاب فعلی: {choice}"
DEADLINE_BLOCKED = (
    "ثبت از این راه ممکن نیست\n"
    "\n"
    "کارهایی که مهلت قانونی دارند در این ربات ثبت نمی‌شوند، تا مهلتی به‌خاطر تأخیر از دست نرود.\n"
    "لطفاً همین حالا مستقیم با دفتر تماس بگیرید: {contact}\n"
    "\n"
    "اگر اشتباه انتخاب کرده‌اید، «بازگشت» را بزنید."
)

# D8, D9: description
STEP_DESCRIPTION = (
    "مرحلهٔ ۴ از ۵: شرح کوتاه\n"
    "\n"
    "در یک پیام بنویسید چه چیزی در این قرارداد برایتان مهم است یا نگرانتان کرده است.\n"
    "مثلاً مبلغ قرارداد، تاریخ تحویل ملک، یا بندی که برایتان روشن نیست.\n"
    "\n"
    "لطفاً رمز عبور، کد یک‌بارمصرف یا اطلاعات بانکی ننویسید.\n"
    "متن شما رمزگذاری‌شده ذخیره می‌شود."
)
CURRENT_DESCRIPTION = (
    "شرح فعلی شما:\n"
    "{text}\n"
    "\n"
    "برای تغییر، متن تازه بفرستید. برای نگه‌داشتن همین متن، «ادامه» را بزنید."
)
DESCRIPTION_SAVED = "شرح شما ذخیره شد."
DESCRIPTION_TOO_SHORT = (
    "این متن ذخیره نشد، چون خیلی کوتاه است.\n\nلطفاً کمی بیشتر توضیح دهید؛ دست‌کم {min} حرف."
)
DESCRIPTION_TOO_LONG = (
    "این متن ذخیره نشد، چون از {max} حرف بلندتر است.\n"
    "\n"
    "لطفاً کوتاه‌ترش کنید و دوباره بفرستید. مدارک را در مرحلهٔ بعد جدا می‌فرستید."
)

# D10-D12: documents
STEP_DOCUMENTS = (
    "مرحلهٔ ۵ از ۵: مدارک\n"
    "\n"
    "متن قرارداد یا پیش‌نویس آن را بفرستید. اگر مدرک دیگری هم به آن مربوط است، آن را هم بفرستید.\n"
    "فایل PDF یا عکس بفرستید؛ هر فایل حداکثر {max_mb} مگابایت و روی هم حداکثر {max_files} فایل.\n"
    "لطفاً عکس‌ها واضح و خوانا باشند.\n"
    "مدارک رمزگذاری‌شده ذخیره می‌شوند."
)
DOCS_NONE = "هنوز مدرکی نفرستاده‌اید."
DOCS_HEADER = "مدارک فرستاده‌شده:"
DOC_LINE = "مدرک {n}: {name}"
DOC_PHOTO = "عکس"
DOCS_CONTINUE_HINT = "اگر مدرک دیگری ندارید، «ادامه» را بزنید."
DOC_RECEIVED = "مدرک {n} دریافت شد."
DOC_CAPTION_IGNORED = "متنی که همراه فایل نوشتید ذخیره نشد. اگر لازم است، با «بازگشت» به مرحلهٔ شرح بروید و شرح کامل را همراه این توضیح دوباره بفرستید؛ متن تازه جای شرح قبلی را می‌گیرد."
DOC_REMOVED_TOAST = "مدرک حذف شد."
DOCS_REQUIRED_TOAST = "دست‌کم یک مدرک بفرستید."

# Input errors inside the form
DOC_TOO_BIG = (
    "این فایل ذخیره نشد، چون از {max_mb} مگابایت بزرگ‌تر است.\n"
    "\n"
    "لطفاً فایل کوچک‌تری بفرستید؛ مثلاً از هر صفحه جدا عکس بگیرید."
)
DOC_BAD_TYPE = (
    "این فایل ذخیره نشد، چون نوع آن پذیرفته نمی‌شود.\n"
    "\n"
    "لطفاً PDF یا عکس بفرستید. اگر عکس را به‌صورت فایل فرستاده‌اید، آن را به‌صورت عکس معمولی بفرستید."
)
DOC_LIMIT = (
    "این فایل ذخیره نشد، چون حداکثر {max_files} مدرک می‌توانید بفرستید.\n"
    "\n"
    "اگر یکی از مدارک اضافه است، آن را حذف کنید و دوباره بفرستید."
)
DOC_DUPLICATE = "این فایل را قبلاً فرستاده‌اید و دوباره ذخیره نشد."
DOC_DOWNLOAD_FAILED = (
    "دریافت این فایل از تلگرام انجام نشد و ذخیره نشد.\n\nلطفاً کمی بعد همان فایل را دوباره بفرستید."
)
EXPECTS_FILE = (
    "متن شما ذخیره نشد، چون در این مرحله ربات منتظر فایل است.\n"
    "\n"
    "اگر می‌خواهید شرح را تغییر دهید، «بازگشت» را بزنید."
)
EXPECTS_TEXT = (
    "این فایل ذخیره نشد، چون در این مرحله ربات منتظر متن است.\n\nمدارک را در مرحلهٔ ۵ بفرستید."
)
USE_BUTTONS = "پیام شما ذخیره نشد. در این مرحله یکی از دکمه‌ها را انتخاب کنید."
FORM_STALE_TOAST = "این دکمه مربوط به مرحلهٔ دیگری است."

# D13, D14: review and submission
REVIEW = (
    "مرور و ثبت\n"
    "\n"
    "خدمت: {service}\n"
    "نقش شما: {role}\n"
    "نوع قرارداد: {contract}\n"
    "مهلت قانونی: ندارد\n"
    "مدارک: {docs} فایل\n"
    "\n"
    "شرح شما:\n"
    "{description}\n"
    "\n"
    "با زدن «ثبت درخواست» این شرایط را می‌پذیرید:\n"
    "{terms}\n"
    "\n"
    "ثبت درخواست به این معنا نیست که دفتر پرونده را پذیرفته است.\n"
    "اگر دفتر بتواند درخواست را بپذیرد، هزینه را اعلام می‌کند و تصمیم با شماست."
)
INTAKE_TERMS = "متن شرایط: TODO_OWNER[شرایط بررسی اولیه و استفاده از اطلاعات و مدارک]"
FORM_INCOMPLETE_TOAST = "فرم کامل نیست. مرحلهٔ ناقص را نشان می‌دهیم."
SERVICE_CLOSED_ON_SUBMIT = (
    "درخواست ثبت نشد، چون این خدمت همین حالا درخواست تازه نمی‌پذیرد.\n"
    "\n"
    "پاسخ‌ها و مدارک شما ذخیره ماند. اگر نمی‌خواهید بماند، «انصراف از درخواست» را بزنید.\n"
    "اگر کارتان فوری است، مستقیم با دفتر تماس بگیرید: {contact}"
)
SUBMITTED_NOTE = "درخواست ثبت شد. کد پیگیری در پیام بعد آمده است."
REQUEST_SUBMITTED = (
    "درخواست شما ثبت شد.\n"
    "\n"
    "کد پیگیری:\n"
    "<code>{code}</code>\n"
    "\n"
    "وضعیت: {status}\n"
    "زمان ثبت: {submitted}\n"
    "\n"
    "اگر با دفتر تماس گرفتید، این کد را بگویید.\n"
    "وضعیت درخواست را هر وقت خواستید در «درخواست‌های من» ببینید.\n"
    "\n"
    "ثبت درخواست به این معنا نیست که دفتر پرونده را پذیرفته است."
)
ALREADY_SUBMITTED_TOAST = "این درخواست قبلاً ثبت شده است."

# D16-D18: cancel and restart
DISCARD_CONFIRM = (
    "پاک‌کردن پاسخ‌ها\n"
    "\n"
    "پاسخ‌ها و مدارکی که در این درخواست فرستاده‌اید از ربات پاک می‌شوند.\n"
    "\n"
    "مطمئن هستید؟"
)
DRAFT_DISCARDED = (
    "پاسخ‌ها و مدارک این درخواست از ربات پاک شد.\n"
    "\n"
    "فایل‌هایی که در این گفتگو فرستادید در تلگرام شما می‌ماند و پاک‌کردنشان با خودتان است.\n"
    "\n"
    "یکی از گزینه‌ها را انتخاب کنید."
)

# D19, D21: my requests
MY_REQUESTS = "درخواست‌های من\n\nبرای دیدن جزئیات، یکی را انتخاب کنید."
MY_REQUESTS_EMPTY = "درخواست‌های من\n\nهنوز درخواستی ثبت نکرده‌اید."
MY_REQUEST_BUTTON = "{status}: {code}"
REQUEST_DETAIL = (
    "درخواست {service}\n"
    "\n"
    "کد پیگیری:\n"
    "<code>{code}</code>\n"
    "\n"
    "وضعیت: {status}\n"
    "زمان ثبت: {submitted}\n"
    "مدارک: {docs} فایل"
)
STATUS_PENDING_REVIEW = "در انتظار بررسی"
REQUEST_NOT_FOUND_TOAST = "این درخواست پیدا نشد."
DATETIME = "{date}، ساعت {time}"

# P7: privacy. Facts describe what slices 1-2 store; policy wording belongs to the owner.
PRIVACY = (
    "حریم خصوصی\n"
    "\n"
    "این ربات این اطلاعات را نگه می‌دارد:\n"
    "شناسهٔ عددی تلگرام شما،\n"
    "لینک‌هایی که از آن‌ها وارد ربات شدید،\n"
    "زمان اولین و آخرین استفادهٔ شما از ربات،\n"
    "اینکه ربات را بسته‌اید یا نه،\n"
    "فایل‌های رایگانی که گرفته‌اید و زمان آن،\n"
    "پاسخ‌های فرم درخواست، مدارکی که برای درخواست می‌فرستید و نام فایل آن‌ها،\n"
    "اینکه شرایط ثبت درخواست را پذیرفته‌اید و زمان آن،\n"
    "کد پیگیری و وضعیت درخواست‌هایتان،\n"
    "پرسش‌های دفتر و پاسخ‌های شما،\n"
    "پیشنهاد هزینهٔ دفتر و تصمیم شما دربارهٔ آن،\n"
    "شمارهٔ تلفن شما، فقط اگر پس از پذیرفتن پیشنهاد خودتان آن را بفرستید.\n"
    "\n"
    "پاسخ‌ها، شرح، مدارک، نام فایل‌ها و شمارهٔ تلفن شما رمزگذاری‌شده ذخیره می‌شوند.\n"
    "نام شما و پیام‌هایی که بیرون از فرم و پاسخ به پرسش دفتر می‌فرستید ذخیره نمی‌شود.\n"
    "گزارش‌های فنی ربات شناسهٔ داخلی شما را دارند، اما متن پیام‌ها و نام فایل‌ها را نه.\n"
    "\n"
    "در دفتر، فقط وکیل همان خدمت و مالک دفتر درخواست و مدارک شما را می‌بینند و هر بار دیدن مدرک ثبت می‌شود.\n"
    "مدت نگهداری این اطلاعات: TODO_OWNER\n"
    "راه درخواست حذف اطلاعات: TODO_OWNER\n"
    "\n"
    "پیام‌ها و فایل‌های این گفتگو در تلگرام و روی گوشی شما هم می‌ماند و پاک‌کردن آن‌ها با خود شماست."
)

# P8, P9: messages the bot is not waiting for
UNKNOWN_TEXT = (
    "پیام شما ذخیره نشد، چون ربات الان منتظر پیام نوشتاری نیست.\n\nلطفاً از دکمه‌ها استفاده کنید."
)
NON_TEXT_MESSAGE = (
    "فایل یا عکسی که فرستادید ذخیره نشد، چون ربات الان منتظر مدرک نیست.\n"
    "\n"
    "مدارک را فقط در مرحلهٔ «مدارک» فرم درخواست بفرستید.\n"
    "اگر مدرک شخصی فرستاده‌اید، می‌توانید آن را از همین گفتگو پاک کنید."
)


# Slice 3: staff panel, case, information request, quote, licence gate (flows.md, برش ۳)
COMMAND_STAFF = "پنل کارکنان"
STAFF_HOME = (
    "پنل کارکنان\n"
    "نقش شما: {role}\n"
    "\n"
    "در انتظار بررسی: {new}\n"
    "منتظر پاسخ مراجع: {info}\n"
    "منتظر تصمیم مراجع دربارهٔ پیشنهاد: {offer}\n"
    "پیشنهاد پذیرفته‌شده، منتظر قرارداد: {agreed}\n"
    "پیام‌هایی که به مراجع نرسید: {undelivered}"
)
STAFF_TELEGRAM_STATUS = "آخرین ارتباط موفق ربات با تلگرام: {when}"
STAFF_HOME_NO_CASES = (
    "پنل کارکنان\n"
    "نقش شما: {role}\n"
    "\n"
    "در این نسخه پرونده‌ای به این نقش سپرده نمی‌شود. کار این نقش با بخش پشتیبانی شروع می‌شود که هنوز ساخته نشده است."
)
ROLE_LABEL_OWNER = "مالک"
ROLE_LABEL_ADMIN = "مدیر پرونده"
ROLE_LABEL_OPERATOR = "اپراتور"
ROLE_LABEL_CONTENT_EDITOR = "ویرایشگر محتوا"
BTN_STAFF_QUEUE = "صف درخواست‌ها"
BTN_STAFF_SEARCH = "جست‌وجوی کد پیگیری"
BTN_STAFF_LAWYERS = "وکیل‌ها و خدمت‌ها"
BTN_STAFF_TEAM = "کارکنان"
BTN_STAFF_HOME = "پنل کارکنان"
STAFF_QUEUE = "صف درخواست‌ها\n\nیک دسته را انتخاب کنید."
QUEUE_NEW = "در انتظار بررسی ({n})"
QUEUE_INFO = "منتظر پاسخ مراجع ({n})"
QUEUE_OFFER = "منتظر تصمیم دربارهٔ پیشنهاد ({n})"
QUEUE_AGREED = "پیشنهاد پذیرفته‌شده ({n})"
QUEUE_CLOSED = "بسته‌شده‌ها (۲۰ مورد آخر)"
STAFF_QUEUE_LIST = "{title}\n\nپرونده‌ای را انتخاب کنید. حداکثر ۲۰ مورد نشان داده می‌شود."
STAFF_QUEUE_EMPTY = "{title}\n\nپرونده‌ای در این دسته نیست."
CASE_BUTTON = "پرونده {code}، {date}"
STAFF_CASE = (
    "پرونده:\n"
    "<code>{code}</code>\n"
    "\n"
    "وضعیت: {status}\n"
    "خدمت: {service}\n"
    "زمان ثبت: {submitted}\n"
    "نقش مراجع: {role}\n"
    "نوع قرارداد: {contract}\n"
    "مهلت قانونی: {deadline}\n"
    "\n"
    "شرح مراجع:\n"
    "{description}\n"
    "\n"
    "مدارک: {docs} فایل"
)
CASE_DEADLINE_NO = "ندارد (به گفتهٔ مراجع)"
CASE_INFO_SECTION = "آخرین پرسش دفتر ({asked}):\n{question}\n\nپاسخ مراجع:\n{answer}"
CASE_INFO_PENDING = "هنوز نرسیده است."
CASE_QUOTE_SECTION = (
    "پیشنهاد هزینه ({status}):\nمبلغ: {amount} تومان\nاعتبار تا: {expires}\nدامنهٔ کار:\n{scope}"
)
QUOTE_STATUS_SENT = "منتظر تصمیم مراجع"
QUOTE_STATUS_ACCEPTED = "پذیرفته شد"
QUOTE_STATUS_REJECTED = "پذیرفته نشد"
QUOTE_STATUS_EXPIRED = "مهلتش گذشت"
CASE_REJECTED_REASON = "دلیل نپذیرفتن: {reason}"
CASE_PHONE = "تلفن مراجع (با رضایت خودش): {phone}"
CASE_UNDELIVERED = "هشدار: {n} پیام به مراجع نرسید، چون ربات را بسته است یا تلگرام پیام را نپذیرفت."
CASE_AUTO_DELETE = "این پیام ۲۴ ساعت بعد از این گفتگو پاک می‌شود."
BTN_CASE_DOC = "مدرک {n}"
BTN_CASE_ASK = "درخواست اطلاعات از مراجع"
BTN_CASE_QUOTE = "پیشنهاد هزینه"
BTN_CASE_REJECT = "نپذیرفتن درخواست"
BTN_CASE_BACK = "بازگشت به صف"
BTN_OPEN_CASE = "باز کردن پرونده"
BTN_CANCEL = "انصراف"
DOC_CAPTION = "مدرک {n} از پرونده:\n<code>{code}</code>\nاین پیام ۲۴ ساعت بعد پاک می‌شود."
DOC_MISSING_TOAST = "فایل این مدرک پیدا نشد یا سالم نیست. به مالک خبر دهید."
DOC_VIEW_FAILED_TOAST = "فرستادن مدرک ممکن نشد. لطفاً دوباره امتحان کنید."
STAFF_NOT_FOUND_TOAST = "این پرونده پیدا نشد یا در دسترس شما نیست."
STAFF_ROLE_TOAST = "این کار با نقش شما ممکن نیست."
STAFF_STALE_TOAST = "وضعیت پرونده عوض شده است. صفحهٔ تازه را ببینید."
ASK_PROMPT = (
    "درخواست اطلاعات از مراجع\n"
    "\n"
    "پرسش خود را در یک پیام بنویسید. اگر مدرکی لازم است، نامش را هم بنویسید.\n"
    "مراجع پرسش را همان‌طور که می‌نویسید می‌بیند."
)
ASK_CONFIRM = "این پرسش برای مراجع فرستاده شود؟\n\n{question}"
BTN_SEND_QUESTION = "فرستادن پرسش"
BTN_REWRITE = "نوشتن دوباره"
QUESTION_SENT = "پرسش ثبت شد و برای مراجع فرستاده می‌شود."
TEXT_TOO_SHORT = "این متن ذخیره نشد، چون کوتاه‌تر از {min} حرف است. لطفاً کامل‌تر بنویسید."
TEXT_TOO_LONG = "این متن ذخیره نشد، چون از {max} حرف بلندتر است. لطفاً کوتاه‌ترش کنید."
INPUT_EXPECTS_TEXT = "اینجا فقط متن پذیرفته می‌شود. فایل ذخیره نشد."
QUOTE_AMOUNT_PROMPT = (
    "پیشنهاد هزینه، مرحلهٔ ۱ از ۳\n\nمبلغ کل را به تومان و فقط با عدد بنویسید؛ مثلاً ۱۵۰۰۰۰۰۰."
)
QUOTE_AMOUNT_INVALID = "این مبلغ پذیرفته نشد. فقط عدد بنویسید، بیشتر از صفر و کمتر از {max} تومان."
QUOTE_SCOPE_PROMPT = (
    "پیشنهاد هزینه، مرحلهٔ ۲ از ۳\n"
    "\n"
    "دامنهٔ کار را بنویسید: این مبلغ برای چه کاری است و چه چیزی را شامل نمی‌شود. مراجع همین متن را می‌بیند."
)
QUOTE_VALIDITY_PROMPT = (
    "پیشنهاد هزینه، مرحلهٔ ۳ از ۳\n"
    "\n"
    "این پیشنهاد تا چند روز معتبر باشد؟ پس از آن، مراجع دیگر نمی‌تواند آن را بپذیرد."
)
BTN_DAYS = "{n} روز"
QUOTE_CONFIRM = (
    "این پیشنهاد برای مراجع فرستاده شود؟\n"
    "\n"
    "مبلغ: {amount} تومان\n"
    "اعتبار: تا {expires}\n"
    "دامنهٔ کار:\n"
    "{scope}"
)
BTN_SEND_QUOTE = "فرستادن پیشنهاد"
QUOTE_SENT_STAFF = "پیشنهاد ثبت شد و برای مراجع فرستاده می‌شود."
QUOTE_LICENCE_INVALID = (
    "پیشنهاد فرستاده نشد، چون پروانهٔ وکیل این خدمت تأییدشده و معتبر نیست. به مالک خبر دهید."
)
REJECT_REASONS_PROMPT = "نپذیرفتن درخواست\n\nدلیل را انتخاب کنید. مراجع همین دلیل را می‌بیند."
REASON_OUT_OF_SCOPE = "موضوع در دامنهٔ این خدمت نیست"
REASON_DEADLINE = "پرونده مهلت قانونی دارد"
REASON_CONFLICT = "تعارض منافع"
REASON_CAPACITY = "دفتر فعلاً نمی‌تواند بپذیرد"
REJECT_CONFIRM = "این درخواست با این دلیل پذیرفته نشود؟\n\nدلیل: {reason}\n\nاین کار برگشت ندارد."
BTN_CONFIRM_REJECT = "بله، نپذیرفتن"
REJECT_DONE_STAFF = "درخواست بسته شد و به مراجع خبر داده می‌شود."
SEARCH_PROMPT = "جست‌وجوی پرونده\n\nکد پیگیری را بفرستید؛ مثلاً ABCD-EFGH."
SEARCH_NOT_FOUND = "پرونده‌ای با این کد پیدا نشد یا در دسترس شما نیست. کد را دوباره بفرستید."
STAFF_TEAM = (
    "کارکنان\n"
    "\n"
    "کارکنان فعال: {n}\n"
    "\n"
    "برای افزودن کسی، لینک دعوت بسازید و فقط برای خود او بفرستید. هر لینک یک بار و تا ۲۴ ساعت کار می‌کند."
)
STAFF_MEMBER_BUTTON = "{role} شمارهٔ {id}، از {date}"
BTN_INVITE_ADMIN = "دعوت مدیر پرونده"
BTN_INVITE_OPERATOR = "دعوت اپراتور"
BTN_INVITE_EDITOR = "دعوت ویرایشگر محتوا"
INVITE_CREATED = (
    "لینک دعوت ساخته شد. آن را فقط برای همان شخص بفرستید.\n"
    "\n"
    "نقش: {role}\n"
    "اعتبار: تا {expires}، فقط یک بار\n"
    "\n"
    "<code>{link}</code>"
)
STAFF_MEMBER = "{role} شمارهٔ {id}\n\nعضو از: {date}\nوکیل خدمت: {provider}"
STAFF_NOT_A_LAWYER = "نیست"
BTN_DEACTIVATE = "غیرفعال کردن"
DEACTIVATE_CONFIRM = (
    "دسترسی این شخص به پنل کارکنان برداشته شود؟\n"
    "\n"
    "اگر وکیل یک خدمت است، آن خدمت هم غیرفعال می‌شود و درخواست تازه نمی‌گیرد."
)
BTN_CONFIRM_DEACTIVATE = "بله، غیرفعال کن"
STAFF_DEACTIVATED_TOAST = "دسترسی برداشته شد."
INVITE_ACCEPTED = (
    "به کارکنان دفتر پیوستید.\n"
    "\n"
    "نقش: {role}\n"
    "\n"
    "پنل کارکنان با فرمان /staff باز می‌شود. لطفاً برای حساب تلگرام خود رمز دومرحله‌ای فعال کنید."
)
INVITE_INVALID = (
    "این لینک دعوت معتبر نیست: یا استفاده شده، یا منقضی یا لغو شده است. از مالک لینک تازه بخواهید."
)
INVITE_ALREADY_STAFF = "شما از قبل جزو کارکنان هستید و لینک دعوت استفاده نشد."
STAFF_JOINED_OWNER = "یک نفر با لینک دعوت به کارکنان پیوست.\n\nنقش: {role}\nشمارهٔ کارمند: {id}"
LAWYERS_HOME = (
    "وکیل‌ها و خدمت‌ها\n"
    "\n"
    "خدمت فقط وقتی درخواست می‌گیرد که فعال باشد و وکیلش پروانهٔ تأییدشده و معتبر داشته باشد.\n"
    "اطلاعات پروانه و متن خدمت با فرمان‌های <code>add-lawyer</code> و <code>set-service</code> ثبت می‌شود (راهنمای مدیر)."
)
SERVICE_BUTTON = "خدمت: {title} ({state})"
PROVIDER_BUTTON = "وکیل: {name} ({licence})"
SERVICE_ACTIVE = "فعال"
SERVICE_INACTIVE = "غیرفعال"
LICENCE_VERIFIED = "پروانه تأییدشده تا {date}"
LICENCE_PENDING = "پروانه منتظر تأیید"
LICENCE_REVOKED = "تأیید پروانه لغو شده"
LICENCE_EXPIRED = "پروانه منقضی شده"
LICENCE_NONE = "بدون پروانه"
PROVIDER_DETAIL = (
    "وکیل: {name}\n"
    "\n"
    "شمارهٔ پروانه: {number}\n"
    "مرجع صدور: {issuer}\n"
    "اعتبار تا: {valid_until}\n"
    "وضعیت پروانه: {status}\n"
    "حساب تلگرام: {link_state}"
)
PROVIDER_LINKED = "پیوسته (مدیر پرونده شمارهٔ {id})"
PROVIDER_UNLINKED = "هنوز نپیوسته است"
PROVIDER_NO_LICENCE = "وکیل: {name}\n\nپروانه‌ای ثبت نشده است.\nحساب تلگرام: {link_state}"
BTN_VERIFY_LICENCE = "تأیید پروانه"
BTN_REVOKE_LICENCE = "لغو تأیید پروانه"
BTN_INVITE_LAWYER = "لینک دعوت برای این وکیل"
VERIFY_CONFIRM = (
    "پروانهٔ این وکیل را تأیید می‌کنید؟\n"
    "\n"
    "شمارهٔ پروانه: {number}\n"
    "مرجع صدور: {issuer}\n"
    "اعتبار تا: {valid_until}\n"
    "\n"
    "تأیید یعنی شما اعتبار این پروانه را از مرجع صدور بررسی کرده‌اید. شمارهٔ کارمندی شما به‌عنوان تأییدکننده ثبت می‌شود."
)
BTN_CONFIRM_VERIFY = "بله، تأیید می‌کنم"
VERIFY_EXPIRED_TOAST = "تاریخ اعتبار این پروانه گذشته است و تأیید نمی‌شود."
LICENCE_VERIFIED_TOAST = "پروانه تأیید شد."
REVOKE_CONFIRM = (
    "تأیید این پروانه لغو شود؟\n"
    "\n"
    "خدمت‌های این وکیل غیرفعال می‌شوند و درخواست تازه نمی‌گیرند. درخواست‌های ثبت‌شده سر جایشان می‌مانند."
)
BTN_CONFIRM_REVOKE = "بله، لغو کن"
LICENCE_REVOKED_TOAST = "تأیید پروانه لغو شد."
SERVICE_DETAIL = "خدمت: {title}\n\nوضعیت: {state}\nوکیل: {provider}\nپروانهٔ وکیل: {licence}"
SERVICE_NO_PROVIDER = "ثبت نشده"
SERVICE_GATE_PROBLEMS = "برای فعال شدن لازم است:\n{problems}"
GATE_NO_PROVIDER = "وکیلی برای این خدمت ثبت شود."
GATE_LICENCE = "پروانهٔ وکیل را مالک تأیید کند و تاریخ اعتبارش نگذشته باشد."
GATE_NOT_LINKED = "وکیل با لینک دعوت به ربات بپیوندد و دسترسی‌اش فعال باشد."
GATE_FORBIDDEN_TITLE = (
    "عنوان و متن خدمت «تنظیم دادخواست» نداشته باشد؛ این خدمت در نسخهٔ ۱ عرضه نمی‌شود."
)
BTN_ACTIVATE = "فعال کردن"
BTN_DEACTIVATE_SERVICE = "غیرفعال کردن خدمت"
SERVICE_ACTIVATED_TOAST = "خدمت فعال شد."
SERVICE_DEACTIVATED_TOAST = "خدمت غیرفعال شد."
GATE_BLOCKED_TOAST = "خدمت فعال نشد. موارد لازم در صفحه آمده است."
NEW_REQUEST_STAFF = "درخواست تازه ثبت شد.\n\nپرونده:\n<code>{code}</code>"
INFO_REQUESTED = (
    "دفتر برای بررسی درخواست شما اطلاعات بیشتری خواسته است.\n"
    "\n"
    "کد پیگیری:\n"
    "<code>{code}</code>\n"
    "\n"
    "پرسش دفتر:\n"
    "{question}\n"
    "\n"
    "برای پاسخ، دکمهٔ «پاسخ دادن» را بزنید."
)
BTN_ANSWER = "پاسخ دادن"
ANSWER_SCREEN = (
    "پاسخ به پرسش دفتر\n"
    "\n"
    "پرسش:\n"
    "{question}\n"
    "\n"
    "پاسخ را در یک پیام بنویسید. اگر مدرکی خواسته شده، فایلش را هم بفرستید (PDF، JPG یا PNG). در پایان «فرستادن پاسخ» را بزنید."
)
ANSWER_CURRENT = "پاسخ فعلی شما:\n{text}"
ANSWER_FILES = "فایل‌های فرستاده‌شده برای این پرسش: {n}"
BTN_SEND_ANSWER = "فرستادن پاسخ"
ANSWER_TEXT_SAVED = "پاسخ ذخیره شد. برای تغییرش، متن تازه بفرستید."
ANSWER_FILE_RECEIVED = "فایل دریافت شد."
ANSWER_EMPTY_TOAST = "اول پاسخ را بنویسید یا فایلی بفرستید."
ANSWER_CLOSED_TOAST = "این پرسش دیگر باز نیست."
ANSWER_SENT = "پاسخ شما برای دفتر فرستاده شد.\n\nکد پیگیری:\n<code>{code}</code>\n\nوضعیت: {status}"
INFO_ANSWERED_STAFF = "مراجع به پرسش دفتر پاسخ داد.\n\nپرونده:\n<code>{code}</code>"
QUOTE_OFFER = (
    "پیشنهاد دفتر برای درخواست شما\n"
    "\n"
    "کد پیگیری:\n"
    "<code>{code}</code>\n"
    "\n"
    "مبلغ: {amount} تومان\n"
    "دامنهٔ کار:\n"
    "{scope}\n"
    "\n"
    "اعتبار پیشنهاد: تا {expires}\n"
    "\n"
    "پذیرفتن این پیشنهاد به معنای امضای قرارداد یا پرداخت نیست. اگر بپذیرید، گام بعد بستن قرارداد جداگانه با وکیل است و پرداخت طبق همان قرارداد و بیرون از این ربات انجام می‌شود."
)
BTN_ACCEPT_QUOTE = "پذیرفتن پیشنهاد"
BTN_DECLINE_QUOTE = "نپذیرفتن پیشنهاد"
BTN_VIEW_QUOTE = "دیدن پیشنهاد"
QUOTE_ACCEPT_CONFIRM = (
    "این پیشنهاد را می‌پذیرید؟\n"
    "\n"
    "گام بعد بستن قرارداد با وکیل است. پرداخت فقط طبق همان قرارداد و بیرون از ربات انجام می‌شود."
)
BTN_CONFIRM_ACCEPT = "بله، می‌پذیرم"
QUOTE_DECLINE_CONFIRM = "این پیشنهاد را نمی‌پذیرید؟\n\nاین کار برگشت ندارد و درخواست بسته می‌شود."
BTN_CONFIRM_DECLINE = "بله، نمی‌پذیرم"
QUOTE_ACCEPTED = (
    "پیشنهاد را پذیرفتید.\n"
    "\n"
    "کد پیگیری:\n"
    "<code>{code}</code>\n"
    "\n"
    "گام بعد بستن قرارداد با وکیل است.\n"
    "{next_step}"
)
AGREEMENT_NEXT_STEP = "روش هماهنگی قرارداد: TODO_OWNER[اینکه دفتر چطور و از چه راهی برای قرارداد با مراجع هماهنگ می‌کند]"
QUOTE_DECLINED = (
    "پیشنهاد را نپذیرفتید و درخواست بسته شد.\n"
    "\n"
    "کد پیگیری:\n"
    "<code>{code}</code>\n"
    "\n"
    "اگر بعداً خواستید، می‌توانید درخواست تازه ثبت کنید."
)
QUOTE_NOT_OPEN_TOAST = "این پیشنهاد دیگر باز نیست."
QUOTE_EXPIRED_NOTICE = (
    "مهلت پیشنهاد دفتر گذشت و دیگر نمی‌توان آن را پذیرفت.\n"
    "\n"
    "کد پیگیری:\n"
    "<code>{code}</code>\n"
    "\n"
    "دفتر ممکن است پیشنهاد تازه‌ای بفرستد."
)
QUOTE_ACCEPTED_STAFF = (
    "مراجع پیشنهاد را پذیرفت. گام بعد قرارداد است.\n\nپرونده:\n<code>{code}</code>"
)
QUOTE_DECLINED_STAFF = "مراجع پیشنهاد را نپذیرفت و درخواست بسته شد.\n\nپرونده:\n<code>{code}</code>"
QUOTE_EXPIRED_STAFF = (
    "مهلت پیشنهاد گذشت و مراجع آن را نپذیرفته بود. می‌توانید پیشنهاد تازه بفرستید.\n"
    "\n"
    "پرونده:\n"
    "<code>{code}</code>"
)
PHONE_ASK = (
    "اگر می‌خواهید دفتر برای این درخواست تلفنی با شما تماس بگیرد، شمارهٔ خود را با دکمهٔ پایین بفرستید.\n"
    "\n"
    "فرستادن شماره اختیاری است. دفتر از آن فقط برای همین درخواست استفاده می‌کند. اگر نفرستید، شماره‌ای از شما ذخیره نمی‌شود."
)
BTN_SHARE_PHONE = "فرستادن شمارهٔ من"
BTN_NO_PHONE = "نه، شماره نمی‌فرستم"
PHONE_SAVED = "شماره ذخیره شد. دفتر فقط برای همین درخواست از آن استفاده می‌کند."
PHONE_DECLINED = "باشد. شماره‌ای ذخیره نشد."
PHONE_NOT_OWN = "فقط شمارهٔ خودتان را با دکمهٔ «فرستادن شمارهٔ من» بفرستید."
REQUEST_REJECTED = (
    "دفتر نمی‌تواند این درخواست را بپذیرد.\n"
    "\n"
    "کد پیگیری:\n"
    "<code>{code}</code>\n"
    "\n"
    "دلیل: {reason}\n"
    "\n"
    "این پاسخ نظر حقوقی دربارهٔ موضوع شما نیست. اگر بخواهید، می‌توانید از وکیل دیگری کمک بگیرید."
)
STATUS_NEEDS_INFORMATION = "منتظر پاسخ شما"
STATUS_AWAITING_CUSTOMER_ACCEPTANCE = "منتظر تصمیم شما دربارهٔ پیشنهاد"
STATUS_AWAITING_AGREEMENT = "پیشنهاد پذیرفته شد؛ منتظر قرارداد"
STATUS_AWAITING_PAYMENT = "منتظر پرداخت طبق قرارداد"
STATUS_IN_PROGRESS = "در حال انجام"
STATUS_DELIVERED = "نتیجه فرستاده شد"
STATUS_CLOSED = "بسته شد"
STATUS_REJECTED = "پذیرفته نشد"
STATUS_CANCELLED = "لغو شد"
STATUS_QUOTE_REJECTED = "پیشنهاد را نپذیرفتید"
STATUS_QUOTE_EXPIRED = "مهلت پیشنهاد گذشت"
STATUS_CANCELLED_BY_OFFICE = "دفتر کار را متوقف کرد"
