"""Speech-to-text with ILMU ASR, metered by the budget guard."""
import hashlib
from . import budget
from .analyst import client

ASR_MODEL = "ilmu-asr-v4.2"
EXT = {"webm": "webm", "ogg": "ogg", "mp4": "mp4", "m4a": "m4a", "mpeg": "mp3", "mp3": "mp3",
       "wav": "wav", "x-wav": "wav", "wave": "wav", "flac": "flac", "x-m4a": "m4a", "aac": "m4a"}
# Used only when the API does not report a duration. Compressed phone audio is far below this rate,
# so the estimate errs on the side of overcounting cost.
EST_BYTES_PER_SEC = 4000


class VoiceError(Exception):
    pass


def filename_for(content_type: str, original: str | None) -> str:
    sub = (content_type or "").split(";")[0].split("/")[-1].lower()
    if sub in EXT:
        return f"voice.{EXT[sub]}"
    if original and "." in original:
        return "voice." + original.rsplit(".", 1)[-1].lower()
    return "voice.webm"


def transcribe(data: bytes, filename: str, content_type: str, language: str | None = None) -> dict:
    blocked = budget.check_allowed()
    if blocked:
        raise VoiceError(f"Voice check paused: {blocked}. You can still type or paste the message.")
    mime = (content_type or "audio/webm").split(";")[0]
    kwargs = {"model": ASR_MODEL, "file": (filename, data, mime)}
    if language in {"ms", "en", "zh"}:
        kwargs["language"] = language
    try:
        try:
            r = client().audio.transcriptions.create(response_format="verbose_json", **kwargs)
        except Exception:
            r = client().audio.transcriptions.create(response_format="json", **kwargs)
    except Exception as e:
        raise VoiceError(f"Could not read the audio ({type(e).__name__}). Try a shorter recording or paste the text.") from e

    seconds = getattr(r, "duration", None) or len(data) / EST_BYTES_PER_SEC
    budget.add_cost(budget.asr_cost(float(seconds)))
    text = (getattr(r, "text", "") or "").strip()
    return {"text": text, "seconds": round(float(seconds), 1)}


# ---------- text to speech ----------
TTS_MODEL = "ilmu-tts-v2.1"
TTS_DIR = budget.DATA / "tts"
TTS_DIR.mkdir(exist_ok=True)
TTS_LANG = {"ms": "ms", "en": "en", "zh": "zh"}  # Tamil is not offered by the TTS model, so it falls back to auto
PRONOUNCE = {"TAC": "tee ey see", "OTP": "oh tee pee", "PDRM": "pee dee ar em", "LHDN": "el eich dee en", "NSRC": "en es ar see"}


def speak(text: str, language: str = "auto") -> bytes:
    text = (text or "").strip()[:500]
    if not text:
        raise VoiceError("Nothing to read.")
    lang = TTS_LANG.get(language, "auto")
    key = hashlib.sha256(f"{TTS_MODEL}|{lang}|{text}".encode()).hexdigest()
    f = TTS_DIR / f"{key}.mp3"
    if f.exists():
        return f.read_bytes()  # replaying the same answer costs nothing
    blocked = budget.check_allowed()
    if blocked:
        raise VoiceError(f"Read-aloud paused: {blocked}.")
    try:
        r = client().audio.speech.create(
            model=TTS_MODEL, voice="voice_1", input=text, response_format="mp3", speed=0.95,
            extra_body={"language": lang, "pronunciation_dictionary": PRONOUNCE})
        audio = r.read()
    except Exception as e:
        raise VoiceError(f"Could not create speech ({type(e).__name__}).") from e
    budget.add_cost(budget.tts_cost(len(text)))
    f.write_bytes(audio)
    return audio
