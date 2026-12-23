#!/usr/bin/env python3
"""Is the manager's copy of the schedule good enough to build the rota from?

    python3 rota_parity.py                  # tomorrow
    python3 rota_parity.py --date 2026-12-23
    python3 rota_parity.py --sql            # print the manager-side query and stop
    python3 rota_parity.py --numbers        # the crew's numbers, both sides

The rota is the one message that reaches sixteen people at once, so its source
is not changed on a hunch. This prints a hash of the day as rota.py sees it in
Bloowatch; MANAGER_SQL computes the same hash from shokogi-manager. Equal
hashes mean every field the rota is built from agrees: start, end, title,
category, student count, capacity, crew and crew order, and the student names.

Run it for a while before switching anything. Six days (20-25/12/2026) matched
on the first run, 123 lessons in all; that is a reason to keep checking, not a
reason to stop.

Both sides normalise the same way, or the comparison would be theatre:
  - runs of whitespace inside titles, categories and names become one space
  - crew stays in the order the board assigns it, because the rota prints it
    in that order; student names are sorted, because the two sources have no
    reason to agree on participant order and the rota does not depend on it
  - a lesson with nobody booked contributes no names field at all, matching
    what Postgres concat_ws() does with a NULL rather than an empty string

This script only reads, and prints no personal data: a hash and a count.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys

PANAMA = dt.timezone(dt.timedelta(hours=-5))

# The manager side of the same measurement. $DATE is replaced with a literal
# 'YYYY-MM-DD'. Kept here, beside the Python that mirrors it, so the two
# normalisations cannot drift apart unnoticed.
MANAGER_SQL = r"""
with params as (select date '$DATE' as d),
-- the placeholder staff records the board uses as section headings; the same
-- list as rota.py's NOT_PEOPLE. Anything assigned to one of these is furniture.
ph as (select array['INSTRUCTORS -','PHOTOGRAPHERS','SHOKOGI - STAFF'] as names),
s as (
  select se.id, se.starting_time, se.duration, se.staff_ids,
         coalesce(se.max_attendants, 0) as capacity,
         coalesce(nullif(trim(se.name), ''), nullif(trim(c.name), ''), '') as title,
         coalesce(c.name, '') as category
  from sessions se
  left join categories c on c.id = se.category_id
  cross join params
  where (se.starting_time at time zone 'America/Panama')::date = params.d
),
crew as (
  select s.id, array_agg(trim(concat_ws(' ', st.first_name, st.last_name)) order by u.ord) as staff
  from s
  cross join lateral unnest(s.staff_ids) with ordinality as u(sid, ord)
  join staff st on st.id = u.sid
  cross join ph
  where trim(concat_ws(' ', st.first_name, st.last_name)) <> ''
    and not exists (select 1 from unnest(ph.names) p
                    where upper(trim(concat_ws(' ', st.first_name, st.last_name))) like '%'||p||'%')
  group by s.id
),
stu as (
  select s.id, count(*) as students,
         array_agg(distinct initcap(regexp_replace(trim(concat_ws(' ', cu.first_name, cu.last_name)), '^P\d+\s+', ''))) as names
  from s
  join session_participants sp on sp.session_id = s.id
  join customers cu on cu.id = sp.customer_id
  group by s.id
),
rows as (
  select s.id,
         to_char(s.starting_time at time zone 'America/Panama','HH24:MI') as time,
         case when s.duration > interval '1 hour'
              then to_char((s.starting_time + s.duration) at time zone 'America/Panama','HH24:MI')
              else '' end as until,
         regexp_replace(s.title, '\s+', ' ', 'g') as title,
         regexp_replace(s.category, '\s+', ' ', 'g') as category,
         coalesce(stu.students, 0) as students, s.capacity,
         array_to_string(crew.staff, ',') as staff,
         array_to_string((select array_agg(regexp_replace(n,'\s+',' ','g') order by regexp_replace(n,'\s+',' ','g'))
                          from unnest(coalesce(stu.names,'{}')) n), ',') as names
  from s
  join crew on crew.id = s.id          -- no crew is not work; rota.py drops these too
  left join stu on stu.id = s.id
  cross join ph
  where not exists (select 1 from unnest(ph.names) p where upper(s.category) like '%'||p||'%')
    and not exists (select 1 from unnest(ph.names) p where upper(s.title) like '%'||p||'%')
)
select count(*) as lessons,
       md5(string_agg(concat_ws('|', id, time, until, title, category, students, capacity, staff, names),
                      E'\n' order by id)) as day_hash
