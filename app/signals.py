"""Rule-based evidence extraction. Fast, free, works offline.

These signals are given to the LLM as evidence, and also drive a fallback
verdict if the model call fails.
"""
import re
from difflib import SequenceMatcher
from urllib.parse import urlparse

URL_RE = re.compile(r"(?:https?://|www\.)[^\s<>\"']+|\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|my|me|net|xyz|top|club|info|cc|link|online|site|click|vip)(?:/[^\s]*)?", re.I)
PHONE_RE = re.compile(r"(?:\+?60|0)1\d[-\s]?\d{3,4}[-\s]?\d{3,4}\b")
ACCOUNT_RE = re.compile(r"\b\d{10,16}\b")

SHORTENERS = {"bit.ly", "tinyurl.com", "t.ly", "s.id", "cutt.ly", "rb.gy", "is.gd", "shorturl.at", "wa.me"}
SUSPICIOUS_TLDS = {"xyz", "top", "club", "info", "cc", "link", "online", "site", "click", "vip"}

# Real domains. Lookalikes of these are a strong phishing signal.
OFFICIAL = {
    "maybank": ["maybank2u.com.my", "maybank.com.my", "maybank.com"],
    "cimb": ["cimbclicks.com.my", "cimb.com.my", "cimb.com"],
    "publicbank": ["pbebank.com", "publicbank.com.my"],
    "rhb": ["rhbgroup.com", "rhbnow.com.my"],
    "hongleong": ["hlb.com.my", "hongleongconnect.my"],
    "bsn": ["mybsn.com.my"],
    "touchngo": ["touchngo.com.my", "tngdigital.com.my"],
    "poslaju": ["pos.com.my", "poslaju.com.my"],
    "jpj": ["jpj.gov.my", "mytax.hasil.gov.my"],
    "lhdn": ["hasil.gov.my"],
    "pdrm": ["rmp.gov.my"],
    "grab": ["grab.com"],
    "shopee": ["shopee.com.my", "shopee.com"],
}

