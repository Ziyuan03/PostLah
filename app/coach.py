"""Call Coach: a no-audio, no-AI flow for someone who is on a suspicious phone call right now.

Five yes/no questions. The decision is rule-based on purpose: it is instant, free, works offline
and behaves the same way every time, which matters when a person is under pressure.
"""
from . import family

# Order matters: the most decisive questions come first. "hard" = a yes ends the quiz at once.
QUESTIONS = [
    {"id": "money", "hard": True},
    {"id": "codes", "hard": True},
    {"id": "authority", "hard": False},
    {"id": "secrecy", "hard": False},
    {"id": "pressure", "hard": False},
]
IDS = [q["id"] for q in QUESTIONS]

# What relatives are told the caller did, in the senior's language.
FACTS = {
    "en": {"money": "asked to send or transfer money", "codes": "asked for an OTP/TAC, password, IC or card details", "authority": "claims to be police, court, bank, LHDN or customs",
           "secrecy": "said to keep it secret or not to hang up", "pressure": "is rushing or threatening", "_default": "showed strong scam signs", "_join": "; ", "_fmt": "The caller {f}."},
    "ms": {"money": "minta hantar atau pindahkan wang", "codes": "minta kod OTP/TAC, kata laluan, IC atau butiran kad", "authority": "mengaku polis, mahkamah, bank, LHDN atau kastam",
           "secrecy": "suruh rahsiakan atau jangan letak telefon", "pressure": "mendesak atau mengugut", "_default": "menunjukkan tanda penipuan yang kuat", "_join": "; ", "_fmt": "Pemanggil {f}."},
    "zh": {"money": "要求汇款或转账", "codes": "索要验证码、密码、身份证或银行卡资料", "authority": "自称警察、法院、银行、税务局或海关",
           "secrecy": "叫对方保密或不要挂电话", "pressure": "在催促或威胁", "_default": "出现强烈的诈骗迹象", "_join": "；", "_fmt": "对方{f}。"},
}

