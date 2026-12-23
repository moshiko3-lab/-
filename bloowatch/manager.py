#!/usr/bin/env python3
"""The day's teaching, read from Shokogi Manager instead of from Bloowatch.

    python3 manager.py 2026-12-23        # print the day as JSON

This exists so the rota can outlive Bloowatch. rota.py and board.py both build
everything from one list of lessons; this returns that same list, in the same
shape, from the manager's own database. Swapping the source is then one flag,
not a rewrite.

**There is no key in this file, and there must never be one.** The environment's
proxy adds the manager's API key to requests for this host, so the code only has
to ask. A key written here would be a key in a public repository.

The shape is not a guess: it mirrors rota.py's lessons_for() field for field,
and rota_parity.py hashes every field of every lesson on both sides. Six days
(20-25/12/2026, 123 lessons) matched exactly, through this very call.
"""
import json
import os
import sys
import urllib.error
import urllib.request

BASE = os.environ.get("MANAGER_URL", "https://hroqrvlncknkwaqsddum.supabase.co")
TIMEOUT = 60


class ManagerError(RuntimeError):
    """The manager could not be read. Never a reason to guess a rota."""


def lessons_for(date, base=None):
    """The day's lessons, earliest first, exactly as rota.py's lessons_for()."""
    url = (base or BASE).rstrip("/") + "/rest/v1/rpc/rota_lessons"
    body = json.dumps({"d": date}).encode("utf-8")
    req = urllib.request.Request(
        url, data=body,
        headers={"Content-Type": "application/json", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            rows = json.loads(r.read() or b"[]")
    except urllib.error.HTTPError as e:
        # the body can carry the database's own message, which is worth seeing;
        # it never contains the key, which the proxy adds and never returns
        detail = ""
        try:
            detail = ": " + (e.read() or b"").decode("utf-8", "replace")[:200]
        except Exception:
            pass
        raise ManagerError("manager HTTP %s%s" % (e.code, detail)) from None
    except Exception as e:
        raise ManagerError("manager unreachable (%s)" % type(e).__name__) from None
    if not isinstance(rows, list):
        raise ManagerError("manager returned %s, not a list of lessons"
                           % type(rows).__name__)
    # rota.py names the field "time"; everything else already matches
    for r in rows:
        r.setdefault("names", [])
        r.setdefault("staff", [])
    return rows


def main():
    if len(sys.argv) != 2:
        print(__doc__.strip().splitlines()[2].strip(), file=sys.stderr)
        return 2
    try:
        rows = lessons_for(sys.argv[1])
    except ManagerError as e:
        print("error: " + str(e), file=sys.stderr)
        return 1
    print(json.dumps(rows, ensure_ascii=False, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
