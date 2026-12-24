"""Every text a person sees in the bot. The owner reviews wording here, in one place.

Rules (see CLAUDE.md, conversation design):
- each line starts with a Persian word, so right-to-left text stays readable;
- Persian digits in prose; correct نیم‌فاصله;
- no promise of an outcome, response time, case acceptance or absolute confidentiality;
- TODO_OWNER marks content only the owner can write. Production refuses to start while any remains.

Templates use str.format with named fields. Values are HTML-escaped by the caller.
"""

# Texts that need the owner's legal review before production (BRIEF §28). Each name maps to
# the SHA-256 of the exact text the owner approved, or None until then. Production refuses to
# start while a hash is missing or no longer matches, so any later change to an approved text
# needs a new review. To record an approval, `python -m app.cli check-config` prints the hash.
LEGAL_REVIEW: dict[str, str | None] = {
    "PRIVACY": None,  # TODO_OWNER: legal review not yet confirmed
    "PHONE_ASK": None,  # TODO_OWNER: the phone consent; legal review not yet confirmed
    "DELETE_CONFIRM": None,  # TODO_OWNER: legal review not yet confirmed
}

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
PRIVACY = "حریم خصوصی\n\nاین ربات این اطلاعات را نگه می\u200cدارد:\nشناسهٔ عددی تلگرام شما،\nلینک\u200cهایی که از آن\u200cها وارد ربات شدید،\nزمان اولین و آخرین استفادهٔ شما از ربات،\nاینکه ربات را بسته\u200cاید یا نه،\nفایل\u200cهای رایگانی که گرفته\u200cاید و زمان آن،\nپاسخ\u200cهای فرم درخواست، مدارکی که برای درخواست می\u200cفرستید و نام فایل آن\u200cها،\nاینکه شرایط ثبت درخواست را پذیرفته\u200cاید و زمان آن،\nکد پیگیری و وضعیت درخواست\u200cهایتان،\nپرسش\u200cهای دفتر و پاسخ\u200cهای شما،\nپیشنهاد هزینهٔ دفتر و تصمیم شما دربارهٔ آن،\nشمارهٔ تلفن شما، فقط اگر پس از پذیرفتن پیشنهاد خودتان آن را بفرستید،\nتاریخ قرارداد، زمان ثبت دریافت هزینه و شمارهٔ مرجع آن،\nیادداشت و فایل\u200cهای نتیجه\u200cای که دفتر برایتان می\u200cفرستد،\nپیام\u200cها و فایل\u200cهایی که به پشتیبانی می\u200cفرستید و پاسخ پشتیبانی.\n\nپاسخ\u200cها، شرح، مدارک، نام فایل\u200cها، شمارهٔ تلفن، شمارهٔ مرجع پرداخت، یادداشت نتیجه و پیام\u200cهای پشتیبانی رمزگذاری\u200cشده ذخیره می\u200cشوند.\nنام شما و پیام\u200cهایی که بیرون از فرم، پاسخ به پرسش دفتر و پشتیبانی می\u200cفرستید ذخیره نمی\u200cشود.\nگزارش\u200cهای فنی ربات شناسهٔ داخلی شما را دارند، اما متن پیام\u200cها و نام فایل\u200cها را نه.\n\nدر دفتر، فقط وکیل همان خدمت و مالک دفتر درخواست و مدارک شما را می\u200cبینند. پیام\u200cهای پشتیبانی را مالک و اپراتور می\u200cبینند و وکیل فقط وقتی پیام به او ارجاع شود. هر بار دیدن پرونده یا مدرک ثبت می\u200cشود.\nبرای وقتی که اینترنت یا تلگرام در دسترس نیست، مالک دفتر فهرست رمزگذاری\u200cشده\u200cای از درخواست\u200cهای باز نگه می\u200cدارد: کد پیگیری، وضعیت، تاریخ\u200cها و شمارهٔ تلفن، اگر فرستاده باشید.\n\nمدت نگهداری:\nپیش\u200cنویس رهاشده: {draft}\nمحتوای درخواستِ پایان\u200cیافته: {finished}\nتیکت پشتیبانی بسته: {ticket}\nپس از این مدت، پاسخ\u200cها، مدارک، پیام\u200cها و شمارهٔ تلفن پاک می\u200cشوند؛ کد پیگیری، وضعیت و تاریخ\u200cها در «درخواست\u200cهای من» می\u200cماند.\n\nبا دکمهٔ «حذف اطلاعات من» می\u200cتوانید اطلاعاتتان را خودتان پاک کنید، مگر وقتی کار دفتر روی یکی از درخواست\u200cهایتان شروع شده باشد.\n\nپیام\u200cها و فایل\u200cهای این گفتگو در تلگرام و روی گوشی شما هم می\u200cماند و پاک\u200cکردن آن\u200cها با خود شماست."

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
STAFF_HOME = "پنل کارکنان\nنقش شما: {role}\n\nدر انتظار بررسی: {new}\nمنتظر پاسخ مراجع: {info}\nمنتظر تصمیم مراجع دربارهٔ پیشنهاد: {offer}\nمنتظر قرارداد یا پرداخت: {agreed}\nدر حال انجام یا نتیجه\u200cفرستاده: {work}\nپیام\u200cهایی که به مراجع نرسید: {undelivered}"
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
QUEUE_AGREED = "منتظر قرارداد یا پرداخت ({n})"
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


