"""Call Guard: opt-in live listening. The browser sends short audio chunks (about 6 s each).

Per chunk: speech-to-text, then fast rule checks on the running transcript. The AI model also reads the call
every ~12 s (when there are enough new words), but a rule-based red warning never waits for it.

Privacy: audio is never written to disk and is dropped after transcription. The running transcript lives
in memory only, for the length of the session (30 min maximum), and is deleted when the session ends.
"""
import threading
import time

from . import analyst, coach, family, signals as sig, voice

MAX_AUDIO_SECONDS = 300      # per session, so a forgotten tab cannot spend credits all afternoon
SESSION_TTL = 1800
LLM_EVERY_N_CHUNKS = 2       # the model re-reads the call every 2nd piece (about every 12 s of audio)
WINDOW_CHARS = 1800          # how much of the recent transcript the checks look at
RED, AMBER = 60, 30          # rule-score thresholds (see signals.risk_score)

CUE_FACTS = {
    "en": {"safe_account": "is asking to move money to a 'safe account'", "otp_request": "is asking for an OTP/TAC or password", "authority_threat": "claims to be police, a court, a bank, LHDN or customs",
           "secrecy": "is telling them to keep it secret", "urgency": "is rushing them", "payment_request": "is asking for a transfer or payment", "parcel": "is talking about a parcel or customs fee",
           "prize_or_loan": "is offering a prize or a loan", "investment": "is offering a guaranteed investment", "job_task": "is offering paid online tasks",
           "family_impersonation": "is pretending to be a relative with a new number", "account_threat": "is threatening to freeze their account", "click_link": "is asking them to click a link",
           "verify_identity": "is asking them to verify their identity", "_default": "is showing strong scam signs", "_join": "; ", "_fmt": "ScamShield is listening to the call. The caller {f}."},
    "ms": {"safe_account": "meminta pindah wang ke 'akaun selamat'", "otp_request": "meminta OTP/TAC atau kata laluan", "authority_threat": "mengaku polis, mahkamah, bank, LHDN atau kastam",
           "secrecy": "menyuruh merahsiakan", "urgency": "mendesak", "payment_request": "meminta pemindahan atau bayaran", "parcel": "bercakap tentang bungkusan atau yuran kastam",
           "prize_or_loan": "menawarkan hadiah atau pinjaman", "investment": "menawarkan pelaburan dijamin", "job_task": "menawarkan tugasan dalam talian berbayar",
           "family_impersonation": "berpura-pura jadi saudara dengan nombor baru", "account_threat": "mengugut membekukan akaun", "click_link": "menyuruh klik pautan",
           "verify_identity": "menyuruh mengesahkan identiti", "_default": "menunjukkan tanda penipuan yang kuat", "_join": "; ", "_fmt": "ScamShield sedang mendengar panggilan. Pemanggil {f}."},
    "zh": {"safe_account": "要求把钱转到“安全账户”", "otp_request": "索要验证码或密码", "authority_threat": "自称警察、法院、银行、税务局或海关",
           "secrecy": "叫对方保密", "urgency": "在催促", "payment_request": "要求转账或付款", "parcel": "提到包裹或海关费用",
           "prize_or_loan": "提供奖品或贷款", "investment": "提供保证回报的投资", "job_task": "提供付费网络任务",
           "family_impersonation": "冒充亲人并说换了新号码", "account_threat": "威胁要冻结账户", "click_link": "要求点击链接",
           "verify_identity": "要求验证身份", "_default": "出现强烈的诈骗迹象", "_join": "；", "_fmt": "ScamShield 正在监听这通电话。对方{f}。"},
}
RANK = {"green": 0, "amber": 1, "red": 2}
CALL_CONTEXT = ("This is an automatic speech-to-text transcript of a LIVE phone call that is still in progress. It may have no punctuation, "
                "misheard words, and only the first part of the call. Judge what the caller is trying to get the listener to do so far. "
                "Ordinary calls (a friend, a delivery, a real bank confirming a payment with no request for money or codes) are safe.")

_sessions: dict = {}
_lock = threading.Lock()


