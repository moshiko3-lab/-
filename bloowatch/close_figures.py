"""The day's and the month's figures, from the manager, with no approval.

    python3 close_figures.py                 # today in Panama
    python3 close_figures.py --date 2026-12-24
    python3 close_figures.py --date 2026-12-24 --csv /some/dir

Prints JSON: freshness, the day's methods, every transaction, the activity
split, manual discounts, and the same for the month to date. With --csv it
also writes the files make_pdf.py expects.

Read-only, and never touches Bloowatch. See mgr_read.py for why this reads
the REST API instead of going through the SQL tool.
"""
import argparse
import csv
import datetime
import json
import os
import sys
from collections import defaultdict

os.environ.setdefault("SHOKOGI_NO_REPORT", "1")

import manager
import mgr_read


def today_panama():
    return (datetime.datetime.now(datetime.timezone.utc)
            - datetime.timedelta(hours=5)).date().isoformat()


def local(ts):
    """A UTC timestamp from the mirror, as Panama local time."""
    return datetime.datetime.fromisoformat(ts) - datetime.timedelta(hours=5)


def freshness(tok):
    now = datetime.datetime.now(datetime.timezone.utc)
    ok = mgr_read.rows("sync_runs", token=tok, select="finished",
                       ok="is.true", order="finished.desc.nullslast", limit="1")
    last = ok[0]["finished"] if ok else None
    mins = None
    if last:
        mins = round((now - datetime.datetime.fromisoformat(last)).total_seconds() / 60)
    cut = (now - datetime.timedelta(hours=3)).isoformat()
    bad = mgr_read.rows("sync_runs", token=tok, select="started",
                        ok="is.false", started="gt." + cut)
    return {"last_ok": last, "minutes_old": mins, "failures_3h": len(bad),
            "stale": (mins is None or mins > 25 or len(bad) > 0)}


def _payments(tok, start, end):
    url_params = {"select": "id,order_id,order_number,amount,method,date_created",
                  "order": "date_created",
                  "and": "(date_created.gte.%s,date_created.lt.%s)" % (start, end)}
    return mgr_read.rows("payments", token=tok, **url_params)


def activity_split(tok, pays):
    """Each payment spread over its order's lines, by product category.

    The same arithmetic Bloowatch's own activity report does, and it matched
    Bloowatch exactly on 20, 21 and 22/12/2026, which is why it is trusted.
    """
    order_ids = sorted({p["order_id"] for p in pays if p["order_id"]})
    if not order_ids:
        return {}, []
    lines = []
    for i in range(0, len(order_ids), 200):
        chunk = order_ids[i:i + 200]
        lines += mgr_read.rows(
            "order_lines", token=tok,
            select="order_id,product_id,line_price_incl_tax",
            order_id="in.(%s)" % ",".join(str(x) for x in chunk))
    prod_ids = sorted({l["product_id"] for l in lines if l["product_id"]})
    prods = {}
    for i in range(0, len(prod_ids), 200):
        chunk = prod_ids[i:i + 200]
        for p in mgr_read.rows("products", token=tok, select="id,pcats,category_name",
                               id="in.(%s)" % ",".join(str(x) for x in chunk)):
            prods[p["id"]] = p
    cat_ids = sorted({p["pcats"][0] for p in prods.values() if p.get("pcats")})
    cats = {}
    if cat_ids:
        for c in mgr_read.rows("product_categories", token=tok, select="id,name",
                               id="in.(%s)" % ",".join(str(x) for x in cat_ids)):
            cats[c["id"]] = c["name"]

    def bucket(pid):
        pr = prods.get(pid)
        if not pr:
            return "UNMAPPED"
        if pr.get("pcats"):
            n = cats.get(pr["pcats"][0])
            if n:
                return n
        return pr.get("category_name") or "UNMAPPED"

    by_order = defaultdict(lambda: defaultdict(float))
    tot = defaultdict(float)
    items = defaultdict(int)
    for l in lines:
        v = float(l["line_price_incl_tax"] or 0)
        by_order[l["order_id"]][bucket(l["product_id"])] += v
        tot[l["order_id"]] += v
    split = defaultdict(float)
    unpriced = []
    for p in pays:
        oid, amt = p["order_id"], float(p["amount"] or 0)
        t = tot.get(oid, 0)
        if not t:
            unpriced.append(p["order_number"])
            split["UNMAPPED"] += amt
            continue
        for b, v in by_order[oid].items():
            split[b] += amt * v / t
    # how many lines sit in each bucket, for the orders that were paid today
    paid = {p["order_id"] for p in pays}
    for l in lines:
        if l["order_id"] in paid:
            items[bucket(l["product_id"])] += int(float(l.get("quantity") or 1))
    return ({k: {"amount": round(v, 2), "items": items.get(k, 0)} for k, v in
             sorted(split.items(), key=lambda kv: -kv[1])}, unpriced)


