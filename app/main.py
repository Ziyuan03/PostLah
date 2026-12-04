from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Response, UploadFile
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


def user_id(x_user: Optional[str] = Header(None)) -> str:
    """Each phone/browser sends its own private random id, so users never see each other's family or alerts."""
    if not family.valid_uid(x_user):
        raise HTTPException(400, "Please reload the page.")
    return x_user


def viewer_id(x_user: Optional[str] = Header(None), x_watch: Optional[str] = Header(None)) -> str:
    """The guardian page may read alerts with its private watch link instead of the user's id."""
    uid = family.uid_for_watch(x_watch) if x_watch else None
    if uid:
        return uid
    if family.valid_uid(x_user):
        return x_user
    raise HTTPException(400, "This family link is not valid. Ask your family member to open ScamShield and share the guardian page again.")


@app.get("/api/health")
def health():
    return {"ok": True, "model": analyst.MODEL, **budget.status()}


@app.post("/api/check")
async def check(text: str = Form(""), image: Optional[UploadFile] = File(None), lang: str = Form("en"), uid: str = Depends(user_id)):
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
    out["family"] = family.notify(out, text or "(screenshot)", "message", uid=uid, lang=lang)
    return out


MAX_AUDIO = 8 * 1024 * 1024  # roughly 10+ minutes of phone audio; the UI stops recording at 2 minutes


@app.post("/api/voice")
async def voice_check(audio: UploadFile = File(...), language: str = Form("auto"), lang: str = Form("en"), uid: str = Depends(user_id)):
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
    out["family"] = family.notify(out, heard["text"], "voice note", uid=uid, lang=lang)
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
    source: str = "manual"   # "call" = the user says they are on a suspicious phone call right now


@app.get("/api/family")
def family_info(uid: str = Depends(viewer_id)):
    return family.info(uid)


@app.post("/api/family/name")
def family_name(body: NameIn, uid: str = Depends(user_id)):
    family.set_name(uid, body.name)
    return family.info(uid)


@app.post("/api/family/invite")
def family_invite(uid: str = Depends(user_id)):
    return family.create_invite(uid)


@app.delete("/api/family/member/{member_id}")
def family_remove(member_id: str, uid: str = Depends(user_id)):
    family.remove_member(uid, member_id)
    return family.info(uid)


@app.post("/api/family/alert")
def family_alert(body: AlertIn, uid: str = Depends(user_id)):
    """Manual 'Tell my family' button."""
    verdict = body.verdict if body.verdict in ("scam", "suspicious", "unsure") else "suspicious"
    fake = {"result": {"verdict": verdict, "scam_type": body.scam_type[:30], "confidence": 0.0, "alert_family": True}}
    source = "on a call" if body.source == "call" else "manual"
    return family.notify(fake, body.text[:600], source, uid=uid, force=True, lang=body.lang)


@app.get("/api/family/alerts")
def family_alerts(after: int = 0, uid: str = Depends(viewer_id)):
    return {"alerts": family.alerts_after(uid, after)}


@app.post("/api/family/reset")
def family_reset(uid: str = Depends(viewer_id)):
    family.reset_alerts(uid)
    return {"ok": True}


class CoachIn(BaseModel):
    answers: dict[str, bool]
    lang: str = "en"


@app.get("/api/coach/content")
def coach_content(lang: str = "en"):
    return coach.content(lang)


@app.post("/api/coach/assess")
def coach_assess(body: CoachIn, uid: str = Depends(user_id)):
    return coach.assess(body.answers, body.lang, uid)


@app.post("/api/guard/chunk")
async def guard_chunk(audio: UploadFile = File(...), session: str = Form(...), language: str = Form("auto"), lang: str = Form("en"), uid: str = Depends(user_id)):
    data = await audio.read()
    if len(data) < 1000:
        raise HTTPException(400, "Audio chunk is empty.")
    if len(data) > 3 * 1024 * 1024:
        raise HTTPException(413, "Audio chunk is too large.")
    if not (6 <= len(session) <= 64):
        raise HTTPException(400, "Bad session id.")
    ct = (audio.content_type or "audio/webm").lower()
    try:
        return guard.process_chunk(session, data, ct, voice.filename_for(ct, audio.filename), language, lang, uid)
    except voice.VoiceError as e:
        raise HTTPException(502, str(e))


@app.post("/api/guard/end")
def guard_end(session: str = Form(...), uid: str = Depends(user_id)):
    guard.end(f"{uid}:{session}")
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
