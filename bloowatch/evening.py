#!/usr/bin/env python3
"""One command per evening send, so there is nothing left to decide.

    python3 evening.py forecast                 # both surfer groups
    python3 evening.py forecast --only he       # just the Hebrew one
    python3 evening.py forecast --dry-run       # build it, send nothing

Until now the 18:00 forecast was six commands with a hand-off in the
middle: `surfline.py --fetch` printed an argument line, and whoever was
running the routine pasted it into `forecast_message.py`. Every step like
that is a place where a reading can differ from the last one, and the
routines are read by a fresh model every single evening.

Two of the three failures this month came out of exactly that latitude.
On 13/09 the run hit a snag in git, decided to investigate it with a
command nobody had written down, and hung on the approval prompt that
followed. The evening before, a run decided that sending the rota an hour
early was near enough. Neither was a bug in any script; both were
judgment, exercised in a place that did not need any.

So the procedure moves into code and the routine's job becomes: run this,
report what it printed. There is no argument line to copy, no order to get
right, and no decision to make. What remains is the part that genuinely
needs judgment -- what to do when it fails -- and that is written in
ROUTINES.md.

**It refuses rather than guesses.** No Surfline hours, or a wind direction
Surfline itself labels differently, and it stops with a non-zero status
having sent nothing: a forecast invented for two hundred customers is far
worse than a forecast that did not arrive.

**Each group is sent to once, and independently.** A failure reaching the
Hebrew group is not a reason to withhold the English one, and the summary
line says exactly which of them went.
"""

import argparse
import datetime as dt
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import approval                                                 # noqa: E402
import audit_reminders                                          # noqa: E402
import forecast_message as F                                    # noqa: E402
import hold                                                     # noqa: E402
import send                                                     # noqa: E402
import snapshot                                                 # noqa: E402
import watch_sends                                              # noqa: E402
import surfshot                                                 # noqa: E402
import report                                                   # noqa: E402
import surfline                                                 # noqa: E402
import tides                                                    # noqa: E402

PANAMA_OFFSET = dt.timedelta(hours=-5)          # Panama, all year round
GROUP = {"he": "surfers_he", "en": "surfers_en"}
TIDE_DAYS_WANTED = 3


def _r(what, text):
    """Print the RESULT line and file it where it can be read back."""
    report.result(what, text)


def tomorrow():
    now = dt.datetime.utcnow() + PANAMA_OFFSET
    return (now.date() + dt.timedelta(days=1)).isoformat()


def sea(date):
    """Tomorrow's sea, or a reason not to send anything at all.

    Returns (summary, today_waves, problem). `problem` being set is always
    a refusal: the caller must send nothing, not fall back to a guess.
    """
    blob = surfline.fetch(days=2)
    surf, swells, wnd = blob["surf"], blob["swells"], blob["wind"]
    rows = surfline.hours(surf, swells, wnd, date)
    if not rows:
        return None, None, ("no Surfline hours for %s -- do not send, and "
                            "do not guess" % date)

    # The offshore call is the one number that can invert the whole message
    # without looking wrong, so a disagreement with Surfline's own label
    # stops the send rather than being published quietly.
    bad = surfline.offshore_disagreement(rows)
    if bad:
        return None, None, ("wind direction disagrees with Surfline's own "
                            "label at %s -- check BEACH_FACES"
                            % ", ".join(h for h, _, _ in bad))

    prev = (dt.date.fromisoformat(date) - dt.timedelta(days=1)).isoformat()
    today = surfline.waves(surfline.hours(surf, swells, wnd, prev))

    # Carried on the summary rather than returned alongside it, so the three
    # values this function has always returned stay three. The energy decides
    # how far the recommended hours keep off the low; the sky decides whether
    # the message says anything about rain at all.
    out = surfline.summary(rows)
    out["energy"] = surfline.day_energy(blob.get("energy"), date)
    out["sky"] = surfline.sky(blob.get("weather"), date)
    return out, today, None


