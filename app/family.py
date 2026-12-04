"""Family alerts: Telegram (optional) plus an in-app feed that works with no setup.

Linking uses a one-time code: the senior taps "Invite", the relative opens the Telegram link and taps Start.
The bot is polled with getUpdates in a background thread, so no public URL or webhook is needed.
Only a redacted excerpt is sent, and only to people who have linked themselves.

Every user (one phone/browser) has a private random id, so each user has their own name, guardians and
alerts. One bot serves everyone; an invite code remembers which user made it.
"""
import json
import locale
import os
import re
import secrets
import threading
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

from . import budget

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
FILE = budget.DATA / "family.json"
_lock = threading.RLock()
_bot_username: str | None = None
_recent_sends: list[float] = []
INVITE_TTL = 24 * 3600
MAX_ALERTS_KEPT = 50

MSG = {
    "en": {"msg": "🚨 ScamShield alert for {n}\n{n} just received {label}{type}.\n\n“{ex}”\n\n👉 Please call {n} now and ask them NOT to send money or share any OTP/TAC. Scam hotline: 997.",
           "call": "🚨 {n} is on a SUSPICIOUS PHONE CALL right now.\n\n{ex}\n\n👉 Call {n} now and ask them to HANG UP. They must NOT send money or share any OTP/TAC. Scam hotline: 997.",
           "labels": {"scam": "a likely SCAM", "suspicious": "a suspicious message or call", "unsure": "something unclear"}},
    "ms": {"msg": "🚨 Amaran ScamShield untuk {n}\n{n} baru menerima {label}{type}.\n\n“{ex}”\n\n👉 Sila telefon {n} sekarang dan minta mereka JANGAN hantar wang atau kongsi OTP/TAC. Talian penipuan: 997.",
           "call": "🚨 {n} sedang dalam PANGGILAN MENCURIGAKAN sekarang.\n\n{ex}\n\n👉 Telefon {n} sekarang dan minta mereka LETAK TELEFON. Mereka JANGAN hantar wang atau kongsi OTP/TAC. Talian penipuan: 997.",
           "labels": {"scam": "satu PENIPUAN yang berkemungkinan", "suspicious": "mesej atau panggilan yang mencurigakan", "unsure": "sesuatu yang tidak jelas"}},
    "zh": {"msg": "🚨 ScamShield 提醒：{n}\n{n} 刚收到{label}{type}。\n\n“{ex}”\n\n👉 请马上联系 {n},叫他/她不要转账，也不要透露任何验证码(OTP/TAC)。反诈骗热线：997。",
           "call": "🚨 {n} 正在接听一通可疑电话。\n\n{ex}\n\n👉 请马上联系 {n},叫他/她立刻挂断电话，不要转账，也不要透露任何验证码(OTP/TAC)。反诈骗热线：997。",
           "labels": {"scam": "一条疑似诈骗的信息或电话", "suspicious": "一条可疑的信息或电话", "unsure": "一条不明确的信息"}},
}


UID_RE = re.compile(r"^[A-Za-z0-9_-]{16,64}$")
DEFAULT_NAME = "Mak Cik"


def valid_uid(uid: str | None) -> bool:
    return bool(uid) and bool(UID_RE.match(uid))


def _new_user() -> dict:
    return {"senior_name": DEFAULT_NAME, "members": [], "alerts": [], "next_id": 1,
            "watch": secrets.token_urlsafe(12), "created": time.time()}


def _load() -> dict:
    try:
        raw = FILE.read_bytes()
        try:
            s = json.loads(raw.decode("utf-8"))
        except UnicodeDecodeError:  # file saved by an older version in the Windows default encoding
            s = json.loads(raw.decode(locale.getpreferredencoding(False), errors="replace"))
    except Exception:
        s = {}
    if "users" not in s:  # old single-user file: keep it under a "legacy" user so nothing crashes
        old = s if s.get("members") is not None else None
        s = {"users": {}, "invites": {}}
        if old:
            u = _new_user()
            u.update({k: old[k] for k in ("senior_name", "members", "alerts", "next_id") if k in old})
            s["users"]["legacy"] = u
    s.setdefault("invites", {})
    return s