from rows;
"""


def collapse(text):
    return re.sub(r"\s+", " ", text or "").strip()


def day_hash(lessons):
    """The hash of a day, from rota.py's own list of lessons."""
    lines = []
    for r in sorted(lessons, key=lambda x: x["id"]):
        names = sorted(collapse(n) for n in (r.get("names") or []))
        parts = [str(r["id"]), r["time"], r["until"], collapse(r["title"]),
                 collapse(r["category"]), str(r["students"]),
                 str(r["capacity"]), ",".join(r["staff"])]
        if names:            # concat_ws() drops a NULL field; '' would not match
            parts.append(",".join(names))
        lines.append("|".join(parts))
    return hashlib.md5("\n".join(lines).encode()).hexdigest()


def numbers_hash(numbers):
    """The hash of a list of crew numbers. Prints nothing anybody could dial.

    Name and number both go in, because the failure that matters is not a
    missing row -- the counts would show that -- but a number attached to the
    wrong name. Only digits are hashed: Bloowatch and the manager may space or
    bracket the same number differently, and that difference reaches nobody.
    """
    lines = sorted("%s|%s" % (collapse(c["name"]).upper(),
                              "".join(ch for ch in str(c["phone"]) if ch.isdigit()))
                   for c in numbers)
    return hashlib.md5("\n".join(lines).encode()).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--date", help="YYYY-MM-DD, default tomorrow in Panama")
    ap.add_argument("--sql", action="store_true",
                    help="print the manager-side query for this date and stop")
    ap.add_argument("--numbers", action="store_true",
                    help="compare the crew's WhatsApp numbers on both sides "
                         "instead of the day's lessons. Reads both itself, so "
                         "there is no query to run afterwards, and prints a "
                         "count and a hash -- never a number.")
    a = ap.parse_args()

    if a.numbers:
        os.environ.setdefault("SHOKOGI_NO_REPORT", "1")
        import manager
        from export_catalog import crew_numbers as bloowatch_numbers
        out = {}
        try:
            mgr = manager.crew_numbers()
            out["manager"] = {"numbers": len(mgr), "hash": numbers_hash(mgr)}
        except manager.ManagerError as e:
            out["manager"] = {"error": str(e)}
        try:
            bw = bloowatch_numbers()
            out["bloowatch"] = {"numbers": len(bw), "hash": numbers_hash(bw)}
        except Exception as e:                                 # noqa: BLE001
            out["bloowatch"] = {"error": "%s: %s" % (type(e).__name__, e)}
        out["equal"] = (out["manager"].get("hash") is not None
                        and out["manager"].get("hash") == out["bloowatch"].get("hash"))
        print(json.dumps(out))
        # A side that could not be read is not a disagreement, but it is not a
        # pass either: the routine must see something other than 0.
        return 0 if out["equal"] else 1

    date = a.date or (dt.datetime.now(PANAMA).date()
                      + dt.timedelta(days=1)).strftime("%Y-%m-%d")
    if a.sql:
        print(MANAGER_SQL.replace("$DATE", date))
        return 0

    os.environ.setdefault("SHOKOGI_NO_REPORT", "1")
    from daily_report import login
    from rota import lessons_for
    session, base = login()
    lessons = lessons_for(session, base, date)
    print(json.dumps({"date": date, "lessons": len(lessons),
                      "day_hash": day_hash(lessons)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