def message(date, s, today, lang, tide_note=True):
    """The forecast in one language.

    Deliberately mirrors forecast_message.main step for step rather than
    reaching into build() directly: that ordering -- the comparison line
    before the tide note, the wind line only when both speed and direction
    are known -- is the tested path, and test_evening pins this against the
    command-line one so the two cannot drift apart.
    """
    spot = ("The left side of the beach in front of Selina is lower and "
            "easier to practise on" if lang == "en" else
            "צד שמאל של החוף מול סלינה נמוך ונוח יותר לתרגול")

    compare = F.compare_line(today or "", s["waves"], lang, date=date,
                             period=s["period"], wind_kt=s["wind"] or None,
                             wind_deg=s["wind_dir"] or None,
                             faces=F.BEACH_FACES)

    # Two separate lines at the end: the tide range, and the sky. The
    # tide line stays -- the owner rewrote its wording on 15/9/2026 rather
    # than asking for it gone, and the first attempt at this deleted it,
    # which lost a fact he had just taken the trouble to keep.
    note = ""
    if tide_note:
        t = F.tides_for(date)
        if t:
            note, _ = F.tide_range_note(t, lang)
    rain = F.rain_line(s.get("sky") or [], lang)

    wind = ""
    if s["wind"] and s["wind_dir"]:
        wind = F.wind_line(s["wind"], s["wind_dir"], F.BEACH_FACES, lang,
                           s.get("onshore_from") or None,
                           s.get("onshore_eases"))

    return F.build(date, s["waves"], s["period"], compare, spot, note,
                   wind, lang, energy=s.get("energy"), rain=rain)


def _one(lang, text, picture, dry_run, timeout=300):
    """One send.py call: this text, to this group, with or without a file.

    **`--once-today`, always.** From 24/9/2026 the forecast no longer goes
    out from a single run at six: the office approves it, and a tick that
    repeats every ten minutes until it does is what actually sends. That
    turns "send this" from something said once into something said
    eighteen times a night, and the only thing standing between that and a
    group reading tomorrow's waves twice is Green-API's own journal.

    It matches the exact text, so a corrected forecast still gets through
    and only a literal repeat is skipped.
    """
    fd, path = tempfile.mkstemp(suffix="-%s.txt" % lang, text=True)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text + "\n")
    try:
        cmd = [sys.executable, os.path.join(HERE, "send.py"),
               "--to", GROUP[lang], "--text", path, "--once-today"]
        if picture:
            cmd += ["--file", picture]
        if dry_run:
            cmd.append("--dry-run")
        out = subprocess.run(cmd, capture_output=True, text=True,
                             timeout=timeout)
        return (out.returncode == 0,
                (out.stdout or out.stderr or "").strip().splitlines()[-1:])
    finally:
        os.remove(path)


def deliver(lang, text, dry_run, picture=""):
    """Hand one language to send.py, the way the routine always has.

    Through the command line rather than by importing it: this is the one
    step that actually reaches customers, and it stays on the path that has
    been sending every night rather than a second one written tonight.

    **The caption limit decides the shape, and it is close.** WhatsApp cuts
    a caption at 1024 characters and the English forecast measured 1015 on
    16/9/2026 -- nine to spare, and the rain line alone is seventy. So the
    text is never put in a caption it might not fit: when it does fit, one
    message carries both; when it does not, the picture goes first under a
    one-line caption and the forecast follows as its own message. Two
    messages is not a duplicate, and a forecast silently cut off mid-sentence
    is worse than either.

    A picture that will not send never costs the forecast. If the send with
    it fails, the text goes on its own, exactly as the 19:00 rota does.
    """
    if not picture:
        return _one(lang, text, "", dry_run, timeout=180)

    if len(text) <= send.CAPTION_MAX:
        ok, tail = _one(lang, text, picture, dry_run)
        if ok:
            return True, tail
        print("warning: sending the %s forecast with the chart failed (%s); "
              "sending it without" % (lang, " ".join(tail)), file=sys.stderr)
        return _one(lang, text, "", dry_run, timeout=180)

    short = ("*תחזית הגלים למחר* 👇" if lang == "he"
             else "*Tomorrow\'s surf forecast* 👇")
    ok_pic, _ = _one(lang, short, picture, dry_run)
    if not ok_pic:
        print("warning: the %s chart would not send; the forecast follows "
              "on its own" % lang, file=sys.stderr)
    ok, tail = _one(lang, text, "", dry_run, timeout=180)
    return ok, tail


