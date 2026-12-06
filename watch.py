"""Watches VOX Egypt (Greater Cairo) for bookable Avengers: Doomsday sessions in MAX/IMAX/GOLD and alerts on Telegram."""
import json, os, sys, time, datetime as dt
import requests
from bs4 import BeautifulSoup

BASE = "https://egy.voxcinemas.com"
FORMATS = ("MAX", "IMAX", "GOLD")  # also the alert sort order; MAX first by request
SKIP_CINEMAS = {"city-centre-alexandria"}
STATE = "state.json"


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


def films(soup):
    return len(soup.select("article.movie-compare"))


def sort_key(s):
    return (FORMATS.index(s[2]), s[3], dt.datetime.strptime(s[4], "%I:%M%p").time())


def fmt_date(d):
    return dt.datetime.strptime(d, "%Y%m%d").strftime("%a %d %b")


def message(new):
    return "Doomsday premium sessions bookable:\n" + "\n".join(
        f"{s[2]} | {s[1]} | {fmt_date(s[3])} {s[4]} | {s[5]}" for s in sorted(new, key=sort_key))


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
    new = [s for s in hits if s[0] not in state["alerted"]]
    if new:
        send(message(new))
    state["alerted"] = [s[0] for s in hits]  # sold-out -> bookable later counts as new
    today = dt.date.today().isoformat()
    if state.get("heartbeat") != today:
        send(f"Doomsday watcher alive: {len(sessions)} Doomsday sessions checked, {len(hits)} premium bookable.")
        state["heartbeat"] = today
    json.dump(state, open(STATE, "w"))


if __name__ == "__main__":
    main()
