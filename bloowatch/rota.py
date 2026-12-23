#!/usr/bin/env python3
"""Tomorrow's teaching, per instructor and for the staff group.

    python3 rota.py                     # tomorrow, everything, printed
    python3 rota.py --date 2026-09-02
    python3 rota.py --who NAFTUL        # just one person's message
    python3 rota.py --group             # just the staff group's message

**This never sends anything.** It prints. Sending is a separate, deliberate
act through TimelinesAI, because a rota that goes out wrong reaches twelve
people at once and cannot be taken back.

Two things in the day are not lessons and are dropped: the all-day
"SHOKOGI - STAFF" placeholders, and anything assigned to one of the divider
records the board uses as section headings (INSTRUCTORS - FULL, - FREELANCE,
- ASSISTANTS, PHOTOGRAPHERS). They are furniture, not work, and a message
telling somebody they teach "SHOKOGI - STAFF at 06:00" would be read once and
then ignored for ever after.
"""
import argparse
import datetime as dt
import json
import os
import re
import sys

from daily_report import BloowatchError, login
from export_dataset import _get, _rows
from forecast_message import tides_for

SCHOOL = 127
PANAMA = dt.timezone(dt.timedelta(hours=-5))

# the board's section headings, which are staff records with no person behind
# them. Anything assigned to one of these is a placeholder.
NOT_PEOPLE = ("INSTRUCTORS -", "PHOTOGRAPHERS", "SHOKOGI - STAFF")

HEB_DOW = ["שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת", "ראשון"]
EN_DOW = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday",
          "Saturday", "Sunday"]


def tomorrow():
    return (dt.datetime.now(PANAMA).date() + dt.timedelta(days=1)).isoformat()


def student_names(attendants):
    """Who is actually coming, in words an instructor can use on the beach.

    Bloowatch numbers the people on an order -- "P1 mica m", "P2 ibai a" --
    so the prefix is stripped: the instructor needs the name, not its index.

    A group booked under one name arrives as twelve of it ("P1 young guns sep
    26" through "P14"), so identical names collapse to one. Twelve repeats of
    the same words is not twelve pieces of information, and a message that
    long stops being read.

    Sorted, and that is a deliberate loss. Bloowatch has an order of its own --
    the order the people sit on the order -- and the manager cannot reproduce
    it: that order lives in Bloowatch's attendants array and is not among the
    fields the sync stores. So the only order the two sources can both be held
    to is the one neither of them chose. Alphabetical, on the four names a
    message ever prints, costs nothing a reader would miss, and it is what
    makes the same day read identically whichever source built it.
    """
    out = []
    for a in attendants or []:
        nm = " ".join(((a.get("first_name") or "") + " " +
                       (a.get("last_name") or "")).split())
        nm = re.sub(r"^P\d+\s+", "", nm).strip().title()
        if nm and nm not in out:
            out.append(nm)
    return sorted(out)


def _is_placeholder(name):
    up = (name or "").upper()
    return any(up.startswith(p) or p in up for p in NOT_PEOPLE)


def _end(raw, duration):
    """When it finishes, worked out from Bloowatch's duration field.

    A lesson is an hour and everyone knows it, so its start time says
    everything. A shop shift is not: on the board it is a bar running from
    nine to seven, and a rota that prints only "09:00" for it tells the
    person on it almost nothing. So the end time is kept only for the
    things that last longer than an hour.
    """
    try:
        start = dt.datetime.strptime(raw, "%a, %d %b %Y %H:%M:%S")
        h, m, s = (int(p) for p in str(duration).split(":"))
    except (ValueError, TypeError, AttributeError):
        return ""
    if (h, m) <= (1, 0):
        return ""
    return (start + dt.timedelta(hours=h, minutes=m,
                                 seconds=s)).strftime("%H:%M")