def build_both(date, langs, no_tide_note=False):
    """Tomorrow's forecast in each language, or a reason to send nothing.

    Factored out so the 17:30 preview and the 18:00 send build through the
    same lines rather than two copies that agree tonight. What the owner is
    shown at half past five has to be the message, not a rendering of it:
    a preview that can differ from what goes out is worse than no preview,
    because it is approval given to something nobody sent.
    """
    days = tides.ahead(tides.CATALOG)
    if days < TIDE_DAYS_WANTED:
        # Not a refusal: a forecast carrying an older tide beats no forecast.
        print("warning: only %d days of tide table left" % days,
              file=sys.stderr)

    s, today, problem = sea(date)
    if problem:
        return None, None, problem

    built = {}
    for lang in langs:
        text, err = message(date, s, today, lang, tide_note=not no_tide_note)
        if err:
            return None, None, "%s (%s)" % (err, lang)
        built[lang] = text
    return built, s, ""


def _office(text, picture=""):
    """Put one message in the school's own chat, where nobody but the office reads.

    In process rather than through send.py, exactly as report.py does. The
    alternative is passing the school's own number on a command line, and
    the one rule that has never been bent here is that a phone number does
    not go anywhere it can be read back out of a transcript.
    """
    gateway, ident, token = send.pick_gateway()
    if gateway != "green":
        print("preview not sent: no Green-API credentials", file=sys.stderr)
        return False
    where = send.target(snapshot.self_chat(), {})
    try:
        code, body = send.via_green(where, text, picture, ident, token)
    except Exception as exc:                                    # noqa: BLE001
        print("preview not sent: %s" % exc, file=sys.stderr)
        return False
    if code != 200 or '"idMessage"' not in body:
        print("preview not sent: %s %s" % (code, body[:200]), file=sys.stderr)
        return False
    return True


def preview(args):
    """18:00 — tomorrow's forecast to the office, and to nobody else yet.

    Four messages into the school's own chat: the chart under a heading, the
    Hebrew exactly as the Hebrew group will get it, the English exactly as
    the English group will get it, and one line saying what to type. The two
    forecasts are sent verbatim and on their own, not quoted or summarised,
    because the thing being approved is the message and anything that
    reformats it is a different message.

    **This is the whole of six o'clock now.** Until 24/9/2026 the 18:00
    routine was the send; the owner moved it here -- *"במקום לשלוח אוטומטי
    ב-18:00, לשלוח ב-18:00 לווצאפ העסק את שניהם לאישור"* -- and the send
    became a tick that waits for his word. So a preview that fails is no
    longer a cosmetic loss: with REQUIRE_YES set, no preview means nothing
    for him to approve, and nothing to approve means the groups get nothing
    all evening. It exits non-zero for that reason, and the routine's job
    on a non-zero is to say so loudly while there is still time to re-run
    it.
    """
    date = args.date or tomorrow()
    built, s, problem = build_both(date, ["he", "en"], args.no_tide_note)
    if problem:
        print("error: " + problem, file=sys.stderr)
        _r("18:00 preview", "RESULT built=none sent=none why=%s" % problem[:60])
        return 1

    picture = ""
    if not args.no_chart:
        picture, why = surfshot.shoot(
            os.path.join(tempfile.gettempdir(), "surfline-preview.png"), date)
        if not picture:
            print("note: no chart in the preview — %s" % why, file=sys.stderr)

    when = dt.date.fromisoformat(date).strftime("%d/%m")
    if approval.REQUIRE_YES:
        head = ("👀 *תחזית למחר %s — לאישור*\n"
                "לא נשלחה לאף קבוצה עדיין." % when)
        tail = ("⬆️ זה בדיוק מה שיישלח לשתי הקבוצות.\n"
                "לשליחה — תכתוב כאן: *אישור*\n"
                "היא תצא תוך כמה דקות.\n\n"
                "*בלי אישור עד %02d:00 — לא נשלח כלום.*"
                % approval.DEADLINE_HOUR)
    else:
        head = ("👀 *תחזית למחר %s — לפני שליחה*\n"
                "יוצאת לשתי קבוצות הגולשים ב-18:00." % when)
        tail = ("⬆️ זה בדיוק מה שיישלח ב-18:00.\n"
                "לעצור — תכתוב כאן: *עצור*\n"
                "בלי תשובה זה נשלח כרגיל.")

    if args.dry_run:
        for part in (head, built["he"], built["en"], tail):
            print(part)
            print()
        print("would send 4 messages to the office  chart %s"
              % ("yes" if picture else "no"))
        return 0

    ok = _office(head, picture) if picture else _office(head)
    for part in (built["he"], built["en"], tail):
        ok = _office(part) and ok

    print("preview %s  waves %s m  chart %s"
          % ("sent" if ok else "INCOMPLETE", s["waves"],
             "yes" if picture else "no"))
    # Filed last and only on success: this line is what the 18:00 run uses
    # as the moment after which a reply means something, so a preview he
    # never saw must not open a window he was never asked about.
    if ok:
        _r("18:00 preview", "RESULT built=he,en chart=%s sent=office"
           % ("yes" if picture else "no"))
    else:
        _r("18:00 preview", "RESULT built=he,en chart=%s sent=INCOMPLETE"
           % ("yes" if picture else "no"))
    return 0 if ok else 1


