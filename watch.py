"""Watches VOX Egypt (Greater Cairo) for bookable Avengers: Doomsday sessions in MAX/IMAX/GOLD and alerts on Telegram."""
import json, os, sys, time, datetime as dt
import requests
from bs4 import BeautifulSoup

BASE = "https://egy.voxcinemas.com"
FORMATS = ("MAX", "IMAX", "GOLD")  # also the alert sort order; MAX first by request
SKIP_CINEMAS = {"city-centre-alexandria"}
STATE = "state.json"
MIN_BACK_SEATS = 2  # alert only if at least this many free seats in the back half of the hall


def get(url):
    time.sleep(1)  # be gentle: robots.txt disallows query strings
    r = requests.get(url, timeout=20)  # default UA on purpose: a fake browser UA gets dropped by Akamai
    r.raise_for_status()
    return BeautifulSoup(r.text, "html.parser")


def cinemas(soup):
    return [i["value"] for i in soup.select("input[name=c]") if i.get("type") == "checkbox" and i["value"] not in SKIP_CINEMAS]


def dates(soup, today):
    found = {today}
    for a in soup.select("a[href*='showtimes?']"):
        d = a["href"].rsplit("d=", 1)[-1]
        if len(d) == 8 and d.isdigit():
            found.add(d)
    return sorted(found)


def parse(soup, date):
    """-> list of (session_id, cinema, format, date, time, url); url is '' when unavailable. Doomsday only."""
    out = []
    for art in soup.select("article.movie-compare"):
        if "doomsday" not in art.h2.get_text().lower():
            continue
        for h3 in art.select("h3"):
            ol = h3.find_next_sibling("ol")
            for li in ol.find_all("li", recursive=False):
                fmt = li.strong.get_text(strip=True).upper()
                for s in li.select("li[data-id]"):
                    a = s.select_one("a.action.showtime")
                    out.append((s["data-id"], h3.get_text(strip=True), fmt, date,
                                s.get_text(strip=True), a["href"] if a else ""))
    return out


def back_seats(soup):
    """Free seats in the middle-to-back rows. The screen is at the top of the plan, so grid-row 0 (row A) is the BACK."""
    rows = {}
    for td in soup.select("td.seat"):
        c = td["class"]
        if "blank" in c:
            continue
        free = not ({"sold", "allocated"} & set(c))
        rows[int(td["data-grid-row"])] = rows.get(int(td["data-grid-row"]), 0) + free
    order = sorted(rows)
    return sum(rows[r] for r in order[:(len(order) + 1) // 2])


def seat_map(url):
    """Follow VOX's guest booking flow (read-only GETs, nothing selected or held) to the seat plan."""
    s = requests.Session()
    time.sleep(1)
    r = s.get(url, timeout=20)
    link = BeautifulSoup(r.text, "html.parser").find("a", href=lambda h: h and h.endswith("/seats/fetch#seats"))
    if not link and r.url.endswith("/processing"):  # VOX sometimes parks on an interstitial; wait and re-request
        time.sleep(3)
        r = s.get(r.url.replace("/processing", ""), timeout=20)
        link = BeautifulSoup(r.text, "html.parser").find("a", href=lambda h: h and h.endswith("/seats/fetch#seats"))
    if not link:
        raise RuntimeError(f"no guest link: HTTP {r.status_code} {r.url} {len(r.text)}B {r.text[:150]!r}")
    time.sleep(1)
    r = s.get(BASE + link["href"].split("#")[0], timeout=20)  # lands on .../seats/processing
    for _ in range(3):
        time.sleep(2)
        r = s.get(r.url.replace("/processing", ""), timeout=20)
        if "seating-plan" in r.text:
            return BeautifulSoup(r.text, "html.parser")
    raise RuntimeError("seat plan not loaded")


def films(soup):
    return len(soup.select("article.movie-compare"))


def sort_key(s):
    return (FORMATS.index(s[2]), s[3], dt.datetime.strptime(s[4], "%I:%M%p").time())


def fmt_date(d):
    return dt.datetime.strptime(d, "%Y%m%d").strftime("%a %d %b")


def message(new, back={}):
    return "Doomsday premium sessions bookable:\n" + "\n".join(
        f"{s[2]} | {s[1]} | {fmt_date(s[3])} {s[4]} | {'?' if back.get(s[0]) is None else back[s[0]]} back seats | {s[5]}"
        for s in sorted(new, key=sort_key))


def send(text):
    tok, chat = os.getenv("TELEGRAM_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not tok:
        return print("[no telegram creds]\n" + text)
    requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                  json={"chat_id": chat, "text": text, "disable_web_page_preview": True},
                  timeout=20).raise_for_status()


def scrape():
    today = dt.date.today().strftime("%Y%m%d")
    q = lambda d, cs: f"{BASE}/showtimes?" + "&".join(f"c={c}" for c in cs) + f"&d={d}"
    first = get(f"{BASE}/showtimes?d={today}")
    cs = cinemas(first)
    assert cs and films(first), "no cinemas/films parsed on VOX showtimes page"  # far-future dates can be legitimately empty
    sessions = []
    for d in dates(first, today):
        soup = get(q(d, cs))
        sessions += parse(soup, d)
    return sessions


def main():
    state = json.load(open(STATE)) if os.path.exists(STATE) else {}
    state.setdefault("alerted", [])
    try:
        sessions = scrape()
    except Exception as e:
        err = f"{type(e).__name__}: {e}"
        if state.get("error") != err:
            send("Doomsday watcher error: " + err)
        state["error"] = err
        return json.dump(state, open(STATE, "w"))
    state["error"] = None
    hits = [s for s in sessions if s[2] in FORMATS and s[5]]
    good, back = [], {}
    for s in hits:
        back[s[0]] = None  # unknown: alert anyway rather than miss it
        for _ in range(2):  # one retry; VOX sometimes answers the flow with a throttled page
            try:
                back[s[0]] = back_seats(seat_map(s[5]))
                break
            except Exception as e:
                print("seat check failed", s[0], e)
                time.sleep(3)
        if back[s[0]] is None or back[s[0]] >= MIN_BACK_SEATS:
            good.append(s)
    new = [s for s in good if s[0] not in state["alerted"]]
    if new:
        send(message(new, back))
    state["alerted"] = [s[0] for s in good]  # sold-out -> bookable later counts as new
    today = dt.date.today().isoformat()
    if state.get("heartbeat") != today:
        send(f"Doomsday watcher alive: {len(sessions)} Doomsday sessions checked, {len(hits)} premium bookable, {len(good)} with {MIN_BACK_SEATS}+ back seats.")
        state["heartbeat"] = today
    json.dump(state, open(STATE, "w"))


if __name__ == "__main__":
    main()
