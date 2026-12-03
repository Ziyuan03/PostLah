"""Offline tests for the rule layer. Run: python tests/test_signals.py"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import signals as sig  # noqa: E402

samples = json.loads((Path(__file__).parent / "samples.json").read_text())
fails = 0
print(f"{'id':16} {'expect':8} {'rules':11} score  cues")
for s in samples:
    sg = sig.extract(s["text"])
    v = sig.fallback_verdict(sg)
    score = sig.risk_score(sg)
    ok = (s["expect"] == "scam" and v in ("scam", "suspicious")) or (s["expect"] == "safe" and v == "unsure")
    fails += not ok
    print(f"{s['id']:16} {s['expect']:8} {v:11} {score:>4}   {','.join(sg['cues'])} {'' if ok else '  <-- MISMATCH'}")

# Lookalike domain checks
for url, should_flag in [
    ("http://maybank2u-secure-login.top", True),
    ("https://www.maybank2u.com.my/login", False),
    ("http://poslaju-my-track.xyz/pay", True),
    ("https://bit.ly/abc", True),
]:
    flagged = bool(sig.analyze_url(url)["flags"])
    good = flagged == should_flag
    fails += not good
    print(f"url {url:42} flagged={flagged} {'ok' if good else '<-- MISMATCH'}")

print("\nFAILED" if fails else "\nAll rule checks passed", fails or "")
sys.exit(1 if fails else 0)