def already_out(rows, langs, now=None):
    """Which groups already have tonight's forecast, per the gateway's journal.

    Not what prevents a duplicate -- `send.py --once-today` does that, and
    it compares the text itself. This is what stops the ten-minute tick
    from photographing Surfline another fifteen times on an evening the
    forecast went out at ten past six.

    The markers come from watch_sends, which pins them against
    forecast_message's own source, so a reworded greeting fails loudly in
    the tests rather than quietly making every tick think nothing was sent.
    """
    now = now or dt.datetime.now(watch_sends.PANAMA)
    due = now.replace(hour=18, minute=0, second=0, microsecond=0)
    said = audit_reminders.by_chat(rows, since=due - dt.timedelta(minutes=20))
    groups = send.book()["groups"]
    marker = {"he": watch_sends.FORECAST_HE, "en": watch_sends.FORECAST_EN}
    out = []
    for lang in langs:
        jid = send.target(GROUP[lang], groups)["jid"]
        if any(marker[lang] in text for text in said.get(jid, [])):
            out.append(lang)
    return out


def forecast(args):
    date = args.date or tomorrow()
    langs = [args.only] if args.only else ["he", "en"]

    # Both questions off one pair of journal reads, and both before anything
    # is built: from 24/9/2026 this runs every ten minutes all evening, and
    # a tick that opens a browser before finding out it has nothing to do is
    # a tick that costs forty seconds fifteen times a night.
    #
    # Never asked on a dry run or a --print: those send to nobody, and
    # somebody checking the wording at ten in the morning should not be told
    # the office has not approved a message he is only reading.
    if not (args.dry_run or args.print):
        journals = approval.fetch()
        done = already_out(journals[0], langs)
        langs = [l for l in langs if l not in done]
        if not langs:
            # No report: the tick that actually sent it already filed one,
            # and a second line every ten minutes would bury the journal.
            print("already out tonight: %s" % ", ".join(done))
            return 0

        st = approval.state(journals=journals)
        stop, why = approval.held(st, require_yes=args.need_approval or None)
        if stop:
            print("held: %s" % why, file=sys.stderr)
            # Also no report, and for the same reason -- eighteen ticks an
            # evening. The 19:50 safety net names the state once instead,
            # so a night nobody approved is still visible in the morning.
            #
            # Not a failure either. The office decided; a non-zero status
            # would put a red routine on his phone for doing what he asked.
            return 0

    built, s, problem = build_both(date, langs, args.no_tide_note)
    if problem:
        print("error: " + problem, file=sys.stderr)
        return 1

    if args.print:
        for lang in langs:
            print(built[lang])
            print()
        return 0

    # One screenshot for both groups: the chart is the same sea, and asking
    # Surfline twice doubles the one step here that can hang. It is taken
    # after the messages are built, so a forecast that refuses to build has
    # not opened a browser for nothing.
    picture, why = "", ""
    if not args.no_chart:
        picture = os.path.join(tempfile.gettempdir(), "surfline.png")
        # The day the forecast is about, not the three the page shows: the
        # owner asked for the chart to match the message.
        picture, why = surfshot.shoot(picture, date)
        if not picture:
            # Never a refusal. The chart is a bonus; the forecast is the
            # point, and two hundred people are waiting for the numbers.
            print("note: no chart tonight — %s" % why, file=sys.stderr)

    sent, failed = [], []
    for lang in langs:
        ok, tail = deliver(lang, built[lang], args.dry_run, picture)
        (sent if ok else failed).append(lang)
        if not ok:
            print("error: %s did not send: %s"
                  % (GROUP[lang], " ".join(tail)), file=sys.stderr)

    print("%s %s  waves %s m  period %s s  wind %s kt"
          % ("would send" if args.dry_run else "sent",
             ", ".join(GROUP[l] for l in sent) or "nothing",
             s["waves"], s["period"], s["wind"]))
    if not args.dry_run:
        _r("18:00 forecast", "RESULT sent=%s failed=%s waves=%s chart=%s"
           % (",".join(sent) or "none", ",".join(failed) or "none",
              s["waves"], "yes" if picture else "no"))
    return 1 if failed else 0


