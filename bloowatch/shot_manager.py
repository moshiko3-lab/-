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
import os
import sys

URL = os.environ.get("MANAGER_APP", "https://shokogi-manager.vercel.app")
PANAMA = dt.timezone(dt.timedelta(hours=-5))
VIEW = "Staff - 7d vertical"


def tomorrow():
    return (dt.datetime.now(PANAMA).date() + dt.timedelta(days=1)).isoformat()


def _sign_in(page, log):
    """The Bloowatch account, then the app account if one is configured."""
    page.goto(URL, wait_until="networkidle", timeout=60_000)
    page.wait_for_timeout(2000)
    # the Bloowatch form sits inside a <details>; its boxes have a size even
    # while hidden, so it is opened outright rather than by clicking <summary>,
    # which races the page's own rendering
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

    # named to mirror BLOOWATCH_EMAIL / BLOOWATCH_PASSWORD, which sit beside
    # them on the same environment: Moshe asked for this to work exactly the
    # way the Bloowatch sign-in already does. The older pair still works.
    user = os.environ.get("MANAGER_EMAIL") or os.environ.get("MANAGER_USER")
    pw = os.environ.get("MANAGER_PASSWORD") or os.environ.get("MANAGER_PASS")
    if user and pw:
        try:
            page.fill("#appUser", user)
            page.fill("#appPass", pw)
            page.get_by_role("button", name="Connect").first.click()
            page.wait_for_timeout(8000)
            log("connected to the manager's database")
        except Exception as e:                                 # noqa: BLE001
            log("could not connect to the database (%s); the page will read "
                "from Bloowatch" % type(e).__name__)
    else:
        log("MANAGER_EMAIL/MANAGER_PASSWORD are not set: the page reads from "
            "Bloowatch, which it cannot do once Bloowatch is closed")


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
    """Where that one day sits in the week, plus the labels down the left."""
    d = dt.date.fromisoformat(date)
    want = "%s %d %s" % (d.strftime("%a").upper(), d.day, d.strftime("%b").upper())
    return page.evaluate(
        """(want) => {
          const norm = (s) => (s || '').toUpperCase().replace(/\\s+/g, ' ').trim();
          // The day header is not a leaf: its box also holds the "..." day menu.
          // So take every element whose text starts with the header and keep the
          // smallest, which is the header itself rather than the whole grid.
          // There is no per-day container to find: every staff row is one row
          // across the whole week, so the days exist only as geometry. Two
          // attempts at a DOM container both returned the same three-day box,
          // which is what proved it. So the column is measured instead: the day
          // headers are centred over their columns, and the gap between two
          // neighbouring centres is exactly one column wide.
          const DAY = /^(MON|TUE|WED|THU|FRI|SAT|SUN) \\d{1,2} [A-Z]{3}/;
          const heads = new Map();
          for (const e of document.querySelectorAll('div,span,th,td,a,button,h1,h2,h3,h4,p')) {
            const t = norm(e.innerText);
            const m = t.match(DAY);
            // the header cell carries the day and little else: its own "..."
            // menu, sometimes the hour ruler. A whole row of bookings does not.
            if (!m || t.length > m[0].length + 80) continue;
            const r = e.getBoundingClientRect();
            if (!r.width || !r.height) continue;
            const prev = heads.get(m[0]);
            if (!prev || r.width * r.height < prev.width * prev.height) heads.set(m[0], r);
          }
          const cols = [...heads.entries()].sort((a, b) => a[1].x - b[1].x);
          const i = cols.findIndex(([k]) => k === want);
          // a miss here is worth seeing rather than guessing at, so the days
          // the grid does show come back with the failure
          if (i < 0) return {found: cols.map(([k, r]) => k + ' @' + Math.round(r.x))};
          const mid = (r) => r.x + r.width / 2;
          const centre = mid(cols[i][1]);
          // one column = the distance between neighbouring header centres
          const span = cols.length > 1
            ? Math.abs(mid(cols[i + 1] ? cols[i + 1][1] : cols[i - 1][1]) - centre)
            : cols[i][1].width * 2;
          const c = {x: centre - span / 2, y: cols[i][1].y,
                     width: span, height: cols[i][1].height};
          const leaf = (re) => [...document.querySelectorAll('div,span,td,th')]
            .find((e) => re.test((e.innerText || '').trim()) && e.getBoundingClientRect().width > 0);
          // left edge: the crew labels; bottom: the last row, not the empty page
          const first = leaf(/^MANAGERS$/i), last = leaf(/^PHOTOGRAPHERS$/i);
          const l = first ? first.getBoundingClientRect() : null;
          const b = last ? last.getBoundingClientRect() : null;
          // The labels are on the left and the day is somewhere to the right,
          // so one rectangle holding both also holds every day in between. The
          // two strips are returned separately and joined after the picture is
          // taken -- which is also how the grid itself reads, labels then day.
          const y = c.y - 10;
          const bottom = b ? b.bottom + 10 : y + 900;
          const top = Math.max(0, y + window.scrollY);
          const height = Math.max(120, bottom - y);
          return {
            labels: l ? {x: Math.max(0, l.x + window.scrollX - 8), y: top,
                         width: (l.x + l.width) - l.x + 16, height: height} : null,
            day: {x: Math.max(0, c.x + window.scrollX), y: top,
                  width: c.width, height: height}};
        }""", want)


def _join(whole, box, out):
    """The labels strip and the day's strip, side by side, as one picture."""
    from PIL import Image
    im = Image.open(whole)
    # the screenshot is taken at device_scale_factor 2, the boxes are CSS pixels
    k = im.width / max(1, _css_width(im))
    def cut(r):
        return im.crop((int(r["x"] * k), int(r["y"] * k),
                        int((r["x"] + r["width"]) * k),
                        int((r["y"] + r["height"]) * k)))
    day = cut(box["day"])
    if not box.get("labels"):
        day.save(out, optimize=True)
        return
    lab = cut(box["labels"])
    joined = Image.new("RGB", (lab.width + day.width, max(lab.height, day.height)),
                       (255, 255, 255))
    joined.paste(lab, (0, 0))
    joined.paste(day, (lab.width, 0))
    joined.save(out, optimize=True)


_PAGE_CSS_WIDTH = 2000


def _css_width(im):
    return _PAGE_CSS_WIDTH


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--date", help="YYYY-MM-DD, default tomorrow in Panama")
    ap.add_argument("--out", default="board-manager.png")
    ap.add_argument("--full", default="", help="also save the whole page here")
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
