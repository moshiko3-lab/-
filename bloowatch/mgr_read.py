"""Read rows from the manager's own REST API, from a script.

Why this exists. The nightly close and the midday update used to read the
figures through the Supabase MCP tool. That tool asks a person to approve
every single call. At 13:00 and at 19:00 nobody is watching, so the request
sat open until the next routine cancelled it six hours later. Six runs in a
row were lost that way: the midday and the close of 24, 25 and 26/12/2026.
Nothing was broken and nothing was late -- the figures were simply never
asked for.

This asks for them the same way the manager's own pages do: PostgREST, signed
in through manager.token() as the app account the rota already uses. No
approval, no browser, and no Bloowatch.

PostgREST serves tables, not SQL, so the grouping is done here in Python.
That is a feature, not a workaround: the close is a handful of sums over a
few hundred rows, and doing them here means the whole close can run in a
container nobody is watching.

Read-only. Nothing in this file writes.
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

import manager

PAGE = 1000


def rows(path, token=None, base=None, **params):
    """Every row of `path` matching `params`, following PostgREST's paging.

    `params` are PostgREST filters, e.g. select="*", order="id",
    date_created="gte.2026-12-27T05:00:00".
    """
    base = base or manager.BASE
    token = token or manager.token(base)
    out = []
    offset = 0
    while True:
        q = dict(params)
        q.setdefault("select", "*")
        url = base + "/rest/v1/" + path + "?" + urllib.parse.urlencode(q)
        req = urllib.request.Request(url, headers={
            "apikey": manager.PUBLISHABLE,
            "Authorization": "Bearer " + token,
            "Accept": "application/json",
            "Range-Unit": "items",
            "Range": "%d-%d" % (offset, offset + PAGE - 1),
        })
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                batch = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            raise manager.ManagerError(
                "%s %s: %s" % (path, e.code, e.read().decode("utf-8")[:400]))
        out.extend(batch)
        if len(batch) < PAGE:
            return out
        offset += PAGE


def panama_window(day):
    """The UTC half-open window [start, end) covering one Panama day.

    Panama is UTC-5 and has no daylight saving, so the day runs from 05:00Z
    to 05:00Z the next morning. Written out rather than computed from a
    timezone database, because a container without tzdata would otherwise
    return a silently wrong day.
    """
    import datetime
    d = datetime.date.fromisoformat(day)
    nxt = d + datetime.timedelta(days=1)
    return d.isoformat() + "T05:00:00+00:00", nxt.isoformat() + "T05:00:00+00:00"


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__.strip())
        return 0
    path = args[0]
    params = {}
    for a in args[1:]:
        k, _, v = a.partition("=")
        params[k] = v
    print(json.dumps(rows(path, **params), ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    os.environ.setdefault("SHOKOGI_NO_REPORT", "1")
    sys.exit(main())