def _run(*cmd, **kw):
    """One child process, with its tail kept for the report."""
    out = subprocess.run([sys.executable] + [os.path.join(HERE, cmd[0])] +
                         list(cmd[1:]), capture_output=True, text=True,
                         timeout=kw.get("timeout", 300))
    tail = (out.stderr or out.stdout or "").strip().splitlines()[-1:]
    return out.returncode == 0, (out.stdout or ""), " ".join(tail)


def board_png(date, crew_out, out):
    """A picture of tomorrow's board, photographed if possible and drawn if not.

    The owner was shown both and asked for the photograph, twice, in those
    words -- so the drawing is a fallback and never a preference. But a rota
    with a drawn board beats a rota with no board, and a browser that will
    not start on one evening must not take the whole 19:00 send down with it.
    Which one was used is returned, because that belongs in the report.
    """
    # Which planner is photographed follows the same switch as the rota text.
    # On the manager the fallback is NOT a photograph of Bloowatch: the point of
    # moving is that the evening survives Bloowatch being closed, and a drawing
    # built from the manager survives that where a photograph of Bloowatch does
    # not. shot_manager.py writes the crew file too, read off the manager's own
    # board, so nothing about the message changes.
    manager = os.environ.get("ROTA_SOURCE", "bloowatch") == "manager"
    shooter = "shot_manager.py" if manager else "shot.py"
    ok, _, tail = _run(shooter, "--date", date, "--out", out,
                       "--crew-out", crew_out)
    if ok and os.path.exists(out) and os.path.getsize(out) > 0:
        return "photograph", tail
    print("warning: the planner could not be photographed (%s); drawing the "
          "board instead" % tail, file=sys.stderr)
    args = ["board.py", "--date", date, "--out", out]
    if os.path.exists(crew_out):
        args += ["--crew", crew_out]
    ok, _, tail = _run(*args)
    if ok and os.path.exists(out) and os.path.getsize(out) > 0:
        return "drawing", tail
    return "", tail


