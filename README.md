# Live YouTube trends

A public page that refreshes itself. GitHub runs `fetch.py` about every 5 minutes and publishes `site/`.

## Setup (once)
1. Free key: https://console.cloud.google.com/ -> new project -> enable "YouTube Data API v3" -> Credentials -> Create API key. Restrict it to that API.
2. In the public repository: Settings -> Secrets and variables -> Actions -> New repository secret, name `YT_API_KEY`.
3. Settings -> Pages -> Source: GitHub Actions.
4. Actions tab -> "Update live page" -> Run workflow.

Never put the key in a file or a chat.

## Limits
- View counts refresh each run; new videos are searched at most every 15 minutes (free limit).
- GitHub often starts scheduled runs late, and pauses them after 60 days with no repository activity (one click re-enables).
- "Most watched" means the videos this page has found, not every video on YouTube.

## Test
`python3 -m unittest discover -s tests`
