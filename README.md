# Doomsday premium-screen watcher

Alerts on Telegram when **Avengers: Doomsday** sessions in MAX, IMAX or GOLD become bookable at VOX Egypt (Greater Cairo; Alexandria skipped). It doesn't book anything. Source: `watch.py`. Run the check with `python test_watch.py`.

## Setup (manual steps)

1. **Bot:** message @BotFather, `/newbot`, copy the token.
2. **Chat ID:** send your bot any message, then open `https://api.telegram.org/bot<TOKEN>/getUpdates` and copy `message.chat.id`.
3. **Secrets:** repo Settings > Secrets and variables > Actions: add `TELEGRAM_TOKEN` and `TELEGRAM_CHAT_ID`.
4. **GitHub token:** Settings > Developer settings > Fine-grained tokens. Only this repo, permission *Actions: Read and write*.
5. **cron-job.org:** new job every 5 minutes, `POST https://api.github.com/repos/<user>/<repo>/actions/workflows/watch.yml/dispatches`, body `{"ref":"main"}`, headers `Authorization: Bearer <token>`, `Accept: application/vnd.github+json`, `Content-Type: application/json`.
6. Run the workflow once by hand (Actions tab > watch > Run workflow). The first run alerts every session bookable now.

The built-in `schedule` trigger is a backup (GitHub often delays it).
