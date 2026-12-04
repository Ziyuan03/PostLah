"""Simulate Call Guard: slice a WAV into chunks and send them like the browser does.
Run: python tests/guard_sim.py tests/audio/call_scam_ms.wav [lang]   (server must be running)"""
import io, sys, time, uuid, wave, json, urllib.request

path = sys.argv[1]; lang = sys.argv[2] if len(sys.argv) > 2 else "ms"
CH = 4
w = wave.open(path); rate, n, ch, width = w.getframerate(), w.getnframes(), w.getnchannels(), w.getsampwidth()
frames = w.readframes(n); step = rate * CH * ch * width
sid = uuid.uuid4().hex

def post(chunk: bytes):
    b = "----b" + uuid.uuid4().hex
    def part(name, val, fname=None, ct=None):
        h = f'--{b}\r\nContent-Disposition: form-data; name="{name}"' + (f'; filename="{fname}"' if fname else "") + "\r\n"
        if ct: h += f"Content-Type: {ct}\r\n"
        return h.encode() + b"\r\n" + (val if isinstance(val, bytes) else val.encode()) + b"\r\n"
    body = part("audio", chunk, "voice.wav", "audio/wav") + part("session", sid) + part("language", "auto") + part("lang", lang) + f"--{b}--\r\n".encode()
    req = urllib.request.Request("http://localhost:8000/api/guard/chunk", body, {"Content-Type": f"multipart/form-data; boundary={b}", "X-User": "simtest" + "a" * 24})
    try: return json.load(urllib.request.urlopen(req, timeout=60))
    except urllib.error.HTTPError as e: sys.exit(f"HTTP {e.code}: {e.read().decode()[:200]}")

for i, off in enumerate(range(0, len(frames), step)):
    seg = frames[off:off + step]
    if len(seg) < rate * ch * width:   # drop a tail under 1 s
        continue
    buf = io.BytesIO(); o = wave.open(buf, "wb"); o.setnchannels(ch); o.setsampwidth(width); o.setframerate(rate); o.writeframes(seg); o.close()
    t = time.time(); r = post(buf.getvalue()); dt = time.time() - t
    print(f"chunk {i+1} @{i*CH:>3}s  level={r['level']:5} score={r['score']:>3} cues={','.join(r['cues']) or '-':40} {dt:.1f}s  judged={r['judged']}")
    print(f"        heard: {r['heard'][:110]}")
    if len(sys.argv) > 3 and sys.argv[3] == "realtime":   # pace the pieces like a live call: one every 4 s
        time.sleep(max(0, CH - dt))
    if r["level"] == "red":
        print("        RED ->", r["headline"], "| family:", r["family"]); break
urllib.request.urlopen(urllib.request.Request("http://localhost:8000/api/guard/end", f"session={sid}".encode(), {"Content-Type": "application/x-www-form-urlencoded", "X-User": "simtest" + "a" * 24}))
