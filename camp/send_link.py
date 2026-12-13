#!/usr/bin/env python3
"""WhatsApp the day's Kids Camp photo link (for the owner and the camp coordinator).

    python3 camp/send_link.py status
    python3 camp/send_link.py send --date 14.12.2026 --link https://drive.google.com/... --to 5076... --to 5076...

Same gateway and credentials as stories/wa.py (Green-API, from the environment).
Phone numbers come in as arguments, never stored in this public repository.
A recipient who already got this link in the last 24 hours is skipped, so a
repeated run never sends the same link twice. Credentials never appear in output.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "stories"))
from wa import call, creds, _text  # noqa: E402


def message(date, link):
    return (f"📸 SHOKOGI Kids Camp · {date}\n"
            "התמונות של היום, לצפייה ולהורדה:\n"
            "Today's photos, to view and download:\n"
            f"{link}")


def chat_id(number):
    digits = re.sub(r"\D", "", number)
    if len(digits) < 8:
        raise SystemExit(json.dumps({"ok": False, "error": "bad phone number"}))
    return digits + "@c.us"


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    s = sub.add_parser("send")
    s.add_argument("--date", required=True)
    s.add_argument("--link", required=True)
    s.add_argument("--to", action="append", required=True)
    a = ap.parse_args()
    ident, token, base, _ = creds()

    if a.cmd == "status":
        st = call(f"{base}/waInstance{ident}/getStateInstance/{token}")
        print(json.dumps({"ok": (st or {}).get("stateInstance") == "authorized",
                          "state": (st or {}).get("stateInstance")}))
        return

    try:
        sent_before = call(f"{base}/waInstance{ident}/lastOutgoingMessages/{token}?minutes=1440") or []
    except Exception as e:
        sent_before, journal_error = [], str(e)
    else:
        journal_error = ""
    results = []
    for number in a.to:
        cid = chat_id(number)
        if any(m.get("chatId") == cid and a.link in _text(m) for m in sent_before):
            results.append({"to": cid.split("@")[0][-4:], "result": "already sent"})
            continue
        try:
            body = json.dumps({"chatId": cid, "message": message(a.date, a.link)}).encode("utf-8")
            r = call(f"{base}/waInstance{ident}/sendMessage/{token}", body, "application/json")
            results.append({"to": cid.split("@")[0][-4:], "result": "sent", "id": (r or {}).get("idMessage")})
        except Exception as e:
            results.append({"to": cid.split("@")[0][-4:], "result": "failed", "error": str(e)})
    ok = all(r["result"] in ("sent", "already sent") for r in results)
    out = {"ok": ok, "results": results}
    if journal_error:
        out["journal_error"] = journal_error
    print(json.dumps(out, ensure_ascii=False))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
