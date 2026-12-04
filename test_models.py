"""Find which ILMU chat models your plan covers. Run from the scamshield folder:  python test_models.py
Each test is one tiny message. It never prints your key."""
import base64
import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv(Path(__file__).resolve().parent / ".env")
client = OpenAI(api_key=os.getenv("ILMU_API_KEY", "").strip(),
                base_url=os.getenv("ILMU_BASE_URL", "https://api.ilmu.ai/v1"), timeout=60)

# 1x1 white PNG, to test whether a model accepts screenshots
PNG = base64.b64encode(bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c63f8ffff3f0005fe02fea7d6a4d900"
    "00000049454e44ae426082")).decode()

CHAT_MODELS = ["ilmu-glm-5.3-flash", "ilmu-glm-5.3", "ilmu-v3.1", "ilmu-vision-v1.3", "ilmu-mini-v3.3"]


def short(e):
    msg = str(e)
    if "model_not_allowed" in msg or "credit balance" in msg:
        return "needs paid credit (not in your plan)"
    return f"{type(e).__name__}: {msg[:120]}"


print(f"{'model':22} {'text':40} image")
for m in CHAT_MODELS:
    try:
        r = client.chat.completions.create(model=m, max_tokens=20,
                                           messages=[{"role": "user", "content": "Reply with just the word OK"}])
        text = "OK, works in your plan"
        try:
            client.chat.completions.create(model=m, max_tokens=20, messages=[{"role": "user", "content": [
                {"type": "text", "text": "What colour is this image? One word."},
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{PNG}"}}]}])
            img = "OK"
        except Exception as e:
            img = "no (" + short(e)[:40] + ")"
    except Exception as e:
        text, img = short(e), "-"
    print(f"{m:22} {text:40} {img}")

print("\nFor voice features:")
for m, call in [("ilmu-asr-v4.2", "speech to text"), ("ilmu-tts-v2.1", "text to speech")]:
    try:
        if m.startswith("ilmu-tts"):
            client.audio.speech.create(model=m, voice="voice_1", input="OK", response_format="mp3")
        else:
            wav = (b"RIFF$\x1f\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00\x80>\x00\x00\x00}\x00\x00"
                   b"\x02\x00\x10\x00data\x00\x1f\x00\x00" + b"\x00" * 7936)
            client.audio.transcriptions.create(model=m, file=("t.wav", wav, "audio/wav"))
        print(f"{m:22} OK, works in your plan ({call})")
    except Exception as e:
        print(f"{m:22} {short(e)} ({call})")

print("\nSend this whole output to Claude.")
