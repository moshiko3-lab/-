#!/usr/bin/env python3
"""A photograph of tomorrow's board, taken from Shokogi Manager.

    python3 shot_manager.py --date 2026-12-24 --out /tmp/board.png

shot.py photographs the planner inside Bloowatch. When Bloowatch is closed there
will be no such page, and Moshe asked -- three times, in those words -- for a
photograph rather than a drawing. So this takes the same kind of picture from
the manager's own planning grid, which lays the day out the same way: the crew
down the side, the hours across the top, a bar for every booking.

The view is "Staff - 7d vertical". It was compared with the crew list read off
Bloowatch's own board on 23/12/2026 and the rows came out in the same order,
headings and all -- including the two places where the order could not be worked
out from the data alone.

The grid shows a week, so the picture is clipped to one day: the labels down the
left, plus that day's own block. Everything else is cropped away, the way shot.py
clips Bloowatch's planner to its box.

**Credentials come from the environment and are never printed.** Signing in with
a Bloowatch account leaves the app reading Bloowatch; MANAGER_EMAIL and
MANAGER_PASSWORD connect it to the manager's own database, which is what it needs
once Bloowatch is gone. Without them the picture is still drawn by the manager,
from data Bloowatch is still serving it.
"""
import argparse
import datetime as dt
import json
import os
import sys

URL = os.environ.get("MANAGER_APP", "https://shokogi-manager.vercel.app")
PANAMA = dt.timezone(dt.timedelta(hours=-5))
# Bloowatch's own planner, the one shot.py photographs, is set to "Staff - 7D
# horizontal": the days stack one under another, each a full-width panel with
# the crew down its side. That is why a day there is a single object to clip.
# The manager offers a view of the same name. "vertical" was tried first on the
# guess that it meant the crew ran down the side; it means the days do, side by
# side as columns, which is what made one day so hard to cut out.
VIEW = os.environ.get("MANAGER_VIEW", "Staff - 7d horizontal")
# the viewport the page is rendered at; the screenshot comes back at twice
# this because of device_scale_factor, and the boxes are in CSS pixels
_PAGE_CSS_WIDTH = 2000


def tomorrow():
    return (dt.datetime.now(PANAMA).date() + dt.timedelta(days=1)).isoformat()


def _sign_in(page, log):
    """Get the app open and reading the manager's database.

    The session is handed to the browser rather than typed into the page. The
    app keeps its database session in localStorage under 'sb.session' (its
    supa.js), and manager.session() already produces exactly that, so the page
    can be loaded already connected. Typing into the banner's form worked only
    sometimes -- it raced the page's own rendering, and when it failed it failed
    as a bare timeout that said nothing about why.

    The app then asks for its OWN sign-in -- a username and a password, not an
    e-mail -- and localStorage does not open that door. That is filled in next.

    The Bloowatch sign-in is still offered, because the app falls back to it and
    because an environment without the app account must keep working. It is the
    second choice now, not the first.
    """
    sess = None
    try:
        import manager
        sess = manager.session()
    except Exception as e:                                     # noqa: BLE001
        log("could not sign in to the manager (%s)" % e)

    page.goto(URL, wait_until="domcontentloaded", timeout=60_000)
    if sess:
        page.evaluate("(s) => localStorage.setItem('sb.session', JSON.stringify(s))", sess)
        page.reload(wait_until="networkidle", timeout=60_000)
        page.wait_for_timeout(6000)
        state = page.evaluate(
            "() => { const e = document.getElementById('dbBar');"
            " return !e ? 'no banner' : (e.hidden ? 'hidden' : 'showing'); }")
        if state in ("no banner", "hidden"):
            log("connected to the manager's database (session handed to the page)")
        else:
            log("the database session was not accepted; the banner is still showing")
    else:
        log("MANAGER_USER/MANAGER_PASSWORD are not set: the page reads from "
            "Bloowatch, which it cannot do once Bloowatch is closed")
        page.wait_for_timeout(2000)

    # The app has TWO sign-ins and they are not the same door. 'sb.session'
    # satisfies the database bar; the front door is the app's own form, the one
    # with a username instead of an e-mail, and nothing in localStorage opens
    # it. On 24/12/2026 the rota reached the staff group as a DRAWING because
    # this step did not exist: the database session was accepted, the page went
    # on asking to "Sign in to continue", and the code jumped straight to the
    # Bloowatch form -- which sits inside a collapsed <details> and stays
    # hidden, so the wait timed out and evening.py drew the board instead. The
    # drawing is honest but it is not what the board looks like, and the staff
    # group can tell. Try this door first, always.
    if "Sign in to continue" not in page.inner_text("body"):
        return
    user = os.environ.get("MANAGER_USER", "")
    password = os.environ.get("MANAGER_PASSWORD", "")
    if user and password:
        page.fill("#appUser", user)
        page.fill("#appPass", password)
        page.press("#appPass", "Enter")
        page.wait_for_timeout(9000)
        if "Sign in to continue" not in page.inner_text("body"):
            log("signed in to the app with its own username and password")
            return
        log("the app refused MANAGER_USER/MANAGER_PASSWORD; "
            "falling back to the Bloowatch sign-in")
    else:
        log("MANAGER_USER/MANAGER_PASSWORD are not set; "
            "falling back to the Bloowatch sign-in")

    # the Bloowatch form, inside a <details> that is opened outright rather than
    # clicked: clicking its <summary> races the page's own rendering
    page.wait_for_selector("#lgSchool", state="attached", timeout=30_000)
    page.evaluate("""() => {
        for (const d of document.querySelectorAll('details'))
          if (/Bloowatch/i.test(d.textContent || '')) d.open = true;
      }""")
    page.locator("#lgSchool").wait_for(state="visible", timeout=20_000)
    page.fill("#lgSchool", os.environ.get("MANAGER_SCHOOL", "shokogi"))
    page.fill("#lgUser", os.environ.get("BLOOWATCH_EMAIL", ""))
    page.fill("#lgPass", os.environ.get("BLOOWATCH_PASSWORD", ""))
    page.press("#lgPass", "Enter")
    page.wait_for_timeout(14_000)
    if "Sign in to continue" in page.inner_text("body"):
        raise RuntimeError("the manager refused the Bloowatch sign-in")