def rota(args):
    """19:00 — tomorrow's rota to the staff group, as one message with the board.

    The send and the snapshot are one act here for a reason. The 20:00 change
    check compares the board against the snapshot, so a snapshot saved for a
    rota that never went out makes it compare against something nobody saw,
    and a rota sent without a snapshot makes it blind. On 3/9/2026 four
    bookings landed between 19:00 and 20:00 and two of them were for somebody
    who had been wished a good day off at 19:15.

    So: the snapshot is written only after the group has actually been
    written to, and never otherwise.
    """
    date = args.date or tomorrow()
    png = args.image or os.path.join(tempfile.gettempdir(), "real.png")
    crew = os.path.join(tempfile.gettempdir(), "crew.json")

    kind, tail = board_png(date, crew, png)
    if not kind:
        print("error: no board could be produced: %s" % tail, file=sys.stderr)

    # `--crew` only when the board step actually wrote it. The crew file is a
    # by-product of photographing the planner, so an evening where neither the
    # photograph nor the drawing worked leaves no crew file -- and asking
    # rota.py for one that is not there turns a missing picture into a missing
    # rota. That is what happened on 16/12/2026: `playwright` was absent, the
    # drawing fell over on a broken Pillow, and `rota.py` then died on
    # `FileNotFoundError: /tmp/crew.json` with `rota=not-built sent=nothing`.
    # The group got nothing at 19:00 for want of a file that only decorates
    # the message. `--crew` is optional to rota.py; losing it costs the "who
    # is away" greetings, not the rota, and `board_png` already guards it the
    # same way.
    cmd = ["rota.py", "--group"]
    if os.path.exists(crew):
        cmd += ["--crew", crew]
    ok, text, tail = _run(*cmd)
    if not ok:
        print("error: the rota could not be built: %s" % tail, file=sys.stderr)
        _r("19:00 rota", "RESULT rota=not-built sent=nothing snapshot=no")
        return 1

    # An empty day must not reach the group: twelve people reading "no
    # lessons yet" at seven in the evening read it as a fault, and somebody
    # calls. It is the owner's to see, not theirs.
    if "אין עדיין שיעורים" in text:
        print("error: tomorrow (%s) has no lessons on the board — nothing was "
              "sent to the staff group. Tell the owner directly." % date,
              file=sys.stderr)
        _r("19:00 rota", "RESULT rota=empty sent=nothing snapshot=no")
        return 1

    # A caption longer than the limit is not an error anywhere: send.py prints
    # a note to stderr, WhatsApp takes the first 1024 characters, and the send
    # returns 200. So a busy day's rota reached the group cut off mid-line and
    # nothing said so. Found on 27/12/2026 by reading the gateway's own
    # journal: four of the last eleven messages to the staff group measured
    # exactly 1024 -- 22/12, 26/12 and both of 27/12's sends -- against 960,
    # 940, 857 and 661 on the quieter days. That evening's rota was 1462
    # characters, so the whole afternoon from 16:00 on never arrived, on a day
    # with 34 lessons. The forecast has split this way since 16/9/2026; the
    # rota simply never did. Two messages is not a duplicate, and a rota that
    # stops in the middle of a name is worse than either.
    split = bool(kind) and len(text) > send.CAPTION_MAX
    fd, cap = tempfile.mkstemp(suffix="-cap.txt", text=True)
    short = ""
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        if split:
            fd2, short = tempfile.mkstemp(suffix="-short.txt", text=True)
            with os.fdopen(fd2, "w", encoding="utf-8") as f:
                f.write("*הלו״ז למחר* 👇")
            cmd = ["send.py", "--to", "staff", "--text", short, "--file", png]
            if args.dry_run:
                cmd.append("--dry-run")
            ok_pic, _, pic_tail = _run(*cmd, timeout=600)
            if not ok_pic:
                print("warning: the board would not send (%s); the rota "
                      "follows on its own" % pic_tail, file=sys.stderr)
                kind = "none"
            cmd = ["send.py", "--to", "staff", "--text", cap]
            if args.dry_run:
                cmd.append("--dry-run")
            ok, _, tail = _run(*cmd, timeout=300)
        else:
            cmd = ["send.py", "--to", "staff", "--text", cap]
            if kind:
                cmd += ["--file", png]
            if args.dry_run:
                cmd.append("--dry-run")
            ok, _, tail = _run(*cmd, timeout=600)

            # The board is the attachment; the rota is the message. Losing the
            # picture is a worse evening, losing the rota is a broken one.
            if not ok and kind:
                print("warning: sending with the board failed (%s); sending "
                      "the rota alone" % tail, file=sys.stderr)
                cmd = ["send.py", "--to", "staff", "--text", cap]
                if args.dry_run:
                    cmd.append("--dry-run")
                ok, _, tail = _run(*cmd, timeout=300)
                kind = "none"
    finally:
        os.remove(cap)
        if short:
            os.remove(short)

    if not ok:
        print("error: the staff group was not written to: %s" % tail,
              file=sys.stderr)
        _r("19:00 rota", "RESULT rota=built sent=nothing snapshot=no")
        return 1

    snap = "skipped (dry run)"
    if not args.dry_run:
        # The snapshot goes to WhatsApp's journal, not to a file. 19:00 and
        # 20:00 are two different containers now, and a file written here is
        # thrown away with this one -- see snapshot.py.
        good, _, tail = _run("snapshot.py", "--save", "--date", date)
        snap = "saved" if good else "FAILED: " + tail
        if not good:
            print("error: the rota went out but the snapshot did not save — "
                  "the 20:00 change check is blind tonight: %s" % tail,
                  file=sys.stderr)

    # `shape` so a cut rota can never go unnoticed again: "split" means the
    # text was too long for a caption and went as its own message.
    _r("19:00 rota", "RESULT rota=sent board=%s shape=%s chars=%d snapshot=%s"
       % (kind or "none", "split" if split else "one", len(text), snap))
    return 0 if snap in ("saved", "skipped (dry run)") else 1


