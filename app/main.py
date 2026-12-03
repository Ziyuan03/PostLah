from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import analyst, budget, coach, family, guard, voice


@asynccontextmanager
async def lifespan(app):
    family.start_polling()
    yield


app = FastAPI(title="ScamShield", lifespan=lifespan)
STATIC = Path(__file__).resolve().parent.parent / "static"

ALLOWED_IMAGES = {"image/png", "image/jpeg", "image/webp", "image/gif"}
MAX_IMAGE = 15 * 1024 * 1024
MAX_TEXT = 8000


@app.get("/api/health")
def health():
    return {"ok": True, "model": analyst.MODEL, **budget.status()}


@app.post("/api/check")
async def check(text: str = Form(""), image: Optional[UploadFile] = File(None), lang: str = Form("en")):
    text = text[:MAX_TEXT]
    data, mime = None, "image/png"
    if image is not None and image.filename:
        if image.content_type not in ALLOWED_IMAGES:
            raise HTTPException(400, "Please upload a PNG, JPEG, WebP or GIF image.")
        data = await image.read()
        if len(data) > MAX_IMAGE:
            raise HTTPException(413, "Image is too large (max 15 MB).")
        mime = image.content_type
    if not text.strip() and not data:
        raise HTTPException(400, "Send some text or a screenshot.")
    out = analyst.analyze(text, data, mime, lang=lang)
    out["family"] = family.notify(out, text or "(screenshot)", "message", lang=lang)
    return out


MAX_AUDIO = 8 * 1024 * 1024  # roughly 10+ minutes of phone audio; the UI stops recording at 2 minutes


@app.post("/api/voice")
async def voice_check(audio: UploadFile = File(...), language: str = Form("auto"), lang: str = Form("en")):
    ct = (audio.content_type or "").lower()
    if not (ct.startswith("audio/") or ct.startswith("video/webm") or ct.startswith("video/mp4")):
        raise HTTPException(400, "Please send an audio file (webm, mp3, m4a, wav, ogg).")
    data = await audio.read()
    if not data:
        raise HTTPException(400, "The recording is empty. Please record again.")
    if len(data) > MAX_AUDIO:
        raise HTTPException(413, "Audio is too large. Please keep it under about 2 minutes.")
    try:
        heard = voice.transcribe(data, voice.filename_for(ct, audio.filename), ct, language)
    except voice.VoiceError as e:
        raise HTTPException(502, str(e))
    if len(heard["text"]) < 3:
        raise HTTPException(422, "We could not hear any words. Please speak closer to the phone and try again.")
    out = analyst.analyze(heard["text"][:MAX_TEXT], lang=lang)
    out["transcript"] = heard["text"]
    out["audio_seconds"] = heard["seconds"]
    out["family"] = family.notify(out, heard["text"], "voice note", lang=lang)
    return out


class SpeakIn(BaseModel):
    text: str
    language: str = "auto"


@app.post("/api/speak")
def speak(body: SpeakIn):
    try:
        audio = voice.speak(body.text, body.language)
    except voice.VoiceError as e:
        raise HTTPException(502, str(e))
    return Response(audio, media_type="audio/mpeg")


class NameIn(BaseModel):
    name: str


class AlertIn(BaseModel):
    text: str = ""
    verdict: str = "suspicious"
    scam_type: str = "unknown"
    lang: str = "en"


@app.get("/api/family")
def family_info():
    return family.info()


@app.post("/api/family/name")
def family_name(body: NameIn):
    family.set_name(body.name)
    return family.info()


@app.post("/api/family/invite")
def family_invite():
    return family.create_invite()


@app.delete("/api/family/member/{member_id}")
def family_remove(member_id: str):
    family.remove_member(member_id)
    return family.info()


@app.post("/api/family/alert")
def family_alert(body: AlertIn):
    """Manual 'Tell my family' button."""
    verdict = body.verdict if body.verdict in ("scam", "suspicious", "unsure") else "suspicious"
    fake = {"result": {"verdict": verdict, "scam_type": body.scam_type[:30], "confidence": 0.0, "alert_family": True}}
    return family.notify(fake, body.text[:600], "manual", force=True, lang=body.lang)


@app.get("/api/family/alerts")
def family_alerts(after: int = 0):
    return {"alerts": family.alerts_after(after)}


@app.post("/api/family/reset")
def family_reset():
    family.reset_alerts()
    return {"ok": True}


class CoachIn(BaseModel):
    answers: dict[str, bool]
    lang: str = "en"


@app.get("/api/coach/content")
def coach_content(lang: str = "en"):
    return coach.content(lang)


@app.post("/api/coach/assess")
def coach_assess(body: CoachIn):
    return coach.assess(body.answers, body.lang)


@app.post("/api/guard/chunk")
async def guard_chunk(audio: UploadFile = File(...), session: str = Form(...), language: str = Form("auto"), lang: str = Form("en")):
    data = await audio.read()
    if len(data) < 1000:
        raise HTTPException(400, "Audio chunk is empty.")
    if len(data) > 3 * 1024 * 1024:
        raise HTTPException(413, "Audio chunk is too large.")
    if not (6 <= len(session) <= 64):
        raise HTTPException(400, "Bad session id.")
    ct = (audio.content_type or "audio/webm").lower()
    try:
        return guard.process_chunk(session, data, ct, voice.filename_for(ct, audio.filename), language, lang)
    except voice.VoiceError as e:
        raise HTTPException(502, str(e))


@app.post("/api/guard/end")
def guard_end(session: str = Form(...)):
    guard.end(session)
    return {"ok": True}


@app.get("/guard")
def guard_page():
    return FileResponse(STATIC / "guard.html")


@app.get("/coach")
def coach_page():
    return FileResponse(STATIC / "coach.html")


@app.get("/family")
def family_page():
    return FileResponse(STATIC / "family.html")


@app.get("/")
def index():
    return FileResponse(STATIC / "app.html", headers={"Cache-Control": "no-cache"})


app.mount("/static", StaticFiles(directory=STATIC), name="static")