def _open_grid(page, log):
    page.evaluate("""() => {
        const hit = [...document.querySelectorAll('button,a,[role=\"button\"]')]
          .find(e => /^(date_range\\s*)?Planning$/i.test((e.innerText || '').trim()));
        if (hit) hit.click();
      }""")
    page.wait_for_timeout(9000)
    sel = page.locator(".agsel").first
    if VIEW.upper() not in (sel.inner_text() or "").upper():
        sel.click()
        page.wait_for_timeout(2500)
        page.get_by_text(VIEW, exact=True).first.click()
        page.wait_for_timeout(8000)
    log("view: " + (page.locator(".agsel").first.inner_text() or "").strip())




def _frame_one_day(page, date, log):
    """Narrow the window to one day and scroll that day next to the labels.

    This is how shot.py gets a clean picture out of Bloowatch -- except that
    Bloowatch renders a panel per day, so it can simply clip one. The manager
    lays every staff row across the whole week, so there is nothing to clip:
    cutting the labels and the day apart and pasting them together leaves a
    seam, and Moshe said so.

    So the window itself becomes the frame. Measure the labels and one column,
    make the viewport exactly that wide, scroll the day up against the labels,
    and the whole page is the day. Nothing is cut and nothing is joined.
    """
    m = page.evaluate("""(want) => {
        const norm = (s) => (s || '').toUpperCase().replace(/\s+/g, ' ').trim();
        const DAY = /^(MON|TUE|WED|THU|FRI|SAT|SUN) \d{1,2} [A-Z]{3}/;
        const heads = new Map();
        for (const e of document.querySelectorAll('div,span,th,td,a,button,h1,h2,h3,h4,p')) {
          const t = norm(e.innerText), mm = t.match(DAY);
          if (!mm || t.length > mm[0].length + 80) continue;
          const r = e.getBoundingClientRect();
          if (!r.width || !r.height) continue;
          const prev = heads.get(mm[0]);
          if (!prev || r.width * r.height < prev.width * prev.height) heads.set(mm[0], r);
        }
        const cols = [...heads.entries()].sort((a, b) => a[1].x - b[1].x);
        const i = cols.findIndex(([k]) => k === want);
        if (i < 0) return {found: cols.map(([k]) => k)};
        const mid = (r) => r.x + r.width / 2;
        const here = mid(cols[i][1]);
        const span = cols.length > 1
          ? Math.abs(mid(cols[i + 1] ? cols[i + 1][1] : cols[i - 1][1]) - here) : 500;
        const lab = [...document.querySelectorAll('div,span,td,th')]
          .find((e) => /^MANAGERS$/i.test((e.innerText || '').trim())
                       && e.getBoundingClientRect().width > 0);
        const l = lab ? lab.getBoundingClientRect() : null;
        // the element that actually scrolls sideways
        let sc = null;
        for (const e of document.querySelectorAll('*')) {
          if (e.scrollWidth > e.clientWidth + 40 && e.clientWidth > 300) {
            const r = e.getBoundingClientRect();
            if (r.width > 300 && (!sc || r.width > sc.w)) sc = {e, w: r.width};
          }
        }
        if (sc) sc.e.setAttribute('data-shotscroll', '1');
        return {left: here - span / 2, span,
                labelLeft: l ? l.x : 0, labelRight: l ? l.right : 0,
                scroller: !!sc};
      }""", _header(date))
    if m.get("found") is not None:
        raise RuntimeError("the grid shows %s, not %s" % (m["found"], date))

    labels = max(0, m["labelRight"] - m["labelLeft"])
    width = int(labels + m["span"] + 24)
    log("labels %dpx + one day %dpx -> window %dpx" % (labels, m["span"], width))
    page.set_viewport_size({"width": width, "height": 1300})
    page.wait_for_timeout(2500)

    # put the day right after the labels
    moved = page.evaluate("""(want) => {
        const norm = (s) => (s || '').toUpperCase().replace(/\s+/g, ' ').trim();
        const sc = document.querySelector('[data-shotscroll]');
        if (!sc) return false;
        const head = [...document.querySelectorAll('div,span,th,td')]
          .find((e) => norm(e.innerText).startsWith(want)
                       && e.getBoundingClientRect().width > 0);
        if (!head) return false;
        const r = head.getBoundingClientRect(), s = sc.getBoundingClientRect();
        sc.scrollLeft += (r.x - s.x) - 2;
        return true;
      }""", _header(date))
    page.wait_for_timeout(2500)
    log("scrolled the day next to the labels" if moved
        else "no sideways scroller found; the window alone frames the day")
    return True