def lessons_for(session, base, date, sid=SCHOOL):
    """The day's actual teaching, earliest first."""
    rows = _rows(_get(session, base, f"/schools/{sid}/sessions/", date=date,
                      offset=0, limit=200, ordering="starting_time"))
    cats = {c["id"]: c.get("name") for c in
            _rows(_get(session, base, f"/schools/{sid}/categories/",
                       show_archived="false"))}
    out = []
    for x in rows:
        if x.get("all_day_event"):
            continue
        cat = cats.get(x.get("category")) or ""
        title = (x.get("name") or cat or "").strip()
        if _is_placeholder(cat) or _is_placeholder(title):
            continue
        crew = []
        for a in (x.get("assigned") or []):
            nm = " ".join(y for y in (a.get("first_name"), a.get("last_name"))
                          if y).strip()
            if nm and not _is_placeholder(nm):
                crew.append(nm)
        if not crew:
            continue
        raw = (x.get("starting_time") or "")[:25].strip()
        try:
            when = dt.datetime.strptime(raw, "%a, %d %b %Y %H:%M:%S").strftime("%H:%M")
        except ValueError:
            continue
        out.append({"id": x.get("id"),
                    "time": when, "until": _end(raw, x.get("duration")),
                    "title": title, "category": cat,
                    "students": len(x.get("attendants") or []),
                    "names": student_names(x.get("attendants")),
                    "capacity": x.get("max_attendants") or 0,
                    "staff": crew})
    # (time, title, id): the id is what makes two lessons at the same hour come
    # out in the same order every day, and the same order whichever source the
    # rota was built from. Without it the order follows whatever the planner
    # happened to return, which differs between Bloowatch and the manager.
    # manager.lessons_for() ends on this same key for that reason; the two must
    # be changed together or the sources drift apart again.
    out.sort(key=lambda r: (r["time"], r["title"], r["id"] or 0))
    return out


def by_person(lessons):
    who = {}
    for l in lessons:
        for name in l["staff"]:
            who.setdefault(name, []).append(l)
    return who


def _students(n, lang):
    """Nobody booked is said by saying nothing.

    A shop shift has no students by design, and "0 students" on it reads like
    a fault. An empty lesson is better shown by the absence of a number than
    by a zero somebody has to interpret at eleven at night.
    """
    if not n:
        return ""
    if lang == "en":
        return "1 student" if n == 1 else "%d students" % n
    if n == 1:
        return "תלמיד אחד"
    return "%d תלמידים" % n


MANY = 4


def _who(l, lang):
    """The students by name, while naming them still tells you something.

    One name is the whole point of the message: an instructor walking down to
    the beach wants to know who they are meeting. Four is still a class you
    can picture. Past that it is a list, and a list of strangers' names is
    worse than the number -- so above four the count carries it alone.
    """
    names = l.get("names") or []
    if not names or len(names) > MANY:
        return ""
    return ", ".join(names)


def _when(l):
    """The hours the thing occupies: a span when it has one, else the start."""
    return "%s-%s" % (l["time"], l["until"]) if l.get("until") else l["time"]


# What the school calls an ordinary surf lesson on its own price list. It is
# the right name for a product and no information at all on a rota: almost
# everything on the board is one, so printing it on every line is a word
# everybody has to read past to reach the part that differs.
GENERIC = ("SURF PACK", "SURF LESSON")


def short(title):
    """A booking's name with the filing and the boilerplate left off it.

    Bloowatch names a private course after the year and the customer --
    "CLASS 2024 - jim van weperen" -- which is the right name for a record
    and nothing anybody needs on a rota: the people turning up are named
    beside it, and their names are what the instructor is looking for. The
    plain surf lesson is named after the product, which says even less. Both
    drop out, and the booking is known by who is coming to it.
    """
    t = " ".join((title or "").split())
    if t.upper() in GENERIC:
        return ""
    if re.match(r"^(CLASS|COURSE)\b[\s\-–]*\d{2,4}\b", t, re.I):
        return ""
    return t


def _line(l, lang, sep=" · "):
    """Naming the students already says how many there are.

    "SURF PACK · תלמיד אחד · Mica M" spends three words to say what "Mica M"
    says in one, and the Hebrew island in the middle of a Latin line is what
    makes the message wrap badly on a phone. The count is what is left when
    the names are too many to print, and the product name is what is left
    when there is nobody to name.
    """
    bits = [short(l["title"]), _who(l, lang) or _students(l["students"], lang)]
    out = sep.join(x for x in bits if x)
    return out or l["title"]


