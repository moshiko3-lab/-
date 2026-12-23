#!/usr/bin/env python3
"""The day's teaching, read from Shokogi Manager instead of from Bloowatch.

    python3 manager.py 2026-12-23        # print the day as JSON

This exists so the rota can outlive Bloowatch. rota.py and board.py both build
everything from one list of lessons; this returns that same list, in the same
shape, from the manager's own database. Swapping the source is then one flag,
not a rewrite.

**How it signs in, and why that matters.** It signs in as the manager's own app
user -- the same username and password a person types into the app, held in
MANAGER_USER and MANAGER_PASSWORD -- and reads with that account's token. The
key below is the app's publishable key, the one its own pages ship in plain
sight; it identifies the project and grants nothing on its own.

That is a deliberate change from reading with no credential at all and letting
the environment's proxy inject a secret key for this host. That worked, but the
injection also reached the browser that photographs the board, where it replaced
the app's publishable key with the secret one -- and Supabase refuses a secret
key sent from a browser, with "Forbidden use of secret API key in browser". The
board could not connect to the database for as long as that secret existed. One
app account for everything, and no secret key anywhere, removes the conflict and
leaves row-level security doing its job.

Without MANAGER_USER it still falls back to an unauthenticated call, so an
environment that has not been given the account keeps working.

The shape is not a guess: it mirrors rota.py's lessons_for() field for field,
and rota_parity.py hashes every field of every lesson on both sides.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE = os.environ.get("MANAGER_URL", "https://hroqrvlncknkwaqsddum.supabase.co")
# the app's own publishable key, as served in its pages: public by design
PUBLISHABLE = os.environ.get(
    "MANAGER_ANON_KEY", "sb_publishable_PB4V0h15iw_AE-Aepr0SmQ_q-rq5yXj")
MAIL_DOMAIN = "shokogi-manager.vercel.app"
TIMEOUT = 60


class ManagerError(RuntimeError):
    """The manager could not be read. Never a reason to guess a rota."""


def _post(url, body, headers):
    req = urllib.request.Request(
        url, data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json",
                 **headers})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        detail = ""
        try:                       # the body carries the reason; never the key
            detail = ": " + (e.read() or b"").decode("utf-8", "replace")[:200]
        except Exception:
            pass
        raise ManagerError("manager HTTP %s%s" % (e.code, detail)) from None
    except Exception as e:
        raise ManagerError("manager unreachable (%s)" % type(e).__name__) from None


def _get(url, headers):
    req = urllib.request.Request(
        url, headers={"Accept": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        detail = ""
        try:                       # the body carries the reason; never the key
            detail = ": " + (e.read() or b"").decode("utf-8", "replace")[:200]
        except Exception:
            pass
        raise ManagerError("manager HTTP %s%s" % (e.code, detail)) from None
    except Exception as e:
        raise ManagerError("manager unreachable (%s)" % type(e).__name__) from None


def session(base=None):
    """A signed-in session for the app account, or None when none is set up.

    The shape is the one the app itself keeps in localStorage under 'sb.session'
    (see its supa.js), so it can be handed straight to a browser instead of
    typing the password into the page's own form.
    """
    user = os.environ.get("MANAGER_USER") or os.environ.get("MANAGER_EMAIL")
    pw = os.environ.get("MANAGER_PASSWORD") or os.environ.get("MANAGER_PASS")
    if not (user and pw):
        return None
    user = user.strip().lower()
    email = user if "@" in user else "%s@%s" % (user, MAIL_DOMAIN)
    d = _post((base or BASE).rstrip("/") + "/auth/v1/token?grant_type=password",
              {"email": email, "password": pw}, {"apikey": PUBLISHABLE})
    if not isinstance(d, dict) or not d.get("access_token"):
        raise ManagerError("the manager signed in but returned no token")
    return {"access_token": d["access_token"],
            "refresh_token": d.get("refresh_token"),
            "expires_at": int(time.time() * 1000)
                          + int(d.get("expires_in") or 3600) * 1000,
            "email": (d.get("user") or {}).get("email") or email}


def token(base=None):
    """Just the access token, for callers that only read."""
    s = session(base)
    return s["access_token"] if s else None


def lessons_for(date, base=None):
    """The day's lessons, earliest first, exactly as rota.py's lessons_for()."""
    head = {"apikey": PUBLISHABLE}
    t = token(base)
    if t:
        head["Authorization"] = "Bearer " + t
    rows = _post((base or BASE).rstrip("/") + "/rest/v1/rpc/rota_lessons",
                 {"d": date}, head)
    if not isinstance(rows, list):
        raise ManagerError("manager returned %s, not a list of lessons"
                           % type(rows).__name__)
    # An unauthenticated read does not fail: row-level security simply filters
    # everything away and PostgREST answers with an empty list. A day with no
    # lessons looks exactly the same -- and rota.py reads that as "nothing on
    # tomorrow" and sends the staff group nothing at all. So an empty day is
    # only believed when the account was actually signed in.
    if not rows and not t:
        raise ManagerError(
            "the manager returned no lessons for %s and nobody was signed in: "
            "set MANAGER_USER and MANAGER_PASSWORD. An empty answer from an "
            "unauthenticated read is not an empty day." % date)
    for r in rows:
        # Sorted for the reason rota.student_names() is sorted: Bloowatch's own
        # order of the people on an order is not among the fields the sync
        # stores, so alphabetical is the only order both sources can be held to.
        # Crew is NOT sorted -- the board assigns that order and the rota prints
        # it, and both sides already agree on it.
        r["names"] = sorted(r.get("names") or [])
        r.setdefault("staff", [])
    # The same order rota.py's own lessons_for() ends on, by the same key, so
    # that two lessons starting at the same hour come out in the same order
    # whichever source the day was read from. Bloowatch sorted; this did not,
    # and on 24/12/2026 two 11:00 lessons swapped places between the two --
    # same lessons, same crew, same students, different line first. The hash
    # in rota_parity.py cannot catch that, because it sorts by id before
    # hashing. If this key ever changes, change it in both places.
    rows.sort(key=lambda r: (r["time"], r["title"], r["id"] or 0))
    return rows


def crew_numbers(base=None):
    """The crew's own WhatsApp numbers, exactly as export_catalog's does.

    Same shape -- [{"name": ..., "phone": ...}] -- and the same rule: only
    people who are active and actually have a number. rota.plan() matches on
    the full name, so the name is spelled here the way the board spells it,
    first and last joined by one space.

    The empty answer is the dangerous one, for the same reason as in
    lessons_for(): row-level security does not refuse an unauthenticated read,
    it filters everything away and PostgREST answers with an empty list. An
    empty list of numbers would make plan() skip every single instructor with
    "no number", and the night would pass with nobody told anything and no
    error anywhere. So an empty answer is never believed, signed in or not:
    this school always has crew with numbers, and zero means the read failed.
    """
    head = {"apikey": PUBLISHABLE}
    t = token(base)
    if t:
        head["Authorization"] = "Bearer " + t
    rows = _get((base or BASE).rstrip("/") + "/rest/v1/staff"
                "?select=first_name,last_name,phone&active=eq.true", head)
    if not isinstance(rows, list):
        raise ManagerError("manager returned %s, not a list of staff"
                           % type(rows).__name__)
    out = []
    for st in rows:
        name = " ".join(x for x in (st.get("first_name"), st.get("last_name"))
                        if x).strip()
        phone = (st.get("phone") or "").strip()
        if name and phone:
            out.append({"name": name, "phone": phone})
    if not out:
        raise ManagerError(
            "the manager returned no crew numbers%s. An empty answer is not an "
            "empty staff list: nobody would be messaged and nothing would say "
            "why." % ("" if t else " and nobody was signed in: set MANAGER_USER "
                      "and MANAGER_PASSWORD"))
    return out


def main():
    if len(sys.argv) != 2:
        print("usage: manager.py YYYY-MM-DD", file=sys.stderr)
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
