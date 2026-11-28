"""Device question protocol checks, run with tools/dev.py run."""

import time

import app

m = app.main
sent = []
real_send = m.link.send
try:
    m.link.send = sent.append
    d = m.Decision({"r": "R", "k": "q", "q": [
        {"p": "Two distinct original answers have the same display label",
         "o": ["cafe", "cafe"]}]}, time.ticks_ms())
    d.cur = 1
    m.decisions[d.rid] = d
    m.question(d, True)
    assert sent[-1]["oi"] == [[1]]
    assert "o" not in sent[-1], "display strings must never identify an answer"
    assert m.popup[0] == "SENDING", "a USB write is not a successful reply"
    m.handle({"t": "ack", "rid": "unrelated", "ok": True})
    assert m.popup[0] == "SENDING"
    m.handle({"t": "ack", "rid": "R", "ok": False, "m": "not delivered"})
    assert m.popup[0] == "FAILED" and not d.sent
    d.cur = 1
    m.question(d, True)
    m.handle({"t": "ack", "rid": "R", "ok": True})
    assert m.popup[0] == "SENT" and d.sent == "sent"

    p = m.Decision({"r": "P", "k": "p", "h": "Bash"}, time.ticks_ms())
    m.decisions[p.rid] = p
    m.send_decision(p, True)
    assert m.popup[0] == "SENDING"
    m.check_reply_timeout(time.ticks_add(time.ticks_ms(), m.REPLY_TIMEOUT_MS + 1))
    assert m.popup[0] == "UNKNOWN" and p.sent == "unknown"
    print("RESULT PASS: option indices, sending/ack/failure/timeout reply states")
finally:
    m.link.send = real_send