DAY_START, DAY_END = 5 * 60, 20 * 60


def tide_lines(date, lang="he"):
    """The day's tide, for the people who have to teach in it.

    Only the peaks somebody could actually be standing in the water for: a
    low at half past midnight is a real low and no use to anybody reading a
    rota, and printing it just makes the two that matter harder to find.
    """
    t = tides_for(date)
    if not t:
        return []

    def peaks(key):
        out = []
        for p in t.get(key) or []:
            h, m = p["t"].split(":")
            if DAY_START <= int(h) * 60 + int(m) <= DAY_END:
                out.append("%s (%.1f %s)" % (p["t"], float(p["m"]),
                                             "m" if lang == "en" else "מ׳"))
        return out

    high, low = peaks("highs"), peaks("lows")
    if not high and not low:
        return []
    words = (("High tide", "Low tide") if lang == "en"
             else ("גאות", "שפל"))
    out = []
    if high:
        out.append("🌊 *%s* %s" % (words[0], " · ".join(high)))
    if low:
        out.append("🏖 *%s* %s" % (words[1], " · ".join(low)))
    return out


# WhatsApp picks a line's direction from its first strong letter. Ours start
# with a digit, which is neither, so the whole bubble inherits the Hebrew of
# the heading and every line flips: "09:00-19:00 SHOP PLAYA — Moshiko" comes
# out with the hour stranded on the far side of the name. A left-to-right
# mark at the head of each line pins the line the way it is written, and the
# Hebrew words inside it still lay themselves out right-to-left.
LTR = "\u200e"


def ltr(lines):
    return "\n".join((LTR + x) if x else x for x in lines)


def _heading(date, lang):
    d = dt.date.fromisoformat(date)
    if lang == "en":
        return "%s %d/%d" % (EN_DOW[d.weekday()], d.day, d.month)
    return "יום %s %d/%d" % (HEB_DOW[d.weekday()], d.day, d.month)


def _enjoy(first, lang, who=None):
    """Enjoy it, in the one wording that fits whoever is reading it."""
    return "Enjoy it 🤙" if lang == "en" else "חופש נעים 🤙"


def personal(name, lessons, date, lang="he", off=False, who=None):
    """One instructor's own day. Written so it can be read at a glance in bed.

    Somebody with nothing tomorrow is told so plainly rather than left to
    wonder whether the message failed to arrive -- and a day the planner
    has actually marked off is said as such, because "no lessons" and "your
    day off" are not the same news.
    """
    first = (name or "").split()[0].title()
    when = _heading(date, lang)
    if not lessons:
        if off:
            if lang == "en":
                return ltr(["Hey %s 👋" % first, "",
                            "*Your day off: %s* 🌴" % when, "",
                            _enjoy(first, lang, who)])
            return ltr(["היי %s 👋" % first, "",
                        "*יום החופש שלך: %s* 🌴" % when, "",
                        _enjoy(first, lang, who)])
        if lang == "en":
            return ltr(["Hey %s 👋" % first, "",
                        "Nothing on your schedule for %s." % when, "",
                        _enjoy(first, lang, who)])
        return ltr(["היי %s 👋" % first, "",
                    "אין לך שיעורים ב%s." % when, "",
                    _enjoy(first, lang, who)])

    L = []
    if lang == "en":
        L.append("Hey %s 👋" % first)
        L.append("")
        L.append("*Your schedule for %s:*" % when)
    else:
        L.append("היי %s 👋" % first)
        L.append("")
        L.append("*הלו״ז שלך ל%s:*" % when)
    L.append("")
    for l in lessons:
        L.append("*%s* · %s" % (_when(l), _line(l, lang)))
    tide = tide_lines(date, lang)
    if tide:
        L.append("")
        L.extend(tide)
    L.append("")
    L.append("Have a good one 🤙" if lang == "en" else "בהצלחה 🤙")
    return ltr(L)


BOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "whatsapp.json")


def _book():
    with open(BOOK, encoding="utf-8") as f:
        return json.load(f)


def speaks(name, book=None):
    """The language this person reads the school's messages in."""
    book = book or _book()
    english = {n.strip().upper()
               for n in ((book.get("english") or {}).get("names") or [])}
    up = name.strip().upper()
    return "en" if (up in english or up.split()[0] in english) else "he"