def _one_day(page, date, log):
    """Put the grid on a single day, so it fills the page and needs no cropping.

    The gear holds "Go to date" and a range control that starts on "Week".
    Moshe asked for this rather than a crop, and he was right: a day opened to
    the full width reads the way the board on the wall does, and the picture
    stops depending on where the columns happen to fall.

    Returns True when the grid really is showing one day.
    """
    page.locator('[title="Settings"]').first.click()
    page.wait_for_timeout(2000)
    # the range: a <select> if it is one, otherwise whatever carries "Week"
    done = page.evaluate("""() => {
        const wanted = /^(day|1 day|one day|יום)$/i;
        for (const sel of document.querySelectorAll('select')) {
          const opt = [...sel.options].find((o) => wanted.test((o.textContent || '').trim()));
          if (opt) {
            sel.value = opt.value;
            sel.dispatchEvent(new Event('change', {bubbles: true}));
            return 'select:' + opt.textContent.trim();
          }
        }
        for (const e of document.querySelectorAll('button,[role="menuitem"],li,label')) {
          if (!(e.offsetWidth || e.offsetHeight)) continue;
          if (wanted.test((e.innerText || '').trim())) { e.click(); return 'click:' + e.innerText.trim(); }
        }
        return '';
      }""")
    if done:
        log("range set to a single day (%s)" % done)
    page.wait_for_timeout(2500)

    # "Go to date", so the single day is the one the rota is for
    try:
        box = page.get_by_label("Go to date").first
        if not box.count():
            box = page.locator('input[type="date"]').first
        box.fill(date)
        box.press("Enter")
        page.wait_for_timeout(3000)
        log("went to " + date)
    except Exception as e:                                     # noqa: BLE001
        log("could not set the date on the grid (%s)" % type(e).__name__)

    page.keyboard.press("Escape")
    page.wait_for_timeout(2500)
    return bool(done)

def _header(date):
    d = dt.date.fromisoformat(date)
    return "%s %d %s" % (d.strftime("%a").upper(), d.day, d.strftime("%b").upper())