def discounts(tok, pays):
    order_ids = sorted({p["order_id"] for p in pays if p["order_id"]})
    out = []
    for i in range(0, len(order_ids), 200):
        chunk = order_ids[i:i + 200]
        for o in mgr_read.rows(
                "orders", token=tok,
                select="number,total_incl_tax,total_discount_incl_tax,date_placed",
                id="in.(%s)" % ",".join(str(x) for x in chunk)):
            d = float(o["total_discount_incl_tax"] or 0)
            if d:
                after = float(o["total_incl_tax"] or 0)
                out.append({"order": o["number"], "before": round(after + d, 2),
                            "discount": round(d, 2), "after": round(after, 2),
                            "placed": local(o["date_placed"]).strftime("%d/%m")})
    return sorted(out, key=lambda r: -r["discount"])


def placed_dates(tok, pays):
    order_ids = sorted({p["order_id"] for p in pays if p["order_id"]})
    out = {}
    for i in range(0, len(order_ids), 200):
        chunk = order_ids[i:i + 200]
        for o in mgr_read.rows("orders", token=tok, select="id,date_placed",
                               id="in.(%s)" % ",".join(str(x) for x in chunk)):
            out[o["id"]] = local(o["date_placed"]).strftime("%d/%m/%Y")
    return out


def by_method(pays):
    m = defaultdict(lambda: [0, 0.0])
    for p in pays:
        m[p["method"] or "?"][0] += 1
        m[p["method"] or "?"][1] += float(p["amount"] or 0)
    return [{"method": k, "n": v[0], "total": round(v[1], 2)}
            for k, v in sorted(m.items(), key=lambda kv: -kv[1][1])]


def run(date):
    tok = manager.token()
    fresh = freshness(tok)
    d_start, d_end = mgr_read.panama_window(date)
    day = _payments(tok, d_start, d_end)
    m_first = date[:8] + "01"
    m_start, _ = mgr_read.panama_window(m_first)
    month = _payments(tok, m_start, d_end)

    placed = placed_dates(tok, day)
    tx = [{"t": local(p["date_created"]).strftime("%H:%M"),
           "amount": round(float(p["amount"] or 0), 2), "method": p["method"],
           "order": p["order_number"], "placed": placed.get(p["order_id"], "")}
          for p in day]
    d_split, d_unpriced = activity_split(tok, day)
    m_split, m_unpriced = activity_split(tok, month)

    per_day = defaultdict(lambda: [0, 0.0])
    for p in month:
        k = local(p["date_created"]).date().isoformat()
        per_day[k][0] += 1
        per_day[k][1] += float(p["amount"] or 0)

    return {
        "date": date,
        "freshness": fresh,
        "day": {
            "total": round(sum(float(p["amount"] or 0) for p in day), 2),
            "count": len(day),
            "methods": by_method(day),
            "transactions": tx,
            "activity": d_split,
            "activity_unpriced_orders": d_unpriced,
            "discounts": discounts(tok, day),
        },
        "month": {
            "from": m_first, "to": date,
            "total": round(sum(float(p["amount"] or 0) for p in month), 2),
            "count": len(month),
            "methods": by_method(month),
            "activity": m_split,
            "activity_unpriced_orders": m_unpriced,
            "days": [{"date": k, "n": v[0], "total": round(v[1], 2)}
                     for k, v in sorted(per_day.items())],
        },
    }


def write_csv(res, out):
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "payments.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["source", "method", "count", "amount"])
        for m in res["day"]["methods"]:
            w.writerow(["Bloowatch", m["method"], m["n"], "%.2f" % m["total"]])
    with open(os.path.join(out, "activity.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["activity", "items", "amount"])
        for k, v in res["day"]["activity"].items():
            w.writerow([k, v["items"], "%.2f" % v["amount"]])
    with open(os.path.join(out, "bloo_tx.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["time", "amount", "method", "order", "placed"])
        for t in res["day"]["transactions"]:
            w.writerow([t["t"], "%.2f" % t["amount"], t["method"], t["order"], t["placed"]])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=None)
    ap.add_argument("--csv", default=None)
    a = ap.parse_args()
    res = run(a.date or today_panama())
    if a.csv:
        write_csv(res, a.csv)
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
