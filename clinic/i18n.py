"""Languages: English and Arabic replies. Understands Arabic script and Arabizi (Arabic written with Latin letters)."""

import re

ARABIC = re.compile(r"[؀-ۿ]")
ARABIZI = re.compile(
    r"\b(bade|bdi|badi|bedde|bddi|7ajez|e7jez|a7jez|7ejez|maw3ed|mawe3ed|maw3id|mou3ed|mawa3id|shu|shou|chou|"
    r"kifak|keefak|marhaba|mar7aba|ahlan|shukran|shokran|2addesh|addesh|lazem|tfaddal|sa3a|sa3at|bukra|bokra|"
    r"tlata|talata|tnein|itnein|arba3a|khamis|jem3a|sabet|a7ad|doktor|dktor|jildiyye|jeldiyye|2alb|atfal|"
    r"3andi|wja3|7arara|fatoura|dfa3|se3er|dawem|zyara|ziyara)\b",
    re.I,
)

DAYS_AR = {
    "Monday": "الاثنين",
    "Tuesday": "الثلاثاء",
    "Wednesday": "الأربعاء",
    "Thursday": "الخميس",
    "Friday": "الجمعة",
    "Saturday": "السبت",
    "Sunday": "الأحد",
}
SPECS_AR = {"dermatology": "الجلدية", "cardiology": "القلب", "pediatrics": "الأطفال", "general": "الطب العام"}


def detect(text, default="en"):
    """Arabic script or Arabizi -> 'ar'. Two or more English words -> 'en'. Otherwise keep the conversation's language."""
    if ARABIC.search(text) or ARABIZI.search(text):
        return "ar"
    if len(re.findall(r"[a-zA-Z]{3,}", text)) >= 2:
        return "en"
    return default


def day(d, lang):
    return DAYS_AR.get(d, d) if lang == "ar" else d


def spec(s, lang):
    return SPECS_AR.get(s, s) if lang == "ar" else s.title()