def crew_numbers(source=None):
    """The crew's WhatsApp numbers, from whichever source the rota reads.

    The switch lives here, not in the five routines that send messages, so the
    numbers move with the schedule in one step instead of one script at a time.
    ROTA_SOURCE picks the side, exactly as it does for the lessons.

    While Bloowatch is still alive it stays as a fallback, and a loud one: a
    silent fall back to Bloowatch would hide the very failure these weeks of
    checking exist to catch, and the evening would look healthy while the
    manager was unreadable. The warning goes to stderr, where every routine's
    report picks it up. Once Bloowatch is closed, delete the fallback -- there
    will be nothing to fall back to, and the error is then the right answer.
    """
    src = source or os.environ.get("ROTA_SOURCE", "bloowatch")
    if src == "manager":
        import manager
        try:
            return manager.crew_numbers()
        except manager.ManagerError as e:
            print("warning: the manager's crew numbers could not be read (%s) "
                  "— falling back to Bloowatch for the numbers only" % e,
                  file=sys.stderr)
    from export_catalog import crew_numbers as bloowatch_numbers
    return bloowatch_numbers()


def plan(write, names, numbers=None, book=None):
    """Who each message goes to, built by `write(name, lang)`.

    Every rule about who may be written to lives here rather than in the
    routine that calls it. That is the point: a rule written in a prompt is
    re-read by a different reader every night and drifts, and the failure it
    drifts into -- one instructor's rota arriving on another instructor's
    phone -- is not one you can take back. Matching is on the full name as
    Bloowatch spells it, never a prefix, for the same reason.

    Returns (sends, skipped). Nothing here sends anything; send.py does that.
    """
    book = book or _book()
    if numbers is None:
        numbers = crew_numbers()
    phone = {c["name"].strip().upper(): c["phone"] for c in numbers}

    npm = (book.get("no_personal_message") or {})
    quiet = {n.strip().upper() for n in (npm.get("names") or [])}
    sender = ((npm.get("yuval") or {}).get("name") or "").strip().upper()

    sends, skipped = [], []
    for name in sorted(names):
        up = name.strip().upper()
        if sender and up == sender:
            skipped.append({"name": name, "why": "this is the sending number"})
            continue
        if up in quiet or up.split()[0] in quiet:
            skipped.append({"name": name, "why": "no_personal_message"})
            continue
        if up not in phone:
            # Never guess. A number invented to fill a gap reaches somebody.
            skipped.append({"name": name, "why": "no number in %s"
                            % os.environ.get("ROTA_SOURCE", "bloowatch")})
            continue
        lang = speaks(name, book)
        text = write(name, lang)
        if not text:
            continue
        sends.append({"name": name, "phone": phone[up],
                      "lang": lang, "text": text})
    return sends, skipped


def starting_between(lessons, lo, hi, now=None):
    """Lessons starting between lo and hi minutes from now.

    The window matters more than it looks. A reminder that fires on an
    overlapping window sends the same lesson twice, and one that fires on a
    window with a gap in it silently skips a lesson nobody then turns up to.
    So the caller steps the window by exactly its own width: (35, 65] every
    half hour covers every minute of the day once and only once.

    The width is the gap between runs, and the gap is what decides how close
    to fifty minutes anybody actually gets. Hourly runs cannot do it: a run
    that is fifty minutes before the o'clock lessons is eighty minutes before
    the half-past ones, and no choice of window closes a thirty-minute spread
    that the cadence itself creates. Two runs an hour does close it. The
    reminder routines fire at ten and forty past -- a fixed minute is honoured
    exactly, unlike the minute-zero schedules the scheduler anchors and drifts
    -- so a nine o'clock lesson is caught by the 08:10 run and a half nine by
    the 08:40 one, both of them fifty minutes out.

    Before this the window was (45, 105] on one hourly run, and the owner read
    a reminder at 07:22 for a nine o'clock start.
    """
    now = now or dt.datetime.now(PANAMA)
    out = []
    for l in lessons:
        h, m = l["time"].split(":")
        start = now.replace(hour=int(h), minute=int(m), second=0, microsecond=0)
        ahead = (start - now).total_seconds() / 60.0
        if lo < ahead <= hi:
            out.append(l)
    return out


