# ScamShield

A scam-protection app for Malaysians: check messages, screenshots and voice notes, get live help on a suspicious call,
and alert family. English, Bahasa Melayu and 中文 (every label, AI reply, spoken warning and family alert follows the chosen language).

## Run
```bash
cd scamshield
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env     # add ILMU_API_KEY (and optionally TELEGRAM_BOT_TOKEN)
.venv/bin/uvicorn app.main:app --port 8000
```
Open http://localhost:8000 (microphone features need localhost or https).
`?lang=zh|ms|en` sets the language. `?demo=1` shows recorded demo calls on the Call Guard screen (for presentations).

## Screens (five tabs)
Home, Check (text / screenshot / voice), Call (Call Guard / Call Coach), Family, More. `/family` is the page a relative keeps open.

## Layout
- `static/app.html`   the app (single page, i18n dictionary at the top of the script)
- `static/family.html` guardian alert page
- `app/analyst.py` AI verdicts (ILMU) with rule-based fallback · `app/signals.py` rule checks
- `app/voice.py` speech to text and text to speech · `app/guard.py` live call listening · `app/coach.py` call questions
- `app/family.py` guardians, Telegram alerts · `app/budget.py` spend cap, cache and rate limit

## Tests
`python tests/test_signals.py` (offline rules) · `python tests/eval.py` (live model) · `python tests/guard_sim.py <wav> <lang> [realtime]`
