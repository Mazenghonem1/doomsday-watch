# Doomsday premium-screen watcher: build plan

Build a free bot that watches Egyptian cinemas for **Avengers: Doomsday** sessions in **IMAX, MAX or GOLD**. When one is bookable, it sends a **Telegram alert**. The user books by hand from their phone.

The bot does not book, hold seats or pay. It also does not check seats.

The user approved every decision below. Do not reopen them. If an assumption fails, stop and ask the user. Do not invent a workaround. The stop points are listed in "Build order".

## Facts (researched 2026-12-06)

- **Doomsday has no IMAX in Egypt yet.**
  - Dune: Part Three holds the IMAX screens from about Dec 17 for a window of roughly 3 weeks.
  - Doomsday's MAX/4DX sessions are listed as "Infinity Vision".
  - Many Dec 16–19 premium sessions at Almaza already show as unavailable.
- **VOX Egypt** (`https://egy.voxcinemas.com`):
  - The site is Akamai Bot Manager, not Cloudflare. Plain curl with its default user agent got HTTP 200. curl with a Chrome user agent got no response, probably because the TLS fingerprint didn't match the claimed browser. **So send the default `requests` user agent first.**
  - Cinema showtimes are server-rendered HTML: `/showtimes?c=<cinema-slug>&d=YYYYMMDD`. `c=` can be repeated. Almaza's slug is `city-centre-almaza`.
  - Film pages: `/movies/avengers-doomsday` and `/movies/avengers-doomsday-infinity-vision`. Both take `?d=YYYYMMDD`. Do not hardcode slugs. Match `doomsday` in the title, case-insensitive.
  - Markup:
    - Each cinema is an `<h3>` holding the cinema name.
    - Each format is a `<strong>`: IMAX / GOLD / MAX / 4DX / Standard.
    - Each session is `<li data-id="0047-276882">`, where the ID is the cinema code plus the session ID.
    - A bookable session contains `<a class="action showtime" href="https://egy.voxcinemas.com/booking/<id>">`.
    - A sold-out or unavailable session contains `<span class="action showtime unavailable">`.
  - Cinema codes seen: Almaza 0047, Mall of Egypt 0028, Alexandria 0032.
  - The date strip on the page lists the dates on sale. Read the dates from it instead of guessing.
  - robots.txt disallows URLs with a query string. The user accepted this: poll gently, at most every 5 minutes.
- **elCinema** (`https://elcinema.com`):
  - It books the Zayed "Plaza" IMAX (Americana Plaza) and the Scene Cinemas IMAX at District 5 in New Cairo.
  - There's no bot protection, and robots.txt allows everything.
  - Theater pages: Zayed `https://elcinema.com/en/theater/3101134/`, Scene D5 `https://elcinema.com/en/theater/3101567/`. Each has a week of date tabs with times and prices.
  - Doomsday work_id is `2097036`.
  - Booking link: `https://elcinema.com/en/booking/2097036/<theater_id>/`.
  - The theater page markup **has not been inspected yet**. Save a real copy first, then write the parser against it.

## Scope

| Cinema | Formats watched | Source |
|---|---|---|
| VOX City Centre Almaza | IMAX, MAX, GOLD | VOX |
| Every other VOX in Greater Cairo (read the cinema list from the VOX site, skip Alexandria) | MAX, GOLD (IMAX if it ever appears) | VOX |
| Zayed Plaza IMAX (3101134) | IMAX | elCinema |
| Scene D5 IMAX (3101567) | IMAX | elCinema |

- Never alert on Standard or 4DX.
- **Match rule:** the title contains `doomsday`, the format is IMAX, MAX or GOLD, and the session is bookable. On VOX that means it has a booking link.
- Check every date the site offers. There is no cutoff date.

## Behaviour

- **First run:** alert every matching session that is bookable right now. The user wants this; it doubles as a live test.
- **After that:** alert only for session IDs the bot hasn't alerted on before. A sold-out session that later becomes bookable counts as new, so track the IDs that were bookable at the last alert.
- **Message format:** one Telegram message per run that has new sessions.
  - Sort by format (IMAX, then MAX, then GOLD), then by earliest date and time.
  - Each line: format, cinema, date, time, booking link.
- **Heartbeat:** one "alive" message a day, with the number of sessions checked.
- **Failures:** if a site is unreachable or the parsing finds zero films on a page that should have some, send one error message. Don't send it again for the same error until a run succeeds.

## Stack and hosting

- **Code:** Python 3.12, `requests` and `beautifulsoup4` only, in one `watch.py`. No browser, no framework.
- **Repo:** public on GitHub, so Actions minutes are unlimited. No personal data goes in the code.
- **Secrets:** `TELEGRAM_TOKEN` and `TELEGRAM_CHAT_ID` live in GitHub Secrets.
- **Workflow:** `.github/workflows/watch.yml` with two triggers:
  - `workflow_dispatch`. cron-job.org calls this every 5 minutes through the GitHub API, using a fine-grained personal access token with Actions read/write on this repo only.
  - `schedule: */5 * * * *` as a backup.
  - Set `concurrency` with cancel-in-progress set to false, so two runs never overlap.
- **State:** a `state.json` holding the alerted session IDs, the last heartbeat date and the last error. Keep it between runs with `actions/cache`. Restore it with a `restore-keys` prefix and save it under a key that is unique per run. Losing the state only causes one repeat alert, which is acceptable.
- **Pacing:** about 1 second between requests and a 20-second timeout. A run makes one request per VOX date, plus 2 elCinema pages.

## Build order

1. **Test from GitHub first.** Before any parsing, write a minimal workflow that fetches one VOX showtimes page (Almaza, today's date) and the Zayed elCinema page. Log the HTTP status and the response size.
   - If VOX blocks GitHub (a 403, a timeout, or an Akamai challenge page): check whether elCinema lists VOX cinemas' Doomsday sessions. If it does, use elCinema for VOX too. If it doesn't, **stop and ask the user**. The options are running the VOX check on their Mac when it's on, or Oracle's free always-on server.
2. **Save real pages.** Store one real VOX showtimes page and one real elCinema theater page under `fixtures/`.
3. **Write the parsers.** Each returns a list of `(session_id, cinema, format, date, time, url)`.
   - Add one `test_watch.py` that runs both parsers on the fixtures and checks for known sessions, both bookable and unavailable. Run it with plain `python test_watch.py`, using `assert` and no pytest.
4. **Add alerting.** Add the comparison against the saved state, sorting, the Telegram message, the heartbeat and the error message.
5. **Add the full workflow and README.**
   - The README covers the user's manual steps: create the bot with @BotFather, get the chat ID, add the secrets, create the GitHub personal access token, and set up the cron-job.org job (POST to `https://api.github.com/repos/<user>/<repo>/actions/workflows/watch.yml/dispatches` with body `{"ref":"main"}`).
6. **Live check.** Trigger the workflow by hand and confirm the first alert arrives with the MAX/GOLD sessions on sale now.

## Out of scope (don't build these)

- Holding seats, paying, checking seat maps, or choosing seats. The user picks the middle of the last row themselves.
- Any format or cinema outside the Scope table.
