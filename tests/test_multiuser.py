"""Offline test: each user has separate guardians and alerts. Run: python tests/test_multiuser.py"""
import sys, types, json, tempfile, os
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
d = types.ModuleType("dotenv"); d.load_dotenv = lambda *a, **k: None; sys.modules["dotenv"] = d
sent = []
class R:
    def __init__(self, data): self._d = data
    def json(self): return self._d
def post(url, json=None, timeout=None):
    m = url.rsplit("/", 1)[-1]
    if m == "getMe": return R({"ok": True, "result": {"username": "test_bot"}})
    if m == "sendMessage": sent.append((json["chat_id"], json["text"])); return R({"ok": True, "result": {}})
    return R({"ok": True, "result": []})
h = types.ModuleType("httpx"); h.post = post; sys.modules["httpx"] = h
os.environ["TELEGRAM_BOT_TOKEN"] = "x"
from app import family as F, budget
F.FILE = Path(tempfile.gettempdir()) / "scamshield_family_test.json"
if F.FILE.exists(): F.FILE.unlink()

# legacy migration
F.FILE.write_text(json.dumps({"senior_name": "Old", "members": [{"id": "1", "name": "A", "chat_id": 9}], "invites": {}, "alerts": [], "next_id": 1}))
assert F._load()["users"]["legacy"]["senior_name"] == "Old"; F.FILE.unlink()

MUM, GMA = "u_" + "a" * 20, "u_" + "b" * 20
F.set_name(MUM, "Mama"); F.set_name(GMA, "Ah Ma")
inv_m = F.create_invite(MUM); inv_g = F.create_invite(GMA)
assert inv_m["link"] == f"https://t.me/test_bot?start={inv_m['code']}"
# Tian (chat 100) guards both; Sis (chat 200) guards only Mama
F._handle_update({"message": {"text": "/start " + inv_m["code"], "chat": {"id": 100}, "from": {"first_name": "Tian"}}})
F._handle_update({"message": {"text": "/start " + inv_g["code"], "chat": {"id": 100}, "from": {"first_name": "Tian"}}})
inv_m2 = F.create_invite(MUM)
F._handle_update({"message": {"text": "/start " + inv_m2["code"], "chat": {"id": 200}, "from": {"first_name": "Sis"}}})
# reused code is rejected
F._handle_update({"message": {"text": "/start " + inv_m["code"], "chat": {"id": 300}, "from": {"first_name": "X"}}})
assert "not valid" in sent[-1][1]
im, ig = F.info(MUM), F.info(GMA)
assert sorted(m["name"] for m in im["members"]) == ["Sis", "Tian"], im
assert [m["name"] for m in ig["members"]] == ["Tian"], ig
assert im["watch"] != ig["watch"]
print("linking: OK  Mama guardians:", [m["name"] for m in im["members"]], " Ah Ma guardians:", [m["name"] for m in ig["members"]])

sent.clear()
scam = {"result": {"verdict": "scam", "scam_type": "macau", "confidence": 0.9, "alert_family": True}}
r = F.notify(scam, "Polis: pindah wang ke akaun selamat 0123456789", "message", uid=GMA, lang="ms")
to = sorted(c for c, _ in sent)
assert to == [100], to
assert "Ah Ma" in sent[0][1] and "[number]" in sent[0][1]
assert F.alerts_after(GMA, 0) and not F.alerts_after(MUM, 0)
print("alert for Ah Ma went only to:", to, "| Mama alerts:", len(F.alerts_after(MUM, 0)), "| Ah Ma alerts:", len(F.alerts_after(GMA, 0)))

sent.clear()
F.notify(scam, "different scam text", "message", uid=MUM)
assert sorted(c for c, _ in sent) == [100, 200]
print("alert for Mama went to:", sorted(c for c, _ in sent))

# no uid -> no alert, nothing stored
assert F.notify(scam, "x", "message", uid=None) == {"alerted": False}
# watch token resolves to the right user, junk does not
assert F.uid_for_watch(im["watch"]) == MUM and F.uid_for_watch(ig["watch"]) == GMA and F.uid_for_watch("nope") is None
# /stop from Tian unlinks from both
F._handle_update({"message": {"text": "/stop", "chat": {"id": 100}, "from": {"first_name": "Tian"}}})
assert "Mama" in sent[-1][1] and "Ah Ma" in sent[-1][1]
assert [m["name"] for m in F.info(MUM)["members"]] == ["Sis"] and F.info(GMA)["members"] == []
F.reset_alerts(GMA); assert F.alerts_after(GMA, 0) == []
assert F.valid_uid(MUM) and not F.valid_uid("short") and not F.valid_uid("../../etc") and not F.valid_uid(None)
print("watch links, /stop, reset, id checks: OK")
F.FILE.unlink()
print("\nALL MULTI-USER TESTS PASSED")