# The board carries two kinds of thing, and only one of them is teaching.
# The shop and the rental desk are on it because somebody has to be there,
# but calling a ten-hour shop day "your lesson" reads as a machine that never
# looked at what it was sending -- and the person on the shift stops reading
# the next one. board.py already sorts them by these words for its colours.
SHIFT_WORDS = ("SHOP", "TIENDA", "STORE", "RENTAL", "ALQUILER")


def is_shift(l):
    up = ((l.get("title") or "") + " " + (l.get("category") or "")).upper()
    return any(w in up for w in SHIFT_WORDS)


def remind(name, lessons, lang="he"):
    """The nudge an hour or so before. Says the hour, never "in an hour".

    The window it fires in is wider than the words "in an hour" would be, and
    an instructor who reads "in an hour" at 08:15 for a nine o'clock lesson
    stops trusting the next one. The time itself is always true.

    A shift is named as a shift, and printed with the hours it runs: "09:00"
    alone for a day that ends at seven tells the person on it almost nothing.
    """
    if not lessons:
        return ""
    first = (name or "").split()[0].title()
    shift = all(is_shift(l) for l in lessons)
    L = []
    if lang == "en":
        L.append("Hey %s 👋" % first)
        L.append("")
        L.append("*A reminder for your shift, please be there on time* 🤙"
                 if shift else
                 "*A reminder for your lesson, please be there on time* 🤙")
    else:
        L.append("היי %s 👋" % first)
        L.append("")
        L.append("*תזכורת למשמרת שלך, להגיע בזמן ולא לאחר* 🤙" if shift else
                 "*תזכורת לשיעור שלך, להגיע בזמן ולא לאחר* 🤙")
    L.append("")
    for l in lessons:
        L.append("*%s* · %s" % (_when(l), _line(l, lang)))
    return ltr(L)


def changes(before, after):
    """What moved between the rota that was sent and the rota as it stands.

    Keyed on the session's own id, so a lesson that shifts an hour is one
    change and not a cancellation plus a new booking -- an instructor reading
    "cancelled 09:00, added 10:00" has to work out for themselves that it is
    the same lesson, and at eleven at night they will get it wrong.

    Only what somebody would act on: a lesson appearing or disappearing from
    their day, moving, or being taken off them. A student joining a group of
    twelve is not worth waking anybody for.
    """
    was = {l["id"]: l for l in before if l.get("id") is not None}
    now = {l["id"]: l for l in after if l.get("id") is not None}
    out = []
    for sid, l in now.items():
        old = was.get(sid)
        if not old:
            out.append({"kind": "added", "lesson": l, "staff": set(l["staff"])})
            continue
        # A shift that now finishes at a different hour has moved as surely as
        # one that starts at a different hour. Older snapshots were written
        # before end times were kept, and comparing against a key they never
        # had would report the whole day as changed.
        moved = old["time"] != l["time"] or (
            "until" in old and old["until"] != l.get("until"))
        gained = set(l["staff"]) - set(old["staff"])
        lost = set(old["staff"]) - set(l["staff"])
        if moved:
            out.append({"kind": "moved", "lesson": l, "from": _when(old),
                        "staff": set(l["staff"]) | set(old["staff"])})
        if gained:
            out.append({"kind": "added", "lesson": l, "staff": gained})
        if lost:
            out.append({"kind": "off", "lesson": l, "staff": lost})
    for sid, old in was.items():
        if sid not in now:
            out.append({"kind": "cancelled", "lesson": old,
                        "staff": set(old["staff"])})
    return out


