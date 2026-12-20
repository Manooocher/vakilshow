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

# P1: /start
WELCOME = (
    "سلام. به ربات دفتر وکالت TODO_OWNER[نام دفتر] خوش آمدید.\n"
    "\n"
    "این ربات فایل‌های رایگان آموزشی دفتر را برایتان می‌فرستد.\n"
    "همچنین درخواست بررسی قرارداد ملکی را به وکیل دفتر می‌رساند؛ این بخش هنوز فعال نیست.\n"
    "\n"
    "این ربات نظر حقوقی نمی‌دهد.\n"
    "ثبت درخواست به این معنا نیست که دفتر پرونده را پذیرفته است.\n"
    "\n"
    "یکی از گزینه‌های زیر را انتخاب کنید."
)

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

# P6: legal requests are not open yet
REQUEST_COMING = (
    "درخواست بررسی قرارداد\n"
    "\n"
    "این بخش هنوز فعال نشده است.\n"
    "\n"
    "وقتی فعال شود، می‌توانید قرارداد ملکی را پیش از امضا برای دفتر بفرستید.\n"
    "اول به چند سؤال کوتاه پاسخ می‌دهید.\n"
    "بعد مدارک قرارداد را می‌فرستید.\n"
    "سپس یک کد پیگیری می‌گیرید.\n"
    "اگر وکیل دفتر بتواند درخواست را بپذیرد، هزینه را اعلام می‌کند.\n"
    "\n"
    "اگر برای کارتان مهلت قانونی دارید، منتظر این بخش نمانید: TODO_OWNER[راه تماس مستقیم با دفتر]\n"
    "\n"
    "تا آن زمان، لطفاً مدرکی در این گفتگو نفرستید."
)

# P7: privacy. Facts below describe what slice 1 stores; policy wording belongs to the owner.
PRIVACY = (
    "حریم خصوصی\n"
    "\n"
    "این ربات فعلاً فقط این اطلاعات را نگه می‌دارد:\n"
    "شناسهٔ عددی تلگرام شما،\n"
    "لینک‌هایی که از آن‌ها وارد ربات شدید،\n"
    "زمان اولین و آخرین استفادهٔ شما از ربات،\n"
    "اینکه ربات را بسته‌اید یا نه،\n"
    "فایل‌های رایگانی که گرفته‌اید و زمان آن.\n"
    "\n"
    "نام، شمارهٔ تلفن و متن پیام‌های شما ذخیره نمی‌شود.\n"
    "گزارش‌های فنی ربات شناسهٔ داخلی شما را دارند، اما متن پیام‌ها را نه.\n"
    "\n"
    "مدت نگهداری این اطلاعات: TODO_OWNER\n"
    "راه درخواست حذف اطلاعات: TODO_OWNER\n"
    "\n"
    "پیام‌های این گفتگو در تلگرام و روی گوشی شما هم می‌ماند و پاک‌کردن آن‌ها با خود شماست."
)

# P8, P9: things the bot does not accept yet
UNKNOWN_TEXT = (
    "این ربات فعلاً پیام نوشتاری را نمی‌خواند و آن را ذخیره نکرد.\n\nلطفاً از دکمه‌ها استفاده کنید."
)
NON_TEXT_MESSAGE = (
    "این ربات فعلاً فایل یا عکس نمی‌پذیرد و آنچه فرستادید ذخیره نشد.\n"
    "\n"
    "اگر مدرک شخصی فرستاده‌اید، می‌توانید آن را از همین گفتگو پاک کنید."
)

# P10, P11
EXPIRED_BUTTON_TOAST = "این دکمه قدیمی است."
UNEXPECTED_ERROR = "مشکلی پیش آمد و کار انجام نشد.\n\nلطفاً دوباره امتحان کنید."

# Sample catalogue entries (development only; production refuses to start while they are active)
SAMPLE_1_TITLE = "نمونهٔ آزمایشی ۱ (بدون محتوای حقوقی)"
SAMPLE_2_TITLE = "نمونهٔ آزمایشی ۲ (بدون محتوای حقوقی)"
SAMPLE_DESCRIPTION = "این فایل فقط برای آزمایش ربات است و محتوای حقوقی ندارد."
