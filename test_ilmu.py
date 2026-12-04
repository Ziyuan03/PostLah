"""Quick check that your ILMU key works. Run from the scamshield folder:  python test_ilmu.py
It never prints your key."""
import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv(Path(__file__).resolve().parent / ".env")
key = (os.getenv("ILMU_API_KEY") or "").strip()
base = os.getenv("ILMU_BASE_URL", "https://api.ilmu.ai/v1")
model = os.getenv("ILMU_MODEL", "ilmu-mini-v3.3")

print(f"Key found: {'yes' if key else 'NO'} (length {len(key)})")
print(f"Base URL:  {base}")
print(f"Model:     {model}\n")
if not key:
    raise SystemExit("Add ILMU_API_KEY to .env first.")

client = OpenAI(api_key=key, base_url=base, timeout=60)

print("1) Listing models...")
try:
    names = [m.id for m in client.models.list().data]
    print("   OK:", ", ".join(names[:20]) or "(none returned)")
    if names and model not in names:
        print(f"   WARNING: '{model}' is not in this list. Change ILMU_MODEL in .env to one of the names above.")
except Exception as e:
    print(f"   FAILED: {type(e).__name__}: {e}")

print("\n2) Sending a test message...")
try:
    r = client.chat.completions.create(
        model=model, max_tokens=20,
        messages=[{"role": "user", "content": "Reply with just the word OK"}])
    print("   OK, the AI replied:", (r.choices[0].message.content or "").strip())
    print("\nYour key works. Restart the server so it picks up the key: Ctrl+C, then uvicorn app.main:app --port 8000")
except Exception as e:
    print(f"   FAILED: {type(e).__name__}: {e}")
    print("\nCopy everything above and send it to Claude (your key is not shown).")
