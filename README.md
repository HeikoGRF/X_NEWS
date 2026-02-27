# X News

Python service that fetches news from an API, summarizes articles into X-ready posts via an agent, and posts them to X on a schedule.

## Setup

```bash
pip install -e ".[dev]"
cp .env.example .env
# Edit .env with your API keys and config
```

## Run

- One-off run: `python -m app.main run-once`
- Scheduled (APScheduler): `python -m app.main schedule`

## Config

See `.env.example` and optional `config.yaml` for News API, X API, and agent settings.