# (label, regex) across English, Malay, Chinese. Labels feed the LLM and the UI.
CUES = [
    ("urgency", r"\b(urgent|immediately|within \d+ (?:hour|minute|min|jam)s?|segera|sekarang juga|last chance|expires?|final notice|limited (?:slots?|seats?|time)|tempat terhad)\b|名额有限|名額有限|立即|立刻|马上|馬上|紧急|緊急|尽快|盡快|限时|限時|\d+\s*小[时時]内?|\d+\s*(?:分钟|分鐘)内|有效[时時]间内?|过期|過期|逾期"),
    ("secrecy", r"don'?t tell|do not tell|keep (?:this )?(?:a )?secret|jangan (?:beritahu|cakap)|rahsia|confidential|不要告诉|保密"),
    ("otp_request", r"\b(otp|tac|tac code|one[- ]time (?:password|pin)|kod tac|pin)\b|验证码|密码"),
    ("safe_account", r"safe account|akaun selamat|akaun sementara|holding account|安全账户|安全帐户|transfer .{0,30}(?:for )?(?:investigation|verification|siasatan)"),
    ("authority_threat", r"\b(police|polis|pdrm|court|mahkamah|bank negara|bnm|lhdn|inland revenue|customs|kastam|immigration|imigresen|money laundering|pengubahan wang haram|arrest|waran|warrant|tangkap)\b|警察|法院|洗钱|逮捕|税务局"),
    ("parcel", r"\b(parcel|pos laju|poslaju|dhl|j&t|courier|kastam|customs fee|delivery fee|redeliver)\b|包裹|快递"),
    ("prize_or_loan", r"\b(congratulations|you have won|winner|hadiah|pre-?approved loan|tax refund|bayaran balik cukai|pinjaman segera|loan approved|tahniah)\b|中奖|恭喜|退税|退稅|贷款|貸款|放款|获批|獲批|无抵押|無抵押|免担保|免擔保"),
    ("investment", r"\b(guaranteed (?:\d+%? ?)?(?:return|profit|income)s?|pulangan|profit|crypto|forex|dividen|investment group|signal group|vip (?:signal|group)|daily income|min(?:imum)? deposit|\d+% (?:daily|weekly|monthly|sehari|seminggu|sebulan))\b|保证回报|保證回報|投资|投資|稳赚|穩賺|日赚|日賺|高回报|高回報"),
    ("job_task", r"\b(part[- ]?time|work from home|kerja sambilan|task|commission|like and subscribe|per day rm)\b|兼职|刷单"),
    ("family_impersonation", r"\b(mak|ma|papa|pa|bro|sis)\b.{0,40}\b(new number|nombor baru|changed (?:my )?number|lost (?:my )?phone|phone rosak)\b|换了号码|新号码"),
    ("account_threat", r"(?:account|akaun|card|kad).{0,40}(?:frozen|freeze|suspended|suspend|blocked|locked|terminated|disekat|dibekukan|dibekukan|ditutup|digantung)|(?:frozen|suspended|blocked|locked).{0,30}(?:account|akaun)|账户.{0,12}(?:冻结|冻結|封锁|封鎖|停用|暂停|暫停|锁定|鎖定|注销|註銷|关闭|關閉)|帐户.{0,12}(?:冻结|封锁|停用|暂停|锁定)|帳戶.{0,12}(?:凍結|封鎖|停用|暫停|鎖定)|(?:冻结|冻結|凍結|封锁|封鎖).{0,6}(?:账户|帐户|帳戶|账号|银行卡|銀行卡)|(?:银行卡|銀行卡|信用卡).{0,10}(?:冻结|冻結|凍結|停用|暂停|暫停|异常|異常)|(?:账户|帐户|帳戶|账号|帳號).{0,15}(?:异常|異常|风险|風險|违规|違規)|异常状态|異常狀態|启动安全措施|啟動安全措施|\b(?:unusual|suspicious) (?:activity|login|sign-?in)\b|aktiviti luar biasa"),
    ("click_link", r"\b(?:click|tap|klik|tekan)\b.{0,30}\b(?:link|url|pautan|here|di sini)\b|\b(?:open|buka)\b.{0,20}\b(?:link|pautan)\b|(?:点击|點擊|点按|點按|打开|打開|访问|訪問|登录|登錄|登入).{0,12}(?:链接|連結|鏈接|网址|網址|网站|網站|以下|下方)|(?:链接|連結|鏈接|网址|網址).{0,10}(?:验证|驗證|核实|核實|更新|登录|登入)"),
    ("verify_identity", r"\b(?:verify|confirm|update|validate)\b.{0,25}\b(?:identity|account|details|information|password|card)\b|\b(?:sahkan|kemaskini|semak)\b.{0,25}\b(?:identiti|akaun|maklumat|butiran|kata laluan)\b|(?:验证|驗證|核实|核實|确认|確認|更新|核对|核對).{0,8}(?:您的|你的)?(?:身份|账户|帐户|帳戶|账号|资料|資料|信息|密码|密碼|银行卡|銀行卡)|(?:安全|官方|实名|實名|身份)(?:验证|驗證|认证|認證)"),
    ("money_exchange", r"\b(?:money ?changer|currency exchange|exchange rate|forex exchange|tukar(?:an)? (?:wang|mata wang)|usdt|buy u|sell u)\b|换汇|換匯|汇率|匯率|兑换外币|兌換外幣|外币兑换|代换|收u|出u|换u|換u|地下钱庄"),
    ("fake_system_alert", r"language (?:installation )?pack|installation pack|external (?:language|plugin|software)|virus (?:detected|found)|(?:phone|device) (?:is|has been) (?:infected|hacked)|system (?:error|warning)|storage (?:is )?(?:almost )?full|telefon anda (?:dijangkiti|digodam)|系统检测|系統檢測|手机中毒|手機中毒|检测到病毒|檢測到病毒|安装包|安裝包"),
    ("unsolicited_offer", r"\b(?:pm me|dm me|dm now|pm now|contact me|whatsapp me|hubungi saya|pm saya)\b|有需要的?(?:找我|联系|聯繫|私聊|私信)|欢迎咨询|歡迎諮詢|私聊我|加我"),
    ("advance_fee", r"\b(?:processing|admin|insurance|stamp duty|release|unlock|activation) fee|(?:pay|bayar) .{0,20}(?:first|dahulu|dulu) |yuran (?:pemprosesan|guaman|duti setem|insurans)|deposit (?:first|dulu)|手续费|手續費|保证金|保證金|解冻费|解凍費|先(?:支付|付款|付|缴|繳|转|轉)|预付|預付|激活费|激活費"),
    ("payment_request", r"\b(transfer|pindah|bayar|pay now|send money|topup|top up|gift card|crypto wallet|usdt)\b|转账|汇款|支付|付款|轉帳|匯款"),
]
CUE_RES = [(label, re.compile(rx, re.I)) for label, rx in CUES]
DELIVERY_RE = re.compile(r"(?:tac|otp|code|kod|pin|验证码|驗證碼)[^\n]{0,60}?(?:\bis\b|ialah|adalah|:|为|為|是)\s*\d{4,8}\b", re.I)

# How much each cue contributes to the fallback risk score (0-100 scale, capped).
CUE_WEIGHT = {
    "otp_request": 30, "safe_account": 40, "secrecy": 20, "authority_threat": 20,
    "urgency": 12, "parcel": 10, "prize_or_loan": 15, "investment": 30,
    "job_task": 30, "account_threat": 25, "click_link": 15, "verify_identity": 15, "family_impersonation": 25, "payment_request": 15,
    "money_exchange": 30, "advance_fee": 40, "fake_system_alert": 40, "unsolicited_offer": 10,
}