def personal(args):
    """19:15 — each instructor's own rota, and nobody else's.

    Every rule about who is written to lives in rota.plan and whatsapp.json,
    not here: the drift in those rules is one instructor's rota arriving on
    another instructor's phone, and that cannot be taken back.
    """
    date = args.date or tomorrow()
    crew = os.path.join(tempfile.gettempdir(), "crew.json")
    plan = os.path.join(tempfile.gettempdir(), "plan.json")

    # --out matters even though the picture is not wanted here: without it
    # shot.py writes board.png beside itself, inside the repository, and that
    # photograph carries client names, instructor names and the day's whole
    # board. It landed in the working tree the first evening this ran.
    ok, _, tail = _run(
        "shot_manager.py" if os.environ.get("ROTA_SOURCE", "bloowatch") == "manager"
        else "shot.py",
        "--date", date, "--crew-out", crew,
        "--out", os.path.join(tempfile.gettempdir(), "personal-board.png"))
    if not ok:
        # Holiday greetings need the planner's own "away" marks. Losing them
        # costs a few greetings; stopping here costs everybody their rota.
        print("warning: who is away could not be read (%s) — sending without "
              "the day-off greetings" % tail, file=sys.stderr)

    args_ = ["rota.py", "--date", date, "--plan", plan]
    if os.path.exists(crew):
        args_ += ["--crew", crew]
    ok, out, tail = _run(*args_)
    if not ok:
        print("error: the rotas could not be built: %s" % tail, file=sys.stderr)
        _r("19:15 personal", "RESULT planned=? sent=0")
        return 1

    try:
        with open(plan, encoding="utf-8") as f:
            import json
            planned = len(json.load(f))
        if not planned:
            _r("19:15 personal", "RESULT planned=0 sent=0")
            return 0

        cmd = ["send.py", "--batch", plan, "--once-today"]
        if args.dry_run:
            cmd.append("--dry-run")
        ok, _, tail = _run(*cmd, timeout=900)
    finally:
        # Real phone numbers. Never left behind, never committed.
        for p in (plan, crew):
            if os.path.exists(p):
                os.remove(p)

    _r("19:15 personal", "RESULT planned=%d sent=%s" % (planned, "ok" if ok else "FAILED"))
    if not ok:
        print("error: not every instructor was written to: %s" % tail,
              file=sys.stderr)
        return 1
    return 0


def changes(args):
    """20:00 — what moved on the board since the rota went out at 19:00.

    The reference point comes out of WhatsApp's journal rather than a local
    file, because 19:00 and 20:00 are two different containers and a file
    written by the first is gone before the second starts. That is exactly
    what happened after the routines moved to fresh containers: this check
    ran every night, found no file, printed "nothing to compare against",
    and reported a clean run while seeing nothing at all.

    No snapshot is still a stop, not a guess. Sending tomorrow's whole rota
    again at eight at night because the baseline is missing reads as a
    fault and is one; saying so and sending nothing is right.
    """
    date = args.date or tomorrow()
    base = os.path.join(tempfile.gettempdir(), "rota-snapshot.json")
    plan = os.path.join(tempfile.gettempdir(), "changes.json")

    ok, _, tail = _run("snapshot.py", "--load", base, "--date", date)
    if not ok:
        print("no reference point for %s — the 19:00 rota either did not go "
              "out or did not save one: %s" % (date, tail), file=sys.stderr)
        _r("20:00 changes", "RESULT snapshot=missing changed=? sent=0")
        return 1

    try:
        ok, group, tail = _run("rota.py", "--date", date, "--diff", base,
                               "--group")
        if not ok:
            print("error: the comparison failed: %s" % tail, file=sys.stderr)
            _r("20:00 changes", "RESULT snapshot=ok changed=? sent=0")
            return 1
        if "nothing changed" in group:
            _r("20:00 changes", "RESULT snapshot=ok changed=0 sent=0")
            return 0

        ok, _, tail = _run("rota.py", "--date", date, "--diff", base,
                           "--plan", plan)
        if not ok:
            print("error: the per-instructor updates could not be built: %s"
                  % tail, file=sys.stderr)
            _r("20:00 changes", "RESULT snapshot=ok changed=yes sent=0")
            return 1

        import json
        with open(plan, encoding="utf-8") as f:
            people = len(json.load(f))

        fd, cap = tempfile.mkstemp(suffix="-chg.txt", text=True)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(group)
        try:
            # --once-today throughout: a re-run of this check must not tell
            # the group the same thing twice. already_said matches the exact
            # text, so a board that moved again since still gets through.
            cmd = ["send.py", "--to", "staff", "--text", cap, "--once-today"]
            if args.dry_run:
                cmd.append("--dry-run")
            sent_group, _, gtail = _run(*cmd, timeout=300)
        finally:
            os.remove(cap)

        sent_people = True
        if people:
            cmd = ["send.py", "--batch", plan, "--once-today"]
            if args.dry_run:
                cmd.append("--dry-run")
            sent_people, _, ptail = _run(*cmd, timeout=900)
    finally:
        # The plan holds real phone numbers and the snapshot holds the whole
        # day's board. Neither is left on disk.
        for p in (plan, base):
            if os.path.exists(p):
                os.remove(p)

    _r("20:00 changes", "RESULT snapshot=ok changed=yes group=%s people=%d/%s"
          % ("sent" if sent_group else "FAILED", people,
             "sent" if sent_people else "FAILED"))
    if not sent_group:
        print("error: the staff group was not told: %s" % gtail,
              file=sys.stderr)
    if not sent_people:
        print("error: not every affected instructor was told: %s" % ptail,
              file=sys.stderr)
    return 0 if (sent_group and sent_people) else 1