def _save(s: dict) -> None:
    FILE.write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")  # utf-8 so emojis work on Windows too


def _user(s: dict, uid: str) -> dict:
    """Get (or create) this user's record inside the loaded state."""
    u = s["users"].get(uid)
    if u is None:
        u = s["users"][uid] = _new_user()
    u.setdefault("watch", secrets.token_urlsafe(12))
    return u


def uid_for_watch(token: str | None) -> str | None:
    if not token:
        return None
    for uid, u in _load()["users"].items():
        if u.get("watch") and secrets.compare_digest(u["watch"], token):
            return uid
    return None


# ---------- Telegram ----------
def telegram_enabled() -> bool:
    return bool(TOKEN)


def _tg(method: str, _http_timeout: float = 15, **params):
    r = httpx.post(f"https://api.telegram.org/bot{TOKEN}/{method}", json=params, timeout=_http_timeout)
    data = r.json()
    if not data.get("ok"):
        raise RuntimeError(data.get("description", "telegram error"))
    return data["result"]


def bot_username() -> str | None:
    global _bot_username
    if _bot_username or not TOKEN:
        return _bot_username
    try:
        _bot_username = _tg("getMe")["username"]
    except Exception:
        _bot_username = None
    return _bot_username


def _handle_update(u: dict) -> None:
    msg = u.get("message") or {}
    text = (msg.get("text") or "").strip()
    chat = (msg.get("chat") or {}).get("id")
    if not chat or not text:
        return
    if text.startswith("/start"):
        parts = text.split(maxsplit=1)
        code = parts[1].strip() if len(parts) > 1 else ""
        with _lock:
            s = _load()
            inv = s["invites"].get(code)
            if inv and inv.get("uid") and time.time() - inv["created"] < INVITE_TTL:
                u = _user(s, inv["uid"])
                name = (msg.get("from") or {}).get("first_name") or "Family"
                u["members"] = [m for m in u["members"] if m["chat_id"] != chat]
                u["members"].append({"id": secrets.token_hex(4), "name": name, "chat_id": chat, "linked_at": time.time()})
                del s["invites"][code]
                _save(s)
                who = u["senior_name"]
                _tg("sendMessage", chat_id=chat, text=f"✅ You are now linked as a family guardian for {who}.\nIf ScamShield sees a likely scam, you will get a message here. Send /stop to unlink.")
            else:
                _tg("sendMessage", chat_id=chat, text="This invite link is not valid or has expired. Ask your family member to create a new invite in ScamShield.")
    elif text.startswith("/stop"):
        with _lock:
            s = _load()
            names = []
            for u in s["users"].values():
                if any(m["chat_id"] == chat for m in u["members"]):
                    names.append(u["senior_name"])
                    u["members"] = [m for m in u["members"] if m["chat_id"] != chat]
            _save(s)
        who = ", ".join(names)
        _tg("sendMessage", chat_id=chat, text=f"You are unlinked{' from ' + who if who else ''}. You will not get alerts any more.")


def _poll_loop() -> None:
    offset = 0
    backoff = 2
    while True:
        try:
            for u in _tg("getUpdates", _http_timeout=40, offset=offset, timeout=25):
                offset = u["update_id"] + 1
                try:
                    _handle_update(u)
                except Exception:
                    pass
            backoff = 2
        except Exception:
            time.sleep(backoff)
            backoff = min(backoff * 2, 30)


def start_polling() -> None:
    if TOKEN:
        threading.Thread(target=_poll_loop, daemon=True, name="telegram-poll").start()


# ---------- public API used by the web app (every call is for one user) ----------
def info(uid: str) -> dict:
    with _lock:
        s = _load(); u = _user(s, uid); _save(s)
    return {
        "senior_name": u["senior_name"],
        "members": [{"id": m["id"], "name": m["name"]} for m in u["members"]],
        "telegram": {"enabled": telegram_enabled(), "bot": bot_username()},
        "watch": u["watch"],
    }