def change_lines(chg, lang="he", named=False):
    """Each change as one line somebody can act on.

    `named` is for the staff group, where "no longer yours" means nothing
    without a name attached -- the group needs to see the handover, while the
    person themselves already knows who they are.

    A move is written as the new time with the old one after it. An arrow
    between two times reads backwards in a right-to-left message, and a
    reader who takes it the wrong way turns up at the wrong hour.
    """
    out = []
    for c in chg:
        l = c["lesson"]
        what = _line(l, lang)
        who = ", ".join(sorted(n.split()[0].title() for n in c["staff"]))
        tail = (" — %s" % who) if named and who else ""
        if lang == "en":
            if c["kind"] == "added":
                out.append("➕ *%s* · %s%s" % (_when(l), what, tail))
            elif c["kind"] == "cancelled":
                out.append("❌ *%s* · %s — cancelled%s"
                           % (_when(l), what, (" (%s)" % who) if named else ""))
            elif c["kind"] == "moved":
                out.append("🕒 *%s* (was %s) · %s%s"
                           % (_when(l), c["from"], what, tail))
            else:
                out.append("➖ *%s* · %s — %s" % (
                    _when(l), what, ("off %s" % who) if named
                    else "no longer yours"))
        else:
            if c["kind"] == "added":
                out.append("➕ *%s* · %s%s" % (_when(l), what, tail))
            elif c["kind"] == "cancelled":
                out.append("❌ *%s* · %s — בוטל%s"
                           % (_when(l), what, (" (%s)" % who) if named else ""))
            elif c["kind"] == "moved":
                out.append("🕒 *%s* (היה %s) · %s%s"
                           % (_when(l), c["from"], what, tail))
            else:
                # the crew's names are in Latin letters, so the Hebrew prefix
                # needs the hyphen it would take before any foreign word
                out.append("➖ *%s* · %s — %s" % (
                    _when(l), what, ("ירד מ-%s" % who) if named
                    else "כבר לא אצלך"))
    return out


def update_group(chg, date, lang="he"):
    if not chg:
        return ""
    when = _heading(date, lang)
    head = ("*Schedule update for %s*" % when if lang == "en"
            else "*עדכון בלו״ז ל%s*" % when)
    return "\n".join([head, ""] + change_lines(chg, lang, named=True))


def update_personal(name, chg, date, lang="he"):
    """Only the changes that touch this person."""
    mine = [c for c in chg if name in c["staff"]]
    if not mine:
        return ""
    first = (name or "").split()[0].title()
    when = _heading(date, lang)
    if lang == "en":
        head = ["Hey %s 👋" % first, "",
                "*Your schedule for %s has changed:*" % when, ""]
        tail = ["", "Sorry for the late change 🤙"]
    else:
        head = ["היי %s 👋" % first, "",
                "*חל שינוי בלו״ז שלך ל%s:*" % when, ""]
        tail = ["", "מצטערים על השינוי המאוחר 🤙"]
    return "\n".join(head + change_lines(mine, lang) + tail)


def first_names_off(crew):
    """The first names the planner has marked away, as a set to test against."""
    return set(off_today(crew))


def off_today(crew):
    """Whoever the planner has marked away, first names only."""
    out = []
    for r in crew or []:
        if not r.get("off"):
            continue
        name = " ".join((r.get("name") or "").split())
        if name and not name.upper().startswith(("INSTRUCTORS", "PHOTOGRAPH",
                                                 "GUIDES", "UNASSIGN")):
            out.append(name.split()[0].title())
    return out


def off_lines(names, lang="he", who=None):
    """A word for the people who are off, by name.

    Worth the two lines: the rota is read by the whole crew, and being
    named in it on your day off is the difference between a list and a
    message from the school.

    "חופש נעים" and not "תהנה"/"תהני": Hebrew has to pick a gender to say
    enjoy, half this crew have names that do not say which -- Eden, Yuval,
    Shaked, Paz all go either way -- and the owner would rather one wording
    that fits everybody than a list of who is which. `who` is accepted so a
    caller can still pass a map, and ignored otherwise.
    """
    if not names:
        return []
    if lang == "en":
        return ["🌴 *%s* — enjoy your day off 🤙" % n for n in names]
    return ["🌴 *%s* — חופש נעים 🤙" % n for n in names]