def _day_box(page, date):
    """The day's own band, from its header down to the next day's.

    In the horizontal view the days stack one under another, each a full-width
    band holding its own crew column, hour ruler and bookings -- the same shape
    Bloowatch gives, which is why shot.py can clip a day there in one piece.
    So there is nothing to join here: one rectangle is the day.
    """
    return page.evaluate(
        """(want) => {
          const norm = (s) => (s || '').toUpperCase().replace(/\\s+/g, ' ').trim();
          const DAY = /^(MON|TUE|WED|THU|FRI|SAT|SUN) \\d{1,2} [A-Z]{3}/;
          const heads = new Map();
          for (const e of document.querySelectorAll('div,span,th,td,a,button,h1,h2,h3,h4,p')) {
            const t = norm(e.innerText), m = t.match(DAY);
            if (!m || t.length > m[0].length + 80) continue;
            const r = e.getBoundingClientRect();
            if (!r.width || !r.height) continue;
            const prev = heads.get(m[0]);
            if (!prev || r.width * r.height < prev.width * prev.height) heads.set(m[0], r);
          }
          // stacked days: order them down the page, not across it
          const rows = [...heads.entries()].sort((a, b) => a[1].y - b[1].y);
          const i = rows.findIndex(([k]) => k === want);
          if (i < 0) return {found: rows.map(([k]) => k)};
          const top = rows[i][1].y + window.scrollY - 6;
          // the band ends where the next day starts, or at the last row of this one
          let bottom;
          if (rows[i + 1]) {
            bottom = rows[i + 1][1].y + window.scrollY - 1;
          } else {
            const last = [...document.querySelectorAll('div,span,td,th')]
              .filter((e) => /^PHOTOGRAPHERS$/i.test((e.innerText || '').trim()))
              .map((e) => e.getBoundingClientRect().bottom + window.scrollY)
              .filter((b) => b > top);
            bottom = last.length ? Math.min(...last) + 10 : top + 1000;
          }
          const el = document.scrollingElement;
          // start at the crew labels, not at 0: the app's side rail is to their
          // left and has no business in a picture of the day
          const lab = [...document.querySelectorAll('div,span,td,th')]
            .filter((e) => /^MANAGERS$/i.test((e.innerText || '').trim()))
            .map((e) => e.getBoundingClientRect())
            .filter((r) => r.width > 0 && r.y + window.scrollY >= top - 4);
          const left = lab.length ? Math.max(0, lab[0].x + window.scrollX - 1) : 0;
          return {day: {x: left, y: Math.max(0, top),
                        width: Math.min(el.scrollWidth, window.innerWidth) - left,
                        height: Math.max(120, bottom - top)},
                  labels: null};
        }""", _header(date))


def _crew(page, box):
    """The crew down the side of that day, in the board's own order.

    shot.py reads this off Bloowatch's board rather than working it out, and
    the same reasoning applies here: the order has two places where it cannot
    be derived from the data (a heading and its people share a position, and so
    do two managers), and the board already knows. Reading it off the page is
    not a shortcut, it is the only source that is right by construction.

    Shape matches shot.py --crew-out exactly: [{"name": ..., "off": ...}], the
    group headings included, because rota.py and board.py both expect them.
    """
    return page.evaluate(
        """(box) => {
          const rows = [];
          const top = box.y, bottom = box.y + box.height, left = box.x;
          for (const e of document.querySelectorAll('div,span,td,th')) {
            if (e.children.length) continue;
            const t = (e.innerText || '').trim();
            if (!t || t.length > 40) continue;
            const r = e.getBoundingClientRect();
            const y = r.y + window.scrollY, x = r.x + window.scrollX;
            if (y < top || y > bottom) continue;
            if (x - left > 30) continue;                 // the label column only
            if (r.height < 10 || r.height > 60) continue;
            if (/^(unassigned|\\d{1,2}:\\d{2}|\\d{1,2})$/i.test(t)) continue;
            rows.push({name: t, y: Math.round(y)});
          }
          rows.sort((a, b) => a.y - b.y);
          // a row is off when its own strip says so
          const offAt = [];
          for (const e of document.querySelectorAll('div,span,td')) {
            if (!/^time off$/i.test((e.innerText || '').trim())) continue;
            const r = e.getBoundingClientRect();
            const y = r.y + window.scrollY;
            if (y >= top && y <= bottom) offAt.push(y + r.height / 2);
          }
          const out = [];
          for (const r of rows) {
            if (out.length && out[out.length - 1].name === r.name) continue;
            out.push({name: r.name, y: r.y, off: false});
          }
          // Each Time Off strip marks ONE row: the nearest. A tolerance instead
          // of a nearest-match gave six off on 24/12 where the board shows
          // three, because a row inherited its neighbour's strip -- Shaked was
          // marked off from Yuval's, and Victor from Dylan's.
          for (const o of offAt) {
            let best = -1, dist = Infinity;
            out.forEach((r, i) => {
              const d = Math.abs(r.y - o);
              if (d < dist) { dist = d; best = i; }
            });
            if (best >= 0 && dist <= 40) out[best].off = true;
          }
          return out.map((r) => ({name: r.name, off: r.off}));
        }""", box)