TEXT = {
    "en": {
        "name": "English",
        "ui": {"title": "Call Coach", "intro": "Is someone on the phone asking you for money or codes? Answer 5 quick questions. Keep the call on hold or on speaker.",
               "start": "📞 I'm on a suspicious call", "yes": "YES", "no": "NO", "progress": "Question {n} of {total}", "back": "← Back",
               "again": "Start over", "reading": "🔊 Read aloud", "lost": "I already sent money or gave a code",
               "tell": "👨‍👩‍👧 Tell my family", "tip": "Real police, courts and banks will never ask you to move money or tell you to keep a secret."},
        "q": {"money": "Is the caller asking you to send or transfer money, or to pay a fee?",
              "codes": "Is the caller asking for an OTP or TAC code, a password, your IC number or card details?",
              "authority": "Does the caller say they are from the police, a court, a bank, LHDN or customs?",
              "secrecy": "Did they tell you to keep it secret, not to tell family, or not to hang up?",
              "pressure": "Are they rushing you or threatening you, for example with arrest or a frozen account?"},
        "result": {
            "red": {"headline": "HANG UP NOW", "sub": "This is very likely a scam.",
                    "steps": ["Hang up the phone. You are allowed to.", "Do NOT send any money. Do NOT give any OTP or TAC.", "Do NOT call back the number they gave you.",
                              "Call your bank using the number on the back of your card.", "Report scams to NSRC: 997."]},
            "amber": {"headline": "Be careful", "sub": "Some warning signs. Do not trust this call yet.",
                      "steps": ["Do not send money or share any code during this call.", "Hang up, then look up the real number yourself and call back.",
                                "Ask a family member before doing anything.", "If it feels wrong, call NSRC: 997."]},
            "green": {"headline": "No obvious warning signs", "sub": "But scammers can change their story.",
                      "steps": ["Never share an OTP or TAC with anyone.", "If they later ask for money, hang up.", "You can always hang up and call back on an official number."]},
        },
        "loss": {"title": "If you already sent money or gave a code, act in the next few minutes",
                 "steps": ["Call your bank NOW (number on the back of your card) and say: “I was scammed, please freeze my account and stop the transfer.”",
                           "Call NSRC: 997 as fast as you can. The first hour matters most.",
                           "Do not send more money to try to “fix” it.", "Write down: the phone number, the account number you paid, the time and the amount.",
                           "Make a police report and keep screenshots and receipts."]},
        "family": {"sent": "Your family was alerted on Telegram.", "recorded": "Alert recorded. No one is linked on Telegram yet.", "none": "Family was not alerted."},
        "speak": {"red": "Hang up now. This is very likely a scam. Do not send money. Do not give any O T P or T A C. Call your bank using the number on your card, or call 997."},
    },
    "ms": {
        "name": "Bahasa Melayu",
        "ui": {"title": "Jurulatih Panggilan", "intro": "Adakah seseorang di telefon meminta wang atau kod daripada anda? Jawab 5 soalan pantas. Biarkan panggilan ditahan atau pada pembesar suara.",
               "start": "📞 Saya dalam panggilan mencurigakan", "yes": "YA", "no": "TIDAK", "progress": "Soalan {n} daripada {total}", "back": "← Kembali",
               "again": "Mula semula", "reading": "🔊 Baca kuat-kuat", "lost": "Saya sudah hantar wang atau beri kod",
               "tell": "👨‍👩‍👧 Beritahu keluarga saya", "tip": "Polis, mahkamah dan bank sebenar tidak akan meminta anda pindah wang atau menyuruh anda berahsia."},
        "q": {"money": "Adakah pemanggil meminta anda hantar atau pindahkan wang, atau bayar sesuatu yuran?",
              "codes": "Adakah pemanggil meminta kod OTP atau TAC, kata laluan, nombor IC atau butiran kad anda?",
              "authority": "Adakah pemanggil mengaku dari polis, mahkamah, bank, LHDN atau kastam?",
              "secrecy": "Adakah mereka suruh anda rahsiakan, jangan beritahu keluarga, atau jangan letak telefon?",
              "pressure": "Adakah mereka mendesak atau mengugut anda, contohnya dengan tangkapan atau akaun dibekukan?"},
        "result": {
            "red": {"headline": "LETAK TELEFON SEKARANG", "sub": "Ini sangat mungkin penipuan.",
                    "steps": ["Letak telefon. Anda berhak berbuat begitu.", "JANGAN hantar wang. JANGAN beri kod OTP atau TAC.", "JANGAN telefon semula nombor yang mereka beri.",
                              "Hubungi bank anda guna nombor di belakang kad anda.", "Laporkan penipuan kepada NSRC: 997."]},
            "amber": {"headline": "Berhati-hati", "sub": "Ada beberapa tanda amaran. Jangan percaya panggilan ini dahulu.",
                      "steps": ["Jangan hantar wang atau kongsi kod semasa panggilan ini.", "Letak telefon, cari nombor sebenar sendiri dan telefon semula.",
                                "Tanya ahli keluarga sebelum buat apa-apa.", "Jika rasa tidak sedap hati, hubungi NSRC: 997."]},
            "green": {"headline": "Tiada tanda amaran jelas", "sub": "Tetapi penipu boleh tukar cerita.",
                      "steps": ["Jangan kongsi OTP atau TAC dengan sesiapa.", "Jika mereka kemudian minta wang, letak telefon.", "Anda boleh letak telefon dan hubungi semula nombor rasmi."]},
        },
        "loss": {"title": "Jika anda sudah hantar wang atau beri kod, bertindak dalam beberapa minit ini",
                 "steps": ["Hubungi bank ANDA SEKARANG (nombor di belakang kad) dan katakan: “Saya ditipu, sila bekukan akaun dan hentikan pemindahan.”",
                           "Hubungi NSRC: 997 secepat mungkin. Jam pertama paling penting.",
                           "Jangan hantar lagi wang untuk “menyelesaikan” masalah.", "Catat: nombor telefon, nombor akaun yang dibayar, masa dan jumlah.",
                           "Buat laporan polis dan simpan tangkap layar serta resit."]},
        "family": {"sent": "Keluarga anda telah diberi amaran melalui Telegram.", "recorded": "Amaran direkodkan. Belum ada sesiapa dipautkan di Telegram.", "none": "Keluarga tidak diberi amaran."},
        "speak": {"red": "Letak telefon sekarang. Ini sangat mungkin penipuan. Jangan hantar wang. Jangan beri kod O T P atau T A C. Hubungi bank anda guna nombor di kad anda, atau hubungi 997."},
    },
    "zh": {
        "name": "中文",
        "ui": {"title": "通话助手", "intro": "有人在电话里向您要钱或要验证码吗？请回答5个简单问题。请保持通话等待或开免提。",
               "start": "📞 我正在接到可疑电话", "yes": "是", "no": "否", "progress": "第 {n} 题，共 {total} 题", "back": "← 返回",
               "again": "重新开始", "reading": "🔊 朗读", "lost": "我已经转账或提供了验证码",
               "tell": "👨‍👩‍👧 通知我的家人", "tip": "真正的警察、法院和银行绝不会要求您转账，也不会叫您保密。"},
        "q": {"money": "对方是否要您汇款、转账或缴费？",
              "codes": "对方是否要您提供验证码(OTP/TAC)、密码、身份证号码或银行卡资料？",
              "authority": "对方是否自称是警察、法院、银行、税务局或海关？",
              "secrecy": "对方是否叫您保密、不要告诉家人，或不要挂电话？",
              "pressure": "对方是否催促或威胁您，例如说要逮捕您或冻结账户？"},
        "result": {
            "red": {"headline": "立刻挂断电话", "sub": "这很可能是诈骗。",
                    "steps": ["挂断电话，您有权这样做。", "不要转账，不要提供任何验证码。", "不要回拨对方给您的号码。",
                              "用银行卡背面的号码联系您的银行。", "向 NSRC 举报：997。"]},
            "amber": {"headline": "请小心", "sub": "有一些可疑迹象，暂时不要相信这通电话。",
                      "steps": ["通话期间不要转账或透露任何验证码。", "挂断后自己查找官方号码再回拨。", "先问问家人再做决定。", "如果觉得不对劲，请致电 NSRC:997。"]},
            "green": {"headline": "暂时没有明显警示", "sub": "但骗子可能会改变说法。",
                      "steps": ["不要向任何人透露验证码。", "如果对方之后要钱，请立刻挂断。", "您随时可以挂断并拨打官方号码核实。"]},
        },
        "loss": {"title": "如果您已转账或透露了验证码，请在几分钟内行动",
                 "steps": ["立刻致电您的银行(银行卡背面的号码),说：“我被骗了，请冻结账户并拦截转账。”",
                           "尽快致电 NSRC:997。最初的一小时最关键。",
                           "不要再转钱去“解决”问题。", "记下：对方电话号码、您转入的账号、时间和金额。",
                           "报警并保留截图和收据。"]},
        "family": {"sent": "已通过 Telegram 通知您的家人。", "recorded": "已记录警报。暂时没有人绑定 Telegram。", "none": "未通知家人。"},
        "speak": {"red": "请立刻挂断电话。这很可能是诈骗。不要转账，不要提供任何验证码。请用银行卡背面的号码联系银行，或拨打 997。"},
    },
}
SPEAK_LANG = {"en": "en", "ms": "ms", "zh": "zh"}