def _domain(url: str) -> str:
    if not re.match(r"^https?://", url, re.I):
        url = "http://" + url
    return (urlparse(url).hostname or "").lower().removeprefix("www.")


def _brand_lookalike(domain: str):
    """Return (brand, reason) if a domain imitates a known brand but isn't official."""
    for brand, official in OFFICIAL.items():
        if any(domain == o or domain.endswith("." + o) for o in official):
            return None
        label_text = domain.replace("-", "").replace(".", "")
        if brand in label_text:
            return brand, f"contains '{brand}' but is not an official {brand} domain"
        for o in official:
            core = o.split(".")[0]
            first = domain.split(".")[0].replace("-", "")
            if len(core) >= 5 and SequenceMatcher(None, first, core).ratio() >= 0.82:
                return brand, f"looks like {o}"
    return None


def analyze_url(url: str) -> dict:
    d = _domain(url)
    flags = []
    tld = d.rsplit(".", 1)[-1] if "." in d else ""
    if d in SHORTENERS:
        flags.append("link shortener hides the real destination")
    if tld in SUSPICIOUS_TLDS:
        flags.append(f"unusual domain ending .{tld}")
    if re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", d):
        flags.append("raw IP address instead of a domain")
    look = _brand_lookalike(d)
    if look:
        flags.append(look[1])
    if d.count("-") >= 2:
        flags.append("many hyphens in domain")
    return {"url": url, "domain": d, "flags": flags}


def extract(text: str) -> dict:
    text = text or ""
    urls = []
    for m in URL_RE.finditer(text):
        u = m.group(0).rstrip(".,);]")
        if u not in urls:
            urls.append(u)
    phones = list(dict.fromkeys(m.group(0) for m in PHONE_RE.finditer(text)))
    phone_spans = [m.span() for m in PHONE_RE.finditer(text)]
    accounts = []
    for m in ACCOUNT_RE.finditer(text):
        if not any(s <= m.start() < e for s, e in phone_spans):
            accounts.append(m.group(0))
    # Warnings like "never share your TAC" are not OTP requests, so drop those sentences first.
    warn = re.compile(r"\b(?:never|do not|don'?t|jangan|tidak akan)\s+(?:\w+\s+){0,3}?(?:share|disclose|reveal|kongsi)\b(?:\s+\w+){0,6}", re.I)
    warn_zh = re.compile(r"(?:请勿|請勿|不要|切勿|千万不要|千萬不要|不可|不得|绝不会|絕不會)[^。！？!?\n]{0,6}(?:透露|泄露|泄漏|洩露|分享|提供|告诉|告訴|给|給)[^。！？!?\n]{0,8}(?:验证码|驗證碼|密码|密碼|OTP|TAC|短信码|密令)")
    warn_ask = re.compile(r"\b(?:will|would|do|does)?\s*(?:never|not ever)\s+(?:ever\s+)?(?:ask|asks|request|call you|contact you)\b[^.!?\n]{0,90}|\b(?:tidak akan|takkan|tak akan)\s+(?:pernah\s+)?(?:meminta|minta|menghubungi|telefon)\b[^.!?\n]{0,90}", re.I)
    warn_ask_zh = re.compile(r"(?:绝不会|絕不會|永远不会|永遠不會|不会|不會)(?:主动)?(?:要求|叫您|叫你|让您|讓您|致电|致電|打电话|打電話)[^。！？!?\n]{0,40}")
    cue_text = warn_ask_zh.sub(" ", warn_ask.sub(" ", warn_zh.sub(" ", warn.sub(" ", text))))
    cues = [label for label, rx in CUE_RES if rx.search(cue_text)]
    # An automatic message that just delivers a code ("Your TAC ... is 482913") is normal, not a request.
    if DELIVERY_RE.search(text) and not urls:
        cues = [c for c in cues if c not in ("otp_request", "payment_request")]
    link_info = [analyze_url(u) for u in urls]
    return {
        "urls": link_info,
        "phones": phones,
        "accounts": list(dict.fromkeys(accounts)),
        "cues": cues,
    }


def risk_score(signals: dict) -> int:
    score = sum(CUE_WEIGHT.get(c, 0) for c in signals["cues"])
    if any(l["flags"] for l in signals["urls"]):
        score += 30
    if signals["accounts"] and "payment_request" in signals["cues"]:
        score += 10
    return min(score, 100)


def fallback_verdict(signals: dict) -> str:
    s = risk_score(signals)
    return "scam" if s >= 60 else "suspicious" if s >= 30 else "unsure"
