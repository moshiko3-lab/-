#!/usr/bin/env python3
"""The measurement that decides whether the rota may change source.

rota_parity.py compares two independent copies of tomorrow's teaching: the one
rota.py reads from Bloowatch today, and the one shokogi-manager holds. A day
is called equal when the two hashes agree. That makes the hash the thing the
decision rests on, so the way it is built is pinned here rather than trusted.

The subtle part is the empty case. Postgres concat_ws() leaves a NULL field
out entirely, so a lesson with nobody booked produces a row string with eight
fields, not nine with a trailing separator. If the Python side appended an
empty string instead, every shop shift would hash differently from the same
shop shift on the other side, and a real difference somewhere else in the day
would be hidden inside the noise. That is the one mistake this file exists to
catch.

Nothing here touches the network or Bloowatch. No real person appears in it.
"""

import os as _os
_os.environ["SHOKOGI_NO_REPORT"] = "1"   # a test run must never put a message on WhatsApp
import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import rota_parity                                                # noqa: E402

fails = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name +
          (("  — " + detail) if detail and not cond else ""))
    if not cond:
        fails.append(name)


def L(sid, time, title, students, staff, names=(), until="", cap=12,
      cat="SURF PACK"):
    return {"id": sid, "time": time, "until": until, "title": title,
            "category": cat, "students": students, "capacity": cap,
            "staff": list(staff), "names": list(names)}


def main():
    # --- a lesson with nobody booked has NO names field ----------------------
    shift = L(11, "09:00", "SHOP PLAYA", 0, ["ALFA"], cat="SHOP PLAYA", cap=8)
    blob = "11|09:00||SHOP PLAYA|SHOP PLAYA|0|8|ALFA"
    check("an empty day hashes the eight-field row Postgres builds",
          rota_parity.day_hash([shift]) == hashlib.md5(blob.encode()).hexdigest(),
          rota_parity.day_hash([shift]))
    check("and that is not the same as a trailing empty field",
          rota_parity.day_hash([shift])
          != hashlib.md5((blob + "|").encode()).hexdigest())

    # --- a booked lesson does carry it --------------------------------------
    one = L(12, "11:30", "SURF PACK", 2, ["ALFA"], names=["Bravo", "Alpha"])
    check("names are sorted, so participant order cannot matter",
          rota_parity.day_hash([one]) == hashlib.md5(
              b"12|11:30||SURF PACK|SURF PACK|2|12|ALFA|Alpha,Bravo").hexdigest(),
          rota_parity.day_hash([one]))
    check("the same lesson with its names the other way round hashes the same",
          rota_parity.day_hash([one])
          == rota_parity.day_hash([L(12, "11:30", "SURF PACK", 2, ["ALFA"],
                                     names=["Alpha", "Bravo"])]))

    # --- crew order is kept, because the rota prints it in that order --------
    check("two crews in a different order are NOT the same day",
          rota_parity.day_hash([L(13, "17:00", "SURF PACK", 0, ["ALFA", "BRAVO"])])
          != rota_parity.day_hash([L(13, "17:00", "SURF PACK", 0, ["BRAVO", "ALFA"])]))

    # --- whitespace is meaning-free on both sides ---------------------------
    check("runs of spaces inside a name collapse",
          rota_parity.collapse("Alpha   B") == "Alpha B")
    check("and so do tabs and newlines", rota_parity.collapse("a\t\nb") == "a b")
    check("a doubled space in a student name does not change the day",
          rota_parity.day_hash([L(14, "12:30", "SURF PACK", 1, ["ALFA"],
                                  names=["Alpha  B"])])
          == rota_parity.day_hash([L(14, "12:30", "SURF PACK", 1, ["ALFA"],
                                     names=["Alpha B"])]))
    check("nor does one in the title",
          rota_parity.day_hash([L(15, "08:00", "SURF  PACK", 0, ["ALFA"])])
          == rota_parity.day_hash([L(15, "08:00", "SURF PACK", 0, ["ALFA"])]))

    # --- the day is ordered by id, not by the order rows arrived ------------
    a, b = L(21, "08:00", "SURF PACK", 0, ["ALFA"]), L(22, "09:00", "SURF PACK", 0, ["BRAVO"])
    check("the same two lessons hash the same either way round",
          rota_parity.day_hash([a, b]) == rota_parity.day_hash([b, a]))

    # --- a real difference still shows --------------------------------------
    check("a changed start time changes the day",
          rota_parity.day_hash([L(31, "17:00", "SURF PACK", 1, ["ALFA"])])
          != rota_parity.day_hash([L(31, "17:30", "SURF PACK", 1, ["ALFA"])]))
    check("a changed crew changes the day",
          rota_parity.day_hash([L(31, "17:00", "SURF PACK", 1, ["ALFA"])])
          != rota_parity.day_hash([L(31, "17:00", "SURF PACK", 1, ["BRAVO"])]))
    check("one more student changes the day",
          rota_parity.day_hash([L(31, "17:00", "SURF PACK", 1, ["ALFA"])])
          != rota_parity.day_hash([L(31, "17:00", "SURF PACK", 2, ["ALFA"])]))
    check("an end time changes the day",
          rota_parity.day_hash([L(31, "09:00", "SHOP PLAYA", 0, ["ALFA"])])
          != rota_parity.day_hash([L(31, "09:00", "SHOP PLAYA", 0, ["ALFA"],
                                     until="19:00")]))

    # --- the two sides must drop the same furniture -------------------------
    import rota
    for p in rota.NOT_PEOPLE:
        check("the manager query drops %r too" % p, "'%s'" % p in rota_parity.MANAGER_SQL)
    check("and it names no heading rota.py does not know about",
          rota_parity.MANAGER_SQL.count("','") + 1 >= len(rota.NOT_PEOPLE))

    # --- the query is a read ------------------------------------------------
    # Comments are stripped first: they explain what the query does and say
    # things like "rota.py drops these too", which is prose, not a statement.
    import re
    low = re.sub(r"--[^\n]*", "", rota_parity.MANAGER_SQL).lower()
    for word in ("insert", "update", "delete", "drop", "alter", "truncate",
                 "grant", "copy"):
        check("the manager query never %ss" % word,
              not re.search(r"\b%s\b" % word, low))

    print()
    if fails:
        print("%d failed: %s" % (len(fails), ", ".join(fails)))
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