def main():
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="what", required=True)

    f = sub.add_parser("forecast", help="tomorrow's sea, to both groups")
    f.add_argument("--date", help="YYYY-MM-DD, default tomorrow in Panama")
    f.add_argument("--only", choices=("he", "en"),
                   help="one group, for filling in a gap the other already has")
    f.add_argument("--dry-run", action="store_true",
                   help="build it and show where it would go")
    f.add_argument("--print", action="store_true",
                   help="print the messages and send nothing at all")
    f.add_argument("--no-tide-note", action="store_true")
    f.add_argument("--no-chart", action="store_true",
                   help="send the text alone, without the Surfline chart")
    f.add_argument("--need-approval", action="store_true",
                   help="send nothing unless the office approved the 17:30 "
                        "preview. Without it, only a typed 'עצור' holds the "
                        "send — see approval.py for why that is the default.")
    f.set_defaults(run=forecast)

    v = sub.add_parser("preview", help="17:30 — tomorrow's forecast to the "
                                       "office, before the groups get it")
    v.add_argument("--date", help="YYYY-MM-DD, default tomorrow in Panama")
    v.add_argument("--dry-run", action="store_true",
                   help="print the four messages and send nothing")
    v.add_argument("--no-tide-note", action="store_true")
    v.add_argument("--no-chart", action="store_true")
    v.set_defaults(run=preview)

    r = sub.add_parser("rota", help="tomorrow's rota to the staff group, "
                                    "with the board, and the snapshot after")
    r.add_argument("--date", help="YYYY-MM-DD, default tomorrow in Panama")
    r.add_argument("--image", default="",
                   help="where to leave the board picture (default /tmp)")
    # Accepted and ignored. The snapshot used to be a file named here, and
    # the 19:00 routine's prompt still spells it out; it goes to WhatsApp's
    # journal now (snapshot.py). Rejecting the flag would turn a prompt that
    # is merely out of date into a 19:00 rota that does not go out at all.
    r.add_argument("--snapshot", default="", help=argparse.SUPPRESS)
    r.add_argument("--dry-run", action="store_true",
                   help="build it and show where it would go")
    r.set_defaults(run=rota)

    c = sub.add_parser("changes", help="what moved on the board since 19:00")
    c.add_argument("--date", help="YYYY-MM-DD, default tomorrow in Panama")
    c.add_argument("--dry-run", action="store_true",
                   help="build the updates and show where they would go")
    c.set_defaults(run=changes)

    p = sub.add_parser("personal", help="each instructor's own rota")
    p.add_argument("--date", help="YYYY-MM-DD, default tomorrow in Panama")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(run=personal)

    a = ap.parse_args()

    # The hold is checked here, once, rather than in each of the five
    # commands: a routine the owner cannot see the code of still cannot
    # get a message out while it is on. A dry run or a print is let
    # through -- it reaches nobody, and we still need to be able to look.
    quiet = getattr(a, "dry_run", False) or getattr(a, "print", False)
    why = "" if quiet else hold.held(a.what)
    if why:
        print("RESULT: %s held — %s" % (a.what, why))
        print("held: %s" % why, file=sys.stderr)
        return 0

    return a.run(a)


if __name__ == "__main__":
    sys.exit(main())