def set_name(uid: str, name: str) -> None:
    name = re.sub(r"[^\w\s.'-]", "", name, flags=re.U).strip()[:40] or DEFAULT_NAME
    with _lock:
        s = _load(); _user(s, uid)["senior_name"] = name; _save(s)


def create_invite(uid: str) -> dict:
    code = secrets.token_urlsafe(6).replace("-", "a").replace("_", "b")
    with _lock:
        s = _load()
        _user(s, uid)
        s["invites"] = {c: v for c, v in s["invites"].items() if time.time() - v["created"] < INVITE_TTL}
        s["invites"][code] = {"created": time.time(), "uid": uid}
        _save(s)
    bot = bot_username()
    return {"code": code, "link": f"https://t.me/{bot}?start={code}" if bot else None}


def remove_member(uid: str, member_id: str) -> None:
    with _lock:
        s = _load(); u = _user(s, uid); u["members"] = [m for m in u["members"] if m["id"] != member_id]; _save(s)


def reset_alerts(uid: str) -> None:
    with _lock:
        s = _load(); _user(s, uid)["alerts"] = []; _save(s)


def redact(text: str, limit: int = 160) -> str:
    t = re.sub(r"\d[\d\s-]{5,}\d", "[number]", text or "")
    t = re.sub(r"https?://\S+|www\.\S+", "[link]", t)
    t = re.sub(r"\s+", " ", t).strip()
    return (t[:limit] + "…") if len(t) > limit else t


def alerts_after(uid: str, after: int) -> list[dict]:
    u = _load()["users"].get(uid) or {}
    return [a for a in u.get("alerts", []) if a["id"] > after]


def notify(result: dict, text: str, source: str, uid: str | None = None, force: bool = False, lang: str = "en") -> dict:
    """Record an alert and message linked relatives. Returns a small summary for the UI."""
    lang = lang if lang in MSG else "en"
    v = result["result"]
    if not (force or v.get("alert_family")) or not valid_uid(uid):
        return {"alerted": False}
    excerpt = redact(text)
    with _lock:
        st = _load()
        s = _user(st, uid)
        now = time.time()
        # Collapse repeats (same excerpt within 30s) so retries or demos cannot spam relatives.
        for a in s["alerts"][-5:]:
            if a["excerpt"] == excerpt and now - a["ts"] < 30:
                return {"alerted": True, "duplicate": True, "alert_id": a["id"], "telegram_sent": 0}
        alert = {"id": s["next_id"], "ts": now, "verdict": v["verdict"], "scam_type": v.get("scam_type", "unknown"),
                 "confidence": v.get("confidence", 0), "excerpt": excerpt, "source": source,
                 "who": s["senior_name"], "sent_to": [], "lang": lang}
        s["next_id"] += 1
        members = list(s["members"])
        _recent_sends[:] = [t for t in _recent_sends if now - t < 60]
        sent = 0
        if telegram_enabled():
            M = MSG[lang]
            if source in ("call coach", "call guard", "on a call"):
                body = M["call"].format(n=s["senior_name"], ex=excerpt)
            else:
                t = alert["scam_type"]
                body = M["msg"].format(n=s["senior_name"], label=M["labels"].get(v["verdict"], M["labels"]["unsure"]),
                                       type=(f" ({t})" if t not in ("unknown", "none") else ""), ex=excerpt)
            for m in members:
                if len(_recent_sends) >= 30:  # shared cap across all users, per minute
                    break
                try:
                    _tg("sendMessage", chat_id=m["chat_id"], text=body)
                    alert["sent_to"].append(m["name"]); sent += 1; _recent_sends.append(now)
                except Exception:
                    pass
        s["alerts"] = (s["alerts"] + [alert])[-MAX_ALERTS_KEPT:]
        _save(st)
    return {"alerted": True, "alert_id": alert["id"], "telegram_sent": sent, "linked": len(members),
            "telegram": telegram_enabled(), "senior_name": s["senior_name"]}