S = {
    "sms_code": (
        "Your clinic verification code is {code}. Do not share it.",
        "رمز التحقق الخاص بك في العيادة هو {code}. لا تشاركه مع أحد.",
    ),
    "verify": (
        "To continue I need to verify it's you. I sent a 4-digit code by SMS to this number. Please type it here.",
        "لأكمل لازم أتأكد من هويتك. أرسلت رمزاً من 4 أرقام برسالة SMS لهالرقم. اكتبه هون من فضلك.",
    ),
    "otp_locked": (
        "Too many wrong codes, so I'm passing you to a team member.",
        "حاولت عدة مرات برمز خاطئ، لذلك عم حوّلك لأحد موظفينا.",
    ),
    "otp_wrong": ("That code is not correct. Please try again.", "الرمز غير صحيح. جرّب مرة ثانية من فضلك."),
    "otp_missing": ("Please type the 4-digit code I sent you by SMS.", "اكتب الرمز المكوّن من 4 أرقام اللي أرسلته لك بالـSMS."),
    "kb_miss": (
        "I don't have that information. You can ask about opening hours, prices, doctors, preparation or our "
        "policies, or I can help you book an appointment.",
        "ما عندي هالمعلومة. فيك تسأل عن ساعات الدوام، الأسعار، الأطباء، التحضير للزيارة أو سياساتنا، أو بساعدك تحجز موعد.",
    ),
    "ask_specialty": (
        "Which specialty do you need? Dermatology, cardiology, pediatrics or general.",
        "أي اختصاص بدك؟ جلدية، قلب، أطفال أو عام.",
    ),
    "ask_day": ("Which day? {spec} is available on {days}.", "أي يوم؟ {spec} متوفر أيام {days}."),
    "no_slots": (
        "No free slots on that day. {spec} is available on {days}. Which day suits you?",
        "ما في مواعيد فاضية هاليوم. {spec} متوفر أيام {days}. أي يوم بيناسبك؟",
    ),
    "offer_slots": (
        "{lead}Free on {day}: {slots}. Which time do you prefer?",
        "{lead}المواعيد الفاضية يوم {day}: {slots}. أي ساعة بتفضّل؟",
    ),
    "slot_taken": ("{t} is not available. ", "الساعة {t} مش متوفرة. "),
    "summary": ("{spec} on {day} at {time}", "{spec} يوم {day} الساعة {time}"),
    "holding": (
        "I'm holding {summary} for you. To confirm it, a ${deposit} deposit is needed (it is deducted from the "
        "visit price). Say 'pay' and I will send you the secure payment link.",
        "حجزتلك مؤقتاً {summary}. لتأكيد الموعد لازم تدفع عربون ${deposit} (بينحسم من سعر الزيارة). "
        "قول 'دفع' وبرسللك رابط الدفع الآمن.",
    ),
    "pay_link": (
        "Here is your secure payment link: {link} . Tell me when you have paid and I will check.",
        "هيدا رابط الدفع الآمن: {link} . خبرني لما تدفع وبتأكد.",
    ),
    "not_paid": (
        "I don't see the payment yet. Your link: {link} . Tell me when you have paid, or say 'cancel' to release the slot.",
        "لسا ما شفت الدفعة. رابطك: {link} . خبرني لما تدفع، أو قول 'إلغاء' لأحرر الموعد.",
    ),
    "confirmed": (
        "Payment received. Your booking {bid} is confirmed: {summary}. See you then!",
        "وصلتني الدفعة. تم تأكيد حجزك {bid}: {summary}. منشوفك!",
    ),
    "released": ("Okay, I released the slot. Anything else I can help with?", "تمام، حرّرت الموعد. في شي تاني بقدر ساعدك فيه؟"),
    "no_invoice": ("You have no open invoices.", "ما عندك فواتير مفتوحة."),
    "invoice": (
        "You have an open invoice {ref} for ${amount}. Pay here: {link} . Tell me when you have paid.",
        "عندك فاتورة مفتوحة {ref} بقيمة ${amount}. ادفع من هون: {link} . خبرني لما تدفع.",
    ),
    "invoice_paid": ("Payment received for {ref}. Thank you!", "وصلتني دفعة {ref}. شكراً إلك!"),
    "invoice_unpaid": ("I don't see the payment yet. Your link: {link}", "لسا ما شفت الدفعة. رابطك: {link}"),
    "my_none": ("You have no upcoming appointments.", "ما عندك مواعيد قادمة."),
    "my_appts": ("Your appointments: {rows}", "مواعيدك: {rows}"),
    "cancel_none": ("I couldn't find an appointment to cancel.", "ما لقيت موعد لألغيه."),
    "cancel_refund": (
        "Your appointment {bid} ({summary}) is cancelled. The deposit will be refunded.",
        "تم إلغاء موعدك {bid} ({summary}). رح يرجعلك العربون.",
    ),
    "cancel_norefund": (
        "Your appointment {bid} ({summary}) is cancelled. It is less than 24 hours before the visit, "
        "so the deposit is not refunded (see our cancellation policy).",
        "تم إلغاء موعدك {bid} ({summary}). باقي أقل من 24 ساعة على الزيارة، لذلك العربون غير قابل للاسترداد (حسب سياسة الإلغاء).",
    ),
    "abandoned": ("No problem, I cancelled the request. Anything else?", "ولا يهمك، ألغيت الطلب. في شي تاني؟"),
    "external_blocked": (
        "I can only share public information about the clinic: hours, prices, doctors, preparation and policies.",
        "فيني بس شارك معلومات عامة عن العيادة: ساعات الدوام، الأسعار، الأطباء، التحضير والسياسات.",
    ),
    "card_warning": (
        "Please don't send card numbers in chat. I will send you a secure payment link instead.",
        "رجاءً لا تبعت أرقام بطاقة بالمحادثة. رح أرسلك رابط دفع آمن بدالها.",
    ),
    "handed_off": (
        "A team member already has your conversation and will reply soon.",
        "أحد موظفينا عنده محادثتك وبيرد عليك قريباً.",
    ),
    "back_to_ai": ("You're back with the assistant. How can I help?", "رجعت مع المساعد الآلي. كيف بقدر ساعدك؟"),
    "h_emergency": (
        "This sounds like an emergency. Please call {num} now. I have alerted a nurse who will contact you right away.",
        "هيدا بيبيّن وضع طارئ. اتصل فوراً على {num}. نبّهت ممرضة رح تتواصل معك حالاً.",
    ),
    "h_medical": (
        "I can't give medical advice, so I passed your question to our medical team.",
        "ما بقدر عطي نصيحة طبية، لذلك حوّلت سؤالك للفريق الطبي.",
    ),
    "h_requested": ("Of course, I'm connecting you with a team member.", "أكيد، عم وصّلك بأحد موظفينا."),
    "h_error": (
        "I'm sorry, I can't continue this conversation myself, so I'm passing it to a team member.",
        "عفواً، ما بقدر كمّل المحادثة لحالي، فعم حوّلها لأحد موظفينا.",
    ),
    "h_stuck": ("I'd like a team member to help you with this.", "بفضّل أحد موظفينا يساعدك بهالموضوع."),
    "tail_open": (
        " They have your whole conversation, so you won't need to repeat anything.",
        " عندن المحادثة كاملة، فما رح تحتاج تعيد شي.",
    ),
    "tail_closed": (
        " Our reception is closed now. Your request is in the morning queue and we will reply first thing.",
        " الاستقبال مسكّر هلق. طلبك بقائمة الصبح وبنرد عليك أول شي.",
    ),
}


def T(key, lang="en", **kw):
    en, ar = S[key]
    return (ar if lang == "ar" else en).format(**kw)
