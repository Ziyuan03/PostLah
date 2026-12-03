"""Live evaluation against ILMU. Needs ILMU_API_KEY in .env.
Run: python tests/eval.py
Counts a 'scam' expectation as correct for scam or suspicious, and 'safe' as correct for safe only.
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import analyst  # noqa: E402

samples = json.loads((Path(__file__).parent / "samples.json").read_text())
hit = fp = fn = 0
n_scam = sum(s["expect"] == "scam" for s in samples)
n_safe = len(samples) - n_scam
lat = []
for s in samples:
    t = time.time()
    out = analyst.analyze(s["text"])
    dt = time.time() - t
    lat.append(dt)
    v = out["result"]["verdict"]
    ok = (s["expect"] == "scam" and v in ("scam", "suspicious")) or (s["expect"] == "safe" and v == "safe")
    if ok:
        hit += 1
    elif s["expect"] == "safe":
        fp += 1
    else:
        fn += 1
    print(f"{'OK ' if ok else 'XX '} {s['id']:16} expect={s['expect']:6} got={v:10} conf={out['result']['confidence']:.2f} {dt:4.1f}s  {out['result']['scam_type']}")

print(f"\nAccuracy {hit}/{len(samples)}  | missed scams {fn}/{n_scam}  | false alarms on legit {fp}/{n_safe}  | avg {sum(lat)/len(lat):.1f}s")