def group(lessons, date, lang="he", crew=None):
    """The whole day for the staff group, in the order it happens."""
    when = _heading(date, lang)
    if not lessons:
        return ltr(["*Schedule %s*" % when, "", "Nothing booked yet."]
                   if lang == "en" else
                   ["*לו״ז %s*" % when, "", "אין עדיין שיעורים."])
    L = ["*Schedule %s*" % when if lang == "en" else "*לו״ז %s*" % when, ""]
    last = None
    for l in lessons:
        if last and l["time"] != last:
            L.append("")
        last = l["time"]
        who = ", ".join(n.split()[0].title() for n in l["staff"])
        inner = _who(l, lang) or _students(l["students"], lang)
        what = short(l["title"])
        if not what:
            what, inner = inner or l["title"], ""
        L.append("*%s* %s%s — %s" % (_when(l), what,
                                     (" (%s)" % inner) if inner else "", who))
    # the sign-off comes before the day-off lines and after the work: the
    # message is sent at seven in the evening, so it is closing today as
    # much as it is opening tomorrow
    L.append("")
    L.append("Thank you all for today, see you tomorrow 🫶" if lang == "en"
             else "תודה רבה לכולם על היום, נפגש מחר 🫶")

    # somebody can be marked off for part of a day and still teach in it.
    # Wishing them a good day off beside their own 09:30 lesson reads as a
    # mistake, so only the people with nothing on are wished one.
    working = {n.split()[0].title() for l in lessons for n in l["staff"]}
    off = off_lines([n for n in off_today(crew) if n not in working], lang)
    if off:
        L.append("")
        L.extend(off)
    tide = tide_lines(date, lang)
    if tide:
        L.append("")
        L.extend(tide)
    return ltr(L)


