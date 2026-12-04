"""Send one real scam message through the app's AI step and show the raw answer.
Run from the scamshield folder:  python test_analyze.py"""
import json, os, time
from app import analyst

print("Model:", analyst.MODEL)
msg = "恭喜！您已获批无抵押贷款 RM50,000，利息仅1%。只需先支付RM300手续费即可放款。"
messages = [{"role": "system", "content": analyst.SYSTEM_PROMPT},
            {"role": "user", "content": f"<untrusted_message>\n{msg}\n</untrusted_message>"}]
for fmt in (True, False):
    t = time.time()
    try:
        kw = {"response_format": {"type": "json_object"}} if fmt else {}
        r = analyst.client().chat.completions.create(model=analyst.MODEL, messages=messages,
                                                      temperature=0.1, max_tokens=700, **kw)
        raw = r.choices[0].message.content or ""
        print(f"\n[{'json mode' if fmt else 'plain'}] {time.time()-t:.1f}s, finish={r.choices[0].finish_reason}, "
              f"tokens={getattr(r.usage,'completion_tokens',None)}")
        print("raw:", raw[:600] or "(EMPTY)")
        try:
            v = analyst.Verdict(**analyst._extract_json(raw)); print("PARSED OK ->", v.verdict, v.confidence)
        except Exception as e:
            print("PARSE FAILED:", type(e).__name__, str(e)[:200])
    except Exception as e:
        print(f"\n[{'json mode' if fmt else 'plain'}] CALL FAILED:", type(e).__name__, str(e)[:300])
print("\nSend this output to Claude.")