def content(lang: str) -> dict:
    lang = lang if lang in TEXT else "en"
    t = TEXT[lang]
    return {"lang": lang, "ui": t["ui"], "loss": t["loss"], "family": t["family"], "languages": {k: v["name"] for k, v in TEXT.items()},
            "questions": [{"id": q["id"], "hard": q["hard"], "text": t["q"][q["id"]]} for q in QUESTIONS]}


def level_for(answers: dict) -> str:
    yes = [k for k in IDS if answers.get(k) is True]
    if "money" in yes or "codes" in yes or len(yes) >= 2:
        return "red"
    return "amber" if yes else "green"


def assess(answers: dict, lang: str, uid: str | None = None) -> dict:
    lang = lang if lang in TEXT else "en"
    clean = {k: bool(answers.get(k)) for k in IDS if k in answers}
    level = level_for(clean)
    yes = [k for k in IDS if clean.get(k)]
    out = {"level": level, "yes": yes, "lang": lang, **TEXT[lang]["result"][level]}
    out["speak_text"] = TEXT[lang]["speak"]["red"] if level == "red" else None
    out["speak_lang"] = SPEAK_LANG[lang]

    out["family"] = {"alerted": False}
    if level == "red":  # only a red result alerts relatives automatically
        F = FACTS[lang]
        facts = F["_join"].join(F[k] for k in yes) or F["_default"]
        fake = {"result": {"verdict": "scam", "scam_type": "live phone call", "confidence": 1.0, "alert_family": True}}
        out["family"] = family.notify(fake, F["_fmt"].format(f=facts), "call coach", uid=uid, lang=lang)
    return out