def _purge() -> None:
    now = time.time()
    for k in [k for k, v in _sessions.items() if now - v["touched"] > SESSION_TTL]:
        _sessions.pop(k, None)


def _get(session_id: str) -> dict:
    with _lock:
        _purge()
        s = _sessions.get(session_id)
        if not s:
            s = {"chunks": [], "audio_s": 0.0, "level": "green", "llm_idx": -LLM_EVERY_N_CHUNKS, "llm_len": 0, "alerted": False,
                 "family": {"alerted": False}, "started": time.time(), "touched": time.time()}
            _sessions[session_id] = s
        s["touched"] = time.time()
        return s


def end(session_id: str) -> None:
    with _lock:
        _sessions.pop(session_id, None)


def _evaluate(s: dict) -> dict:
    text = " ".join(s["chunks"])[-WINDOW_CHARS:]
    signals = sig.extract(text)
    score = sig.risk_score(signals)
    level = "red" if score >= RED else "amber" if score >= AMBER else "green"
    judged = None
    total = sum(len(c) for c in s["chunks"])
    fresh = total - s["llm_len"] >= 30   # ask again only when enough new words have arrived
    if level != "red" and len(text) >= 40 and fresh and len(s["chunks"]) - s["llm_idx"] >= LLM_EVERY_N_CHUNKS:
        s["llm_idx"], s["llm_len"] = len(s["chunks"]), total
        r = analyst.analyze(text, context=CALL_CONTEXT)["result"]
        judged = {"verdict": r["verdict"], "confidence": r["confidence"], "scam_type": r["scam_type"]}
        if not any("AI unavailable" in f for f in r["red_flags"]):
            if r["verdict"] == "scam" and r["confidence"] >= 0.7:
                level = "red"
            elif r["verdict"] in ("scam", "suspicious") and r["confidence"] >= 0.5 and level == "green":
                level = "amber"
    if RANK[level] > RANK[s["level"]]:   # a warning never quietly downgrades during the same call
        s["level"] = level
    return {"score": score, "cues": signals["cues"], "judged": judged}


def process_chunk(session_id: str, data: bytes, content_type: str, filename: str, asr_language: str, ui_lang: str, uid: str | None = None) -> dict:
    s = _get(f"{uid}:{session_id}")
    if s["audio_s"] >= MAX_AUDIO_SECONDS:
        return _response(s, {"score": 0, "cues": [], "judged": None}, "", ui_lang, limit=True)

    heard = voice.transcribe(data, filename, content_type, asr_language)   # raises VoiceError, also meters the cost
    s["audio_s"] += heard["seconds"]
    text = heard["text"]
    if text:
        s["chunks"].append(text)
    ev = _evaluate(s)

    if s["level"] == "red" and not s["alerted"]:
        s["alerted"] = True
        lg = ui_lang if ui_lang in CUE_FACTS else "en"
        F = CUE_FACTS[lg]
        facts = [F[c] for c in ev["cues"] if c in F] or [F["_default"]]
        fake = {"result": {"verdict": "scam", "scam_type": "live phone call", "confidence": 1.0, "alert_family": True}}
        s["family"] = family.notify(fake, F["_fmt"].format(f=F["_join"].join(facts)), "call guard", uid=uid, lang=lg)
    return _response(s, ev, text, ui_lang)


def _response(s: dict, ev: dict, heard: str, ui_lang: str, limit: bool = False) -> dict:
    lang = ui_lang if ui_lang in coach.TEXT else "en"
    level = s["level"]
    out = {"level": level, "score": ev["score"], "cues": ev["cues"], "judged": ev["judged"], "heard": heard,
           "transcript_tail": " ".join(s["chunks"])[-400:], "audio_seconds": round(s["audio_s"], 1),
           "limit": limit, "family": s["family"], "lang": lang}
    if level in ("red", "amber"):
        out.update(coach.TEXT[lang]["result"][level])
    if level == "red":
        out["speak_text"] = coach.TEXT[lang]["speak"]["red"]
        out["speak_lang"] = coach.SPEAK_LANG[lang]
    return out