# Slice 4: agreement, payment, result, close and stop, customer cancel, support, owner notices
# (flows.md, برش ۴)
AGREEMENT_DATE_PROMPT = (
    "ثبت قرارداد\n"
    "\n"
    "قرارداد در چه تاریخی امضا شد؟ یکی از دکمه\u200cها را بزنید یا تاریخ را به شکل ۱۴۰۵/۰۹/۲۹ بفرستید."
)
BTN_TODAY = "امروز"
BTN_YESTERDAY = "دیروز"
AGREEMENT_DATE_INVALID = "این تاریخ پذیرفته نشد. تاریخ را به شکل ۱۴۰۵/۰۹/۲۹ بفرستید؛ نه در آینده و نه پیش از ثبت درخواست."
AGREEMENT_PAYMENT_PROMPT = (
    "ثبت قرارداد\nتاریخ امضا: {date}\n\nطبق قرارداد، پرداخت پیش از شروع کار لازم است؟"
)
BTN_PAYMENT_FIRST = "بله، اول پرداخت"
BTN_NO_PAYMENT_FIRST = "نه، کار شروع می\u200cشود"
AGREEMENT_CONFIRM = (
    "ثبت قرارداد را تأیید می\u200cکنید؟\n"
    "\n"
    "تاریخ امضا: {date}\n"
    "وضعیت بعدی: {status}\n"
    "\n"
    "مراجع از این تغییر باخبر می\u200cشود."
)
BTN_CONFIRM_AGREEMENT = "ثبت قرارداد"
AGREEMENT_DONE_STAFF = "قرارداد ثبت شد."
PAYMENT_REFERENCE_PROMPT = (
    "ثبت دریافت هزینه\n"
    "\n"
    "شمارهٔ مرجع دریافت را بفرستید؛ مثلاً شمارهٔ پیگیری بانکی یا شمارهٔ سند دفتر مالی.\n"
    "فقط وقتی ثبت کنید که دریافت را در حساب یا دفتر مالی دیده\u200cاید. عکس رسید به\u200cتنهایی کافی نیست."
)
PAYMENT_REFERENCE_INVALID = (
    "این شماره پذیرفته نشد. شمارهٔ مرجع باید ۳ تا ۶۴ نویسه باشد. دوباره بفرستید."
)
PAYMENT_CONFIRM = (
    "دریافت هزینه ثبت شود؟\n"
    "\n"
    "شمارهٔ مرجع: {reference}\n"
    "\n"
    "پس از ثبت، وضعیت درخواست «در حال انجام» می\u200cشود و مراجع باخبر می\u200cشود."
)
BTN_CONFIRM_PAYMENT = "ثبت دریافت"
PAYMENT_DONE_STAFF = "دریافت هزینه ثبت شد."
DELIVERY_PROMPT = (
    "فرستادن نتیجه\n"
    "\n"
    "یادداشت نتیجه را بنویسید و فایل\u200cهای نتیجه را بفرستید (PDF، JPEG یا PNG؛ حداکثر ۵ فایل).\n"
    "مراجع همین یادداشت و فایل\u200cها را می\u200cگیرد."
)
DELIVERY_CURRENT = "یادداشت تا اینجا:\n{note}\n\nفایل\u200cهای نتیجه: {files}"
DELIVERY_NOTE_SAVED = "یادداشت ذخیره شد."
DELIVERY_FILE_RECEIVED = "فایل نتیجه دریافت شد."
DELIVERY_FILE_LIMIT = "این فایل ذخیره نشد. نتیجه حداکثر ۵ فایل دارد."
DELIVERY_NOTE_NEEDED_TOAST = "اول یادداشت نتیجه را بنویسید."
BTN_REVIEW_DELIVERY = "مرور و فرستادن"
DELIVERY_CONFIRM = (
    "این نتیجه برای مراجع فرستاده شود؟\n"
    "\n"
    "یادداشت:\n"
    "{note}\n"
    "\n"
    "فایل\u200cها: {files}\n"
    "\n"
    "پس از فرستادن، نتیجه پس گرفته نمی\u200cشود."
)
BTN_SEND_DELIVERY = "فرستادن نتیجه به مراجع"
DELIVERY_DONE_STAFF = "نتیجه برای مراجع فرستاده شد."
CLOSE_CONFIRM = "این پرونده بسته شود؟\n\nپس از بستن، کار دیگری روی آن ثبت نمی\u200cشود. مراجع باخبر می\u200cشود و نتیجه تا پایان مدت نگهداری پرونده برایش در دسترس است."
BTN_CONFIRM_CLOSE = "بله، بستن"
CLOSE_DONE_STAFF = "پرونده بسته شد."
STOP_REASONS_PROMPT = "توقف کار\n\nدلیل را انتخاب کنید. همین دلیل به مراجع گفته می\u200cشود."
STOP_REASON_NO_AGREEMENT = "قرارداد بسته نشد"
STOP_REASON_NO_PAYMENT = "پرداخت طبق قرارداد انجام نشد"
STOP_REASON_CUSTOMER_WITHDREW = "مراجع از ادامهٔ کار انصراف داد"
STOP_REASON_OFFICE_UNABLE = "دفتر نمی\u200cتواند کار را ادامه دهد"
STOP_CONFIRM = (
    "کار روی این پرونده متوقف شود؟\n"
    "\n"
    "دلیل: {reason}\n"
    "\n"
    "این کار برگشت ندارد و مراجع باخبر می\u200cشود."
)
BTN_CONFIRM_STOP = "بله، کار متوقف شود"
STOP_DONE_STAFF = "کار متوقف شد."
BTN_CASE_AGREEMENT = "ثبت قرارداد"
BTN_CASE_PAYMENT = "ثبت دریافت هزینه"
BTN_CASE_DELIVER = "فرستادن نتیجه"
BTN_CASE_CLOSE = "بستن پرونده"
BTN_CASE_STOP = "توقف کار"
CASE_AGREEMENT_SECTION = "قرارداد: امضا در {date}؛ پرداخت پیش از شروع: {payment_first}"
CASE_PAYMENT_SECTION = "دریافت هزینه: ثبت در {date}\nشمارهٔ مرجع:\n<code>{reference}</code>"
CASE_DELIVERY_SECTION = "نتیجه: فرستاده در {date}؛ فایل\u200cها: {files}\nیادداشت نتیجه:\n{note}"
CASE_STOP_REASON = "دلیل توقف کار: {reason}"
CASE_CANCELLED_BY_CUSTOMER = "مراجع درخواست را لغو کرد."
YES = "بله"
NO = "نه"
QUEUE_WORK = "در حال انجام یا نتیجه\u200cفرستاده ({n})"
BTN_CANCEL_SUBMITTED = "لغو درخواست"
CANCEL_REQUEST_CONFIRM = (
    "این درخواست لغو شود؟\n"
    "\n"
    "دفتر دیگر روی آن کاری نمی\u200cکند و این کار برگشت ندارد. اگر پرسش یا پیشنهادی باز است، بسته می\u200cشود."
)
BTN_CONFIRM_CANCEL_REQUEST = "بله، لغو شود"
REQUEST_CANCELLED = "درخواست لغو شد.\n\nکد پیگیری:\n<code>{code}</code>"
CANCEL_NOT_POSSIBLE_TOAST = (
    "این درخواست دیگر از اینجا لغو نمی\u200cشود. برای توقف کار از پشتیبانی پیام بفرستید."
)
REQUEST_CANCELLED_STAFF = "مراجع درخواست را لغو کرد.\n\nکد پیگیری:\n<code>{code}</code>"
AGREEMENT_RECORDED_PAYMENT = (
    "دفتر ثبت کرد که قرارداد امضا شده است.\n"
    "\n"
    "کد پیگیری:\n"
    "<code>{code}</code>\n"
    "\n"
    "گام بعد پرداخت طبق همان قرارداد و بیرون از ربات است. ربات مبلغ یا شمارهٔ حساب نمی\u200cفرستد."
)
AGREEMENT_RECORDED_START = (
    "دفتر ثبت کرد که قرارداد امضا شده و کار شروع شده است.\n\nکد پیگیری:\n<code>{code}</code>"
)
PAYMENT_RECORDED = (
    "دفتر دریافت هزینه را ثبت کرد و کار شروع شده است.\n\nکد پیگیری:\n<code>{code}</code>"
)
RESULT_DELIVERED = (
    "نتیجهٔ درخواست شما آماده است.\n\nکد پیگیری:\n<code>{code}</code>\n\nیادداشت وکیل:\n{note}"
)
BTN_GET_RESULT_FILES = "دریافت فایل\u200cهای نتیجه"
BTN_GET_RESULT = "دریافت نتیجه"
RESULT_AGAIN = (
    "نتیجهٔ درخواست\n"
    "\n"
    "کد پیگیری:\n"
    "<code>{code}</code>\n"
    "\n"
    "یادداشت وکیل:\n"
    "{note}\n"
    "\n"
    "فایل\u200cها: {files}"
)
RESULT_FILE_CAPTION = "فایل نتیجهٔ {n}"
RESULT_FILE_MISSING = "فایل نتیجهٔ {n} فرستاده نشد. برای پیگیری از بخش «پشتیبانی» پیام بفرستید."
REQUEST_CLOSED_NOTICE = "پرونده بسته شد.\n\nکد پیگیری:\n<code>{code}</code>\n\nنتیجه تا پایان مدت نگهداری پرونده از «درخواست\u200cهای من» در دسترس است."
OFFICE_STOPPED = (
    "دفتر کار روی درخواست شما را متوقف کرد.\n"
    "\n"
    "کد پیگیری:\n"
    "<code>{code}</code>\n"
    "\n"
    "دلیل: {reason}\n"
    "\n"
    "برای پرسش دربارهٔ آن از پشتیبانی پیام بفرستید."
)
DETAIL_STOP_REASON = "دلیل توقف کار: {reason}"
STAFF_HOME_SUPPORT = (
    "پنل کارکنان\n"
    "نقش شما: {role}\n"
    "\n"
    "تیکت\u200cهای منتظر پاسخ: {open}\n"
    "تیکت\u200cهایی که مسئولش شما هستید: {mine}"
)
BTN_STAFF_SUPPORT = "پشتیبانی ({n})"
STAFF_SUPPORT = "پشتیبانی\n\nدسته\u200cای را انتخاب کنید."
SUPPORT_QUEUE_OPEN = "منتظر پاسخ ({n})"
SUPPORT_QUEUE_ANSWERED = "پاسخ داده\u200cشده ({n})"
SUPPORT_QUEUE_MINE = "مسئولش من هستم ({n})"
SUPPORT_QUEUE_CLOSED = "بسته\u200cشده\u200cها (۲۰ مورد آخر)"
STAFF_TICKET_LIST = "{title}\n\nتیکتی را انتخاب کنید. حداکثر ۲۰ مورد نشان داده می\u200cشود."
STAFF_TICKET_EMPTY = "{title}\n\nتیکتی در این دسته نیست."
TICKET_BUTTON = "تیکت {code}، {date}"
STAFF_TICKET = "تیکت\n\nکد تیکت:\n<code>{code}</code>\n\nدسته: {category}\n{request}\nوضعیت: {status}\nمسئول: {assignee}\nشروع: {created}"
TICKET_MESSAGE_CUSTOMER = "مراجع، {date}:\n{text}"
TICKET_MESSAGE_STAFF = "پشتیبانی ({role})، {date}:\n{text}"
TICKET_FILES = "فایل\u200cهای پیوست: {n}"
TICKET_NO_ASSIGNEE = "هنوز کسی"
TICKET_ASSIGNEE_YOU = "شما"
TICKET_FILE_CAPTION = (
    "فایل {n} تیکت\n"
    "\n"
    "کد تیکت:\n"
    "<code>{code}</code>\n"
    "\n"
    "این پیام ۲۴ ساعت بعد از این گفتگو پاک می\u200cشود."
)
BTN_TICKET_FILE = "فایل {n}"
BTN_TICKET_REPLY = "پاسخ"
BTN_TICKET_TAKE = "به عهده می\u200cگیرم"
BTN_TICKET_REFER = "ارجاع به وکیل درخواست"
BTN_TICKET_CLOSE = "بستن تیکت"
BTN_TICKET_BACK = "بازگشت به پشتیبانی"
TICKET_ANSWER_PROMPT = (
    "پاسخ به تیکت\n"
    "\n"
    "متن پاسخ را بفرستید. مراجع همین متن را می\u200cبیند.\n"
    "نظر حقوقی دربارهٔ پرونده را در پشتیبانی ندهید؛ اگر پرسش حقوقی است، تیکت را به وکیل درخواست ارجاع دهید."
)
TICKET_ANSWER_CONFIRM = "این پاسخ فرستاده شود؟\n\n{text}"
BTN_SEND_TICKET_ANSWER = "فرستادن پاسخ"
TICKET_ANSWER_SENT = "پاسخ فرستاده شد."
TICKET_TAKEN_TOAST = "مسئول این تیکت شما هستید."
TICKET_REFER_CONFIRM = "این تیکت به وکیل این درخواست ارجاع شود؟\n\nکد پیگیری:\n<code>{code}</code>\n\nوکیل تیکت را می\u200cبیند و مسئول آن می\u200cشود. شما هم همچنان آن را می\u200cبینید."
BTN_CONFIRM_REFER = "بله، ارجاع شود"
TICKET_REFERRED_TOAST = "تیکت ارجاع شد."
TICKET_REFER_IMPOSSIBLE_TOAST = "این تیکت به درخواستی با وکیل فعال وصل نیست."
TICKET_CLOSE_CONFIRM = (
    "این تیکت بسته شود؟\n"
    "\n"
    "مراجع باخبر می\u200cشود. اگر باز هم پرسشی داشته باشد، تیکت تازه می\u200cفرستد."
)
BTN_CONFIRM_TICKET_CLOSE = "بله، بسته شود"
TICKET_CLOSED_TOAST = "تیکت بسته شد."
TICKET_CLOSED_STAFF_TOAST = "این تیکت بسته شده است و پاسخ فرستاده نشد."
TICKET_NEW_STAFF = "تیکت پشتیبانی تازه رسید.\n\nکد تیکت:\n<code>{code}</code>"
TICKET_CUSTOMER_REPLIED_STAFF = "مراجع در تیکت پیام تازه فرستاد.\n\nکد تیکت:\n<code>{code}</code>"
TICKET_REFERRED_STAFF = "یک تیکت پشتیبانی به شما ارجاع شد.\n\nکد تیکت:\n<code>{code}</code>"
BTN_OPEN_TICKET_STAFF = "باز کردن تیکت"
TICKET_STATUS_OPEN = "منتظر پاسخ پشتیبانی"
TICKET_STATUS_ANSWERED = "پاسخ داده شد"
TICKET_STATUS_CLOSED = "بسته شد"
CATEGORY_REQUEST = "دربارهٔ یکی از درخواست\u200cهایم"
CATEGORY_BOT = "مشکل در کار با ربات"
CATEGORY_PRIVACY = "حریم خصوصی و اطلاعات من"
CATEGORY_OTHER = "موضوع دیگر"
BTN_SUPPORT = "پشتیبانی"
SUPPORT_HOME = "پشتیبانی\n\nبرای پرسش دربارهٔ ربات، یکی از درخواست\u200cهایتان یا حریم خصوصی پیام بفرستید. پاسخ\u200cهای پشتیبانی در همین ربات فرستاده می\u200cشوند.\nزمان پاسخ را از پیش نمی\u200cتوانیم بگوییم.\n\nاین بخش برای مشاورهٔ حقوقی نیست."
SUPPORT_HOME_TICKETS = "تیکت\u200cهای شما در زیر آمده است."
SUPPORT_TICKET_BUTTON = "تیکت {code}، {status}"
BTN_NEW_TICKET = "پیام تازه به پشتیبانی"
SUPPORT_CATEGORY_PROMPT = "پیام به پشتیبانی\nمرحلهٔ ۱ از ۳\n\nموضوع پیام چیست؟"
SUPPORT_PICK_REQUEST = "پیام به پشتیبانی\nمرحلهٔ ۱ از ۳\n\nدربارهٔ کدام درخواست است؟"
SUPPORT_REQUEST_BUTTON = "درخواست {code}، {status}"
SUPPORT_NO_REQUESTS_TOAST = "هنوز درخواستی ثبت نکرده\u200cاید. موضوع دیگری را انتخاب کنید."
SUPPORT_MESSAGE_PROMPT = (
    "پیام به پشتیبانی\n"
    "مرحلهٔ ۲ از ۳\n"
    "موضوع: {category}\n"
    "\n"
    "پیامتان را بنویسید. اگر لازم است، تا ۳ فایل (PDF، JPEG یا PNG) هم بفرستید."
)
SUPPORT_DRAFT_CURRENT = "متن تا اینجا:\n{text}\n\nفایل\u200cها: {files}"
SUPPORT_TEXT_SAVED = "متن ذخیره شد."
SUPPORT_FILE_RECEIVED = "فایل دریافت شد."
SUPPORT_FILE_LIMIT = "این فایل ذخیره نشد. هر پیام حداکثر ۳ فایل دارد."
SUPPORT_TEXT_NEEDED_TOAST = "اول متن پیام را بنویسید."
SUPPORT_REVIEW = "پیام به پشتیبانی\nمرحلهٔ ۳ از ۳\n\nموضوع: {category}\n{request}\nفایل\u200cها: {files}\n\nمتن:\n{text}"
BTN_SEND_TICKET = "فرستادن به پشتیبانی"
SUPPORT_SENT = "پیام شما به پشتیبانی رسید.\n\nکد تیکت:\n<code>{code}</code>\n\nپاسخ\u200cهای پشتیبانی در همین ربات فرستاده می\u200cشوند. تیکت را از بخش «پشتیبانی» هم می\u200cبینید."
SUPPORT_TOO_MANY_OPEN = "اکنون ۳ تیکت باز دارید. پیش از تیکت تازه، در یکی از همان تیکت\u200cها پیام بفرستید یا یکی را ببندید."
SUPPORT_TICKET = "تیکت پشتیبانی\n\nکد تیکت:\n<code>{code}</code>\n\nموضوع: {category}\n{request}\nوضعیت: {status}"
TICKET_MESSAGE_YOU = "شما، {date}:\n{text}"
TICKET_MESSAGE_SUPPORT = "پشتیبانی، {date}:\n{text}"
BTN_TICKET_ADD = "فرستادن پیام در این تیکت"
BTN_TICKET_CLOSE_MINE = "بستن تیکت"
SUPPORT_REPLY_PROMPT = "پیام تازه در تیکت\n\nمتن را بنویسید. اگر لازم است، تا ۳ فایل هم بفرستید."
SUPPORT_REPLY_SENT = "پیام شما در تیکت ثبت شد.\n\nکد تیکت:\n<code>{code}</code>"
SUPPORT_TICKET_FULL = "این تیکت به سقف ۳۰ پیام رسیده است. برای ادامه، یک تیکت تازه بفرستید."
SUPPORT_TICKET_CLOSED_TOAST = "این تیکت بسته شده است. پیام تازه را در تیکت تازه بفرستید."
SUPPORT_NOT_FOUND_TOAST = "این تیکت پیدا نشد."
SUPPORT_CLOSE_CONFIRM = (
    "این تیکت بسته شود؟\n\nاگر باز هم پرسشی داشته باشید، تیکت تازه می\u200cفرستید."
)
SUPPORT_CLOSED_BY_YOU = "تیکت بسته شد.\n\nکد تیکت:\n<code>{code}</code>"
SUPPORT_REPLY_NOTICE = "پاسخ پشتیبانی رسید.\n\nکد تیکت:\n<code>{code}</code>\n\n{text}"
BTN_OPEN_TICKET = "دیدن تیکت"
SUPPORT_CLOSED_NOTICE = (
    "پشتیبانی این تیکت را بست.\n"
    "\n"
    "کد تیکت:\n"
    "<code>{code}</code>\n"
    "\n"
    "اگر باز هم پرسشی دارید، تیکت تازه بفرستید."
)
LICENCE_EXPIRING_OWNER = (
    "پایان اعتبار پروانهٔ یک وکیل نزدیک است.\n"
    "\n"
    "وکیل: {name}\n"
    "پایان اعتبار: {date}\n"
    "روزهای باقی\u200cمانده: {days}\n"
    "\n"
    "پس از این تاریخ، خدمت\u200cهای این وکیل درخواست تازه نمی\u200cگیرند و پیشنهاد هزینه ثبت نمی\u200cشود. برای تمدید، پروانهٔ تازه را با فرمان add-licence ثبت و در پنل تأیید کنید."
)
BOT_WAS_DOWN_OWNER = (
    "ربات مدتی خاموش بود و دوباره کار می\u200cکند.\n"
    "\n"
    "آخرین نشانهٔ کار: {since}\n"
    "شروع دوباره: {until}"
)
BOT_UPDATES_MAYBE_LOST = "تلگرام پیام\u200cهای رسیده را حداکثر ۲۴ ساعت نگه می\u200cدارد؛ ممکن است پیام\u200cهایی از این مدت به ربات نرسیده باشد."
PHONE_ALREADY_SAVED = "شمارهٔ شما برای این درخواست از قبل ثبت شده بود و تغییری نکرد."
PHONE_NOT_ASKED = "اکنون پرسشی دربارهٔ شمارهٔ تلفن باز نیست و شماره\u200cای ذخیره نشد."
QUOTE_STATUS_WITHDRAWN = "با لغو درخواست بسته شد"
TICKET_REQUEST_LINE = "درخواست مرتبط:\n<code>{code}</code>"
TICKET_NO_REQUEST_LINE = "درخواست مرتبط: ندارد"
TICKET_NOT_FOUND_STAFF_TOAST = "این تیکت پیدا نشد یا در دسترس شما نیست."
SUPPORT_SENT_NOTE = "پیام به پشتیبانی فرستاده شد. کد تیکت در پیام بعد آمده است."
REQUEST_CANCELLED_NOTE = "درخواست لغو شد. کد پیگیری در پیام بعد آمده است."
RETENTION_DAYS = "{n} روز"
RETENTION_UNSET = "هنوز تعیین نشده است"
BTN_DELETE_MY_DATA = "حذف اطلاعات من"
BTN_CONFIRM_DELETE = "بله، اطلاعاتم حذف شود"
DELETE_CONFIRM = "حذف اطلاعات شما\n\nبا تأیید، این\u200cها پاک می\u200cشوند:\nپیش\u200cنویس\u200cها، پاسخ\u200cهای فرم، شرح و مدارک درخواست\u200cها،\nپرسش\u200cهای دفتر و پاسخ\u200cهای شما،\nشمارهٔ تلفن شما،\nیادداشت و فایل\u200cهای نتیجه،\nپیام\u200cها و فایل\u200cهای پشتیبانی،\nفهرست فایل\u200cهای رایگانی که گرفته\u200cاید، لینک ورود و رضایت\u200cهای شما،\nو شناسهٔ تلگرام شما.\n{pending}\nاین\u200cها می\u200cماند، بی\u200cآنکه به شما وصل باشد:\nکد پیگیری، وضعیت و تاریخ\u200cهای هر درخواست، مبلغ پیشنهاد و تاریخ قرارداد و پرداخت، برای حساب\u200cهای دفتر،\nگزارش اینکه کدام کارمند کی پرونده یا مدرکی را دید، بدون محتوای آن.\n\nاگر از سرور نسخهٔ پشتیبان گرفته شده باشد، اطلاعات شما در آن تا پایان مدت نگهداری همان نسخه می\u200cماند.\nمدیر دفتر برای روزهای قطعی، فهرستی رمزگذاری\u200cشده از درخواست\u200cهای باز نگه می\u200cدارد. کد و وضعیت درخواست شما در آن می\u200cماند تا فهرست بعدی جای آن را بگیرد.\nپیام\u200cها و فایل\u200cهای این گفتگو در تلگرام و روی گوشی شما می\u200cماند و پاک\u200cکردن آن\u200cها با خود شماست.\n\nاین کار برگشت\u200cپذیر نیست."
DELETE_CONFIRM_PENDING = "\n{n} درخواست شما هنوز در بررسی دفتر است. با حذف، این درخواست\u200cها لغو می\u200cشوند و دفتر باخبر می\u200cشود."
DELETE_BLOCKED = "حذف اطلاعات شما الان ممکن نیست.\n\nکار دفتر روی این درخواست\u200cها شروع شده است:\n{codes}\n\nدفتر تا پایان یا توقف این کار به این اطلاعات نیاز دارد. اگر می\u200cخواهید کار متوقف شود، از بخش «پشتیبانی» پیام بفرستید. پس از بسته\u200cشدن یا توقف کار، می\u200cتوانید اطلاعاتتان را حذف کنید."
DELETE_STAFF_REFUSED = "این حساب جزو کارکنان فعال دفتر است و از این راه حذف نمی\u200cشود.\n\nاگر دسترسی کارکنان این حساب برداشته شود، این راه باز می\u200cشود."
DELETE_DONE = "اطلاعات شما حذف شد.\n{cancelled}\nپیام\u200cها و فایل\u200cهای این گفتگو در تلگرام و روی گوشی شما می\u200cماند و پاک\u200cکردن آن\u200cها با خود شماست.\nاگر دوباره از ربات استفاده کنید، شناسهٔ تلگرام شما دوباره ثبت می\u200cشود و همه\u200cچیز از نو شروع می\u200cشود."
DELETE_DONE_CANCELLED = "\n{n} درخواستِ در بررسی لغو شد."
DELETE_DONE_NOTE = "اطلاعات شما حذف شد. توضیح در پیام بعد آمده است."
DELETE_NOTHING_TOAST = "اطلاعاتی از شما برای حذف نمانده است."
DELETE_CHANGED_TOAST = "درخواست\u200cهای شما در این فاصله تغییر کرده است. لطفاً دوباره نگاه کنید."
DETAIL_ERASED = (
    "محتوای این درخواست طبق مدت نگهداری پاک شده است. کد پیگیری، وضعیت و تاریخ\u200cها مانده است."
)
RESULT_ERASED_TOAST = "نتیجهٔ این درخواست طبق مدت نگهداری پاک شده است."
TICKET_ERASED = "پیام\u200cها و فایل\u200cهای این تیکت طبق مدت نگهداری پاک شده است."
CASE_ERASED = "محتوای این پرونده پاک شده است، طبق مدت نگهداری یا به درخواست خود مراجع. کد پیگیری، وضعیت و تاریخ\u200cها مانده است."
BTN_STAFF_PRIVACY = "حریم خصوصی و نگهداری"
PRIVACY_PANEL = "حریم خصوصی و نگهداری\n\nمدت نگهداری:\nپیش\u200cنویس رهاشده: {draft}\nمحتوای درخواستِ پایان\u200cیافته: {finished}\nتیکت بسته: {ticket}\n\nآخرین پاک\u200cسازی خودکار: {last_run}\nپاک\u200cشده تا امروز: {drafts} پیش\u200cنویس، {requests} درخواست، {tickets} تیکت، {files} فایل بی\u200cصاحب\nحذف به درخواست خود اشخاص: {people}\n\nنسخهٔ آفلاین: {offline}"
PRIVACY_PANEL_NEVER = "هنوز اجرا نشده است"
OFFLINE_STATE_UNSET = "رمز آن تعیین نشده است (<code>OFFLINE_COPY_PASSWORD</code>)"
OFFLINE_STATE_NEVER = "هنوز فرستاده نشده است"
OFFLINE_STATE_LAST = "آخرین نسخه {date}، {n} درخواست"
BTN_ACCESS_LOG = "گزارش دسترسی"
BTN_OFFLINE_COPY = "فرستادن نسخهٔ آفلاین"
BTN_CASE_ACCESS = "دسترسی\u200cها به این پرونده"
ACCESS_LOG = "گزارش دسترسی\nآخرین ۲۰ مورد\n\n{entries}"
CASE_ACCESS_LOG = "دسترسی\u200cها به این پرونده\n\nکد پیگیری:\n<code>{code}</code>\n\n{entries}"
ACCESS_EMPTY = "هنوز دسترسی\u200cای ثبت نشده است."
ACCESS_ENTRY = "{who}، {date}: {what}"
ACCESS_ENTRY_CODE = "{who}، {date}: {what}\n<code>{code}</code>"
ACCESS_WHO = "{role} {n}"
ACCESS_WHO_BOT = "ربات"
ACCESS_WHO_SERVER = "فرمان سرور"
ACCESS_WHAT_CASE = "دیدن پرونده"
ACCESS_WHAT_CASE_DENIED = "تلاش برای دیدن پرونده\u200cای بیرون از دسترسی"
ACCESS_WHAT_DOCUMENT = "دیدن مدرک"
ACCESS_WHAT_DOCUMENT_DENIED = "تلاش برای دیدن مدرکی بیرون از دسترسی"
ACCESS_WHAT_DOCUMENT_FAILED = "دیدن مدرک، ولی فایل فرستاده نشد"
ACCESS_WHAT_TICKET = "دیدن تیکت"
ACCESS_WHAT_TICKET_FILE = "دیدن فایل تیکت"
ACCESS_WHAT_OFFLINE = "ساختن نسخهٔ آفلاین ({n} درخواست)"
OFFLINE_COPY_SENT_TOAST = "نسخهٔ آفلاین در پیام بعد آمد."
OFFLINE_COPY_UNSET_TOAST = "رمز نسخهٔ آفلاین در تنظیمات سرور تعیین نشده است."
OFFLINE_COPY_FAILED_TOAST = "فرستادن نسخهٔ آفلاین ممکن نشد. کمی بعد دوباره امتحان کنید."
OFFLINE_COPY_CAPTION = "نسخهٔ آفلاین درخواست\u200cهای باز\nساخته\u200cشده: {date}\nتعداد: {n}\n\nبرای وقتی که اینترنت یا تلگرام در دسترس نیست. فایل را روی رایانه یا گوشی خود ذخیره کنید، با مرورگر باز کنید و رمز نسخهٔ آفلاین را بزنید. هر نسخهٔ تازه جای نسخهٔ قبلی را می\u200cگیرد؛ نسخه\u200cهای قدیمی را پاک کنید."
OFFLINE_COPY_AUTO_NOTE = (
    "\nاین نسخه خودکار فرستاده شد، چون فهرست درخواست\u200cهای باز تغییر کرده است."
)
OFFLINE_HTML_TITLE = "درخواست\u200cهای باز"
OFFLINE_HTML_PROMPT = "رمز نسخهٔ آفلاین را بنویسید."
OFFLINE_HTML_OPEN = "باز کردن"
OFFLINE_HTML_WRONG = "رمز درست نیست یا فایل آسیب دیده است."
OFFLINE_HTML_NO_CRYPTO = "این مرورگر نمی\u200cتواند فایل را باز کند. فایل را با Chrome، Firefox یا Edge روی رایانه باز کنید."
OFFLINE_HTML_GENERATED = "ساخته\u200cشده: {date}"
OFFLINE_HTML_EMPTY = "درخواست بازی نیست."
OFFLINE_COL_CODE = "کد پیگیری"
OFFLINE_COL_SERVICE = "خدمت"
OFFLINE_COL_STATUS = "وضعیت"
OFFLINE_COL_SUBMITTED = "ثبت"
OFFLINE_COL_CHANGED = "آخرین تغییر"
OFFLINE_COL_LAWYER = "وکیل"
OFFLINE_COL_PHONE = "تلفن مراجع"
STAFF_CASE_ERASED = "پرونده:\n<code>{code}</code>\n\nوضعیت: {status}\nخدمت: {service}\nزمان ثبت: {submitted}\n\n{erased}"
ACCESS_WHAT_TICKET_DENIED = "تلاش برای دیدن تیکتی بیرون از دسترسی"
BTN_STAFF_BACKUP = "پشتیبان\u200cگیری"
BACKUP_PANEL = "پشتیبان\u200cگیری\n\nآخرین پشتیبان موفق: {last}\nآخرین تلاش ناموفق: {failed}\nآخرین آزمون بازیابی: {restore}\nمدت نگهداری پشتیبان\u200cها روی سرور: {keep}\n\nفایل\u200cهای پشتیبان رمزگذاری\u200cشده\u200cاند و روی همین سرور ساخته می\u200cشوند. اگر سرور از دست برود، آن\u200cها هم از دست می\u200cروند؛ نسخه\u200cای از هر پشتیبان را بیرون از سرور نگه دارید.\nراهنما:\n<code>docs/runbooks/backup-restore.md</code>"
BACKUP_LAST = "{date}، {size}، {records} ردیف و {files} فایل"
BACKUP_NEVER = "هنوز ساخته نشده است"
BACKUP_UNCONFIGURED = "کلید پشتیبان\u200cگیری تعیین نشده است (<code>BACKUP_PUBLIC_KEY</code>)"
BACKUP_FAILED_NONE = "ندارد"
BACKUP_FAILED_AT = "{date}، {reason}"
BACKUP_REASON_KEY = "کلید پشتیبان\u200cگیری تعیین نشده یا نادرست است"
BACKUP_REASON_DUMP = "خواندن پایگاه داده ممکن نشد"
BACKUP_REASON_FILES = "خواندن مدارک یا فایل\u200cها ممکن نشد"
BACKUP_REASON_SPACE = "جای خالی دیسک سرور کافی نبود"
BACKUP_REASON_OTHER = "خطای دیگری رخ داد؛ گزارش سرور را ببینید"
RESTORE_NEVER = "هنوز آزموده نشده است"
RESTORE_OK = "{date}، روی پشتیبان {backup}: درست بود"
RESTORE_FAILED = "{date}، روی پشتیبان {backup}: ناموفق بود"
BACKUP_FAILED_NOTICE = "پشتیبان\u200cگیری ناموفق بود.\n\nزمان: {date}\nعلت: {reason}\n\nآخرین پشتیبان موفق: {last}\n\nراهنمای رفع مشکل:\n<code>docs/runbooks/backup-restore.md</code>"
BACKUP_STALE_NOTICE = "بیش از {hours} ساعت است که پشتیبان موفقی ساخته نشده است.\n\nآخرین پشتیبان موفق: {last}\n\nبررسی کنید که پشتیبان\u200cگیری زمان\u200cبندی\u200cشده روی سرور اجرا می\u200cشود.\nراهنما:\n<code>docs/runbooks/backup-restore.md</code>"
RATE_LIMITED = "پیام\u200cها یا کلیک\u200cهای شما پشت سر هم رسیده است.\n\nلطفاً یک دقیقه صبر کنید و بعد دوباره امتحان کنید. آنچه در این فاصله بفرستید خوانده نمی\u200cشود."
RATE_LIMITED_TOAST = "لطفاً یک دقیقه صبر کنید و دوباره امتحان کنید."
DOC_ACTIVE_PDF = "این فایل ذخیره نشد، چون این PDF بخش اجرایی دارد (مثل اسکریپت یا فایل پیوست\u200cشده) و برای امنیت پذیرفته نمی\u200cشود.\n\nلطفاً فایل را با گزینهٔ «چاپ به PDF» یا «ذخیره به\u200cصورت PDF» دوباره بسازید و بفرستید، یا از صفحه\u200cها عکس بگیرید."