def _write_plan(path, write, names):
    """The plan file, and a summary of it on the screen.

    The file holds crew phone numbers, so it is written where it is used and
    never committed. What is printed is deliberately not the messages: the
    point of the file is that nothing is retyped between building a message
    and sending it, and a screenful of text to copy would put that straight
    back.
    """
    sends, skipped = plan(write, names)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(sends, f, ensure_ascii=False)
    for s in sends:
        print("%-18s %-4s %d chars" % (s["name"], s["lang"], len(s["text"])))
    for s in skipped:
        print("skipped %-18s %s" % (s["name"], s["why"]), file=sys.stderr)
    print("%d to send, %d skipped -> %s" % (len(sends), len(skipped), path))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--date", help="YYYY-MM-DD, default tomorrow in Panama")
    ap.add_argument("--source", choices=("bloowatch", "manager"),
                    default=os.environ.get("ROTA_SOURCE", "bloowatch"),
                    help="where the day is read from. Still bloowatch by "
                         "default: the two are compared every evening by "
                         "rota_parity.py, and the rota moves when the staff "
                         "group would not be able to tell, not before. "
                         "ROTA_SOURCE sets it for a whole routine.")
    ap.add_argument("--lang", choices=("he", "en"), default="he")
    ap.add_argument("--who", default="", help="only this person's message")
    ap.add_argument("--group", action="store_true",
                    help="only the staff group's message")
    ap.add_argument("--crew", default="",
                    help="JSON from `shot.py --crew`. Only the planner knows "
                         "who is away, so without this the rota cannot name "
                         "them and simply leaves the line out.")
    ap.add_argument("--snapshot", default="",
                    help="write tomorrow's rota to this file, so a later run "
                         "can tell what changed since it was sent")
    ap.add_argument("--diff", default="",
                    help="compare against a snapshot and print only what "
                         "changed, for the group and per instructor")
    ap.add_argument("--remind", action="store_true",
                    help="today's reminders: whoever has a lesson starting "
                         "inside the window. Prints nothing when nobody does.")
    ap.add_argument("--plan", default="",
                    help="write the messages and who they go to as JSON, for "
                         "send.py --batch. Applies the whatsapp.json rules "
                         "about who is written to and in which language, so "
                         "nothing is retyped and nothing is decided twice.")
    ap.add_argument("--from", dest="lo", type=int, default=35,
                    help="window starts this many minutes ahead (default 35)")
    ap.add_argument("--to", dest="hi", type=int, default=65,
                    help="and ends this many (default 65). Step the window "
                         "by its own width or a lesson is reminded twice, or "
                         "not at all.")
    a = ap.parse_args()
    date = a.date or (dt.datetime.now(PANAMA).date().isoformat() if a.remind
                      else tomorrow())
    try:
        if a.source == "manager":
            import manager
            lessons = manager.lessons_for(date)
        else:
            s, base = login()
            lessons = lessons_for(s, base, date)
    except Exception as e:
        # BloowatchError or manager.ManagerError: either way the day could not
        # be read, and a rota is never guessed at.
        print("error: " + str(e), file=sys.stderr)
        return 1

    if a.snapshot:
        with open(a.snapshot, "w", encoding="utf-8") as f:
            json.dump({"date": date, "lessons": lessons}, f, ensure_ascii=False)
        print("saved %d lessons for %s to %s" % (len(lessons), date, a.snapshot))
        return 0

    if a.diff:
        if not os.path.exists(a.diff):
            # No baseline means no way to know what changed. Saying nothing is
            # right: a "here is the whole rota again" message at eight at night
            # reads as a fault, and guessing at changes is worse.
            print("no snapshot at %s — nothing to compare against" % a.diff)
            return 0
        with open(a.diff, encoding="utf-8") as f:
            snap = json.load(f)
        if snap.get("date") != date:
            print("snapshot is for %s, not %s — nothing to compare"
                  % (snap.get("date"), date))
            return 0
        chg = changes(snap.get("lessons") or [], lessons)
        if not chg:
            print("nothing changed since the rota was sent")
            return 0

        # --group prints the staff group's update and nothing else, so the
        # caller can send it without slicing it out of a screenful of text.
        if a.group:
            print(update_group(chg, date, a.lang))
            return 0

        # With --plan the changes go out the same way every other message
        # does: built here, written to a file, sent by send.py --batch. The
        # alternative is what the 20:00 run used to do -- read these
        # messages off the screen and retype them -- and a rota correction
        # retyped at eight at night is how somebody gets told about a
        # lesson that is not theirs.
        if a.plan:
            touched = {n for c in chg for n in c["staff"]}
            return _write_plan(a.plan,
                               lambda n, lang: update_personal(n, chg, date,
                                                               lang),
                               {n: None for n in sorted(touched)})

        print("======== GROUP ========")
        print(update_group(chg, date, a.lang))
        for name in sorted({n for c in chg for n in c["staff"]}):
            msg = update_personal(name, chg, date, a.lang)
            if msg:
                print("\n======== %s ========" % name)
                print(msg)
        return 0

    if a.remind:
        soon = starting_between(lessons, a.lo, a.hi)
        if not soon:
            print("nothing starting between %d and %d minutes from now"
                  % (a.lo, a.hi))
            return 0
        mine = by_person(soon)
        if a.plan:
            return _write_plan(a.plan,
                               lambda n, lang: remind(n, mine[n], lang),
                               mine)
        for name, ls in sorted(mine.items()):
            print("======== %s ========" % name)
            print(remind(name, ls, a.lang))
            print()
        return 0

    crew = json.load(open(a.crew, encoding="utf-8")) if a.crew else None

    if a.plan:
        # Tomorrow's rotas, and a greeting for whoever the board marks away.
        # Somebody with neither gets nothing: "you have no lessons" every
        # evening stops being read inside a week.
        mine = by_person(lessons)
        off = first_names_off(crew)
        who = set(mine) | {n for n in (c["name"] for c in (crew or []))
                           if n.split()[0].title() in off}

        def write(name, lang):
            first = name.split()[0].title()
            ls = mine.get(name) or []
            if not ls and first not in off:
                return ""
            return personal(name, ls, date, lang, off=(not ls
                                                       and first in off))
        return _write_plan(a.plan, write, who)

    if a.who:
        want = a.who.strip().upper()
        mine = [l for l in lessons if any(n.upper().startswith(want)
                                          for n in l["staff"])]
        off = first_names_off(crew)
        print(personal(a.who, mine, date, a.lang,
                       off=a.who.split()[0].title() in off))
        return 0
    if a.group:
        print(group(lessons, date, a.lang, crew))
        return 0

    print("======== staff group ========")
    print(group(lessons, date, a.lang, crew))
    for name, mine in sorted(by_person(lessons).items()):
        print("\n======== %s ========" % name)
        print(personal(name, mine, date, a.lang))
    return 0


if __name__ == "__main__":
    sys.exit(main())
