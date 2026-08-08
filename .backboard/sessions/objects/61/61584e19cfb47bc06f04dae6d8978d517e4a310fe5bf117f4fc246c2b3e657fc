# AI Newsroom

AI Newsroom is a Flask single-page app that runs a three-agent reporting workflow through the Backboard API:

1. **Researcher** gathers 5-7 sourced facts with web search enabled.
2. **Writer** turns the facts into a 300-500 word article with a headline.
3. **Editor** gives 3 specific improvements.
4. **Writer** revises once in the same writer thread.

The first run creates the three Backboard assistants and saves their IDs in `agents.json` for reuse.

## Run locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export BACKBOARD_API_KEY="your_backboard_api_key"
python app.py
```

Open the app at:

```text
http://127.0.0.1:5000
```

## API smoke test

Start a job:

```bash
curl -s -X POST http://127.0.0.1:5000/api/report \
  -H 'Content-Type: application/json' \
  -d '{"topic":"the rise of AI agents"}'
```

Poll the returned job ID:

```bash
curl -s http://127.0.0.1:5000/api/status/<job_id>
```

When complete, the JSON includes `facts`, `draft`, `critique`, and `final_article`.