def _join(whole, box, out):
    """One rectangle out of the page: the day's band.

    It is called _join for what it used to do. In the side-by-side view the
    labels and the day sat apart and had to be cut out and pasted together,
    which left the seam Moshe rejected. In the horizontal view the band already
    holds both, so there is one crop and nothing to paste.
    """
    from PIL import Image
    im = Image.open(whole)
    r = box["day"]
    k = im.width / max(1, _PAGE_CSS_WIDTH)
    im.crop((int(r["x"] * k), int(r["y"] * k),
             int((r["x"] + r["width"]) * k),
             int((r["y"] + r["height"]) * k))).save(out, optimize=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--date", help="YYYY-MM-DD, default tomorrow in Panama")
    ap.add_argument("--out", default="board-manager.png")
    ap.add_argument("--full", default="", help="also save the whole page here")
    ap.add_argument("--crew-out", dest="crew_out", default="",
                    help="write the crew of that day as JSON, the same shape "
                         "shot.py --crew-out writes: one visit to the board "
                         "gives both the picture and the names")
    ap.add_argument("--narrow", action="store_true",
                    help="try to frame one day by narrowing the window. It cuts "
                         "the crew names off, because the labels scroll with the "
                         "grid; kept only so the attempt is not repeated.")
    a = ap.parse_args()
    date = a.date or tomorrow()

    def log(m):
        print(m, file=sys.stderr)

    # shot.py already solved both of these: finding whichever Chromium this
    # machine carries (Playwright's own is often the wrong build here) and
    # handing the browser the session's proxy. Reused rather than repeated.
    import shot
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = shot._launch(p, [])
        try:
            page = b.new_page(viewport={"width": 2000, "height": 1300},
                              device_scale_factor=2)
            _sign_in(page, log)
            _open_grid(page, log)
            page.wait_for_timeout(2000)
            single = False
            if a.narrow:
                # Narrowing the window to one column looked like the way to get
                # what Bloowatch gives -- a whole page that is one day. It is
                # not: the crew labels are not sticky, so scrolling the day into
                # place scrolls the names half out of the picture, and a slice
                # of the next day still shows. Kept behind a flag as a finding,
                # not as the default.
                try:
                    single = _frame_one_day(page, date, log)
                except Exception as e:                         # noqa: BLE001
                    log("could not frame the day in the window (%s)" % e)
            if a.full:
                page.screenshot(path=a.full, full_page=True)
            box = None if single else _day_box(page, date)
            if box and box.get("found") is not None:
                raise RuntimeError("the grid does not show %s. Day headers "
                                   "found: %s" % (date, box["found"]))
            if not single and not box:
                raise RuntimeError("no day headers at all on the grid for %s"
                                   % date)
            if a.crew_out and box:
                rows = _crew(page, box["day"])
                with open(a.crew_out, "w", encoding="utf-8") as f:
                    json.dump(rows, f, ensure_ascii=False)
                log("crew: %d rows, %d off"
                    % (len(rows), sum(1 for r in rows if r["off"])))
            if single:
                # the day already fills the page: nothing to cut or join
                page.screenshot(path=a.out, full_page=True)
                box = None
                whole = ""
            else:
                whole = a.out + ".page.png"
                page.screenshot(path=whole, full_page=True)
        finally:
            b.close()
    if whole:
        _join(whole, box, a.out)
        os.remove(whole)
    print(a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
