import asyncio
import json
import os
import threading
import uuid
from pathlib import Path

from flask import Flask, jsonify, render_template, request
from backboard import BackboardClient


APP_DIR = Path(__file__).parent
AGENTS_FILE = APP_DIR / "agents.json"

app = Flask(__name__)

jobs = {}
jobs_lock = threading.Lock()
agents_lock = threading.Lock()


AGENT_CONFIGS = {
    "Researcher": {
        "name": "AI Newsroom - Researcher",
        "system_prompt": (
            "You are Researcher, a meticulous news fact-finder. For every assigned topic, "
            "use web search when available, verify claims, and return exactly 5-7 concise "
            "key facts. Each fact must include at least one source link. Do not write an article; "
            "only produce sourced facts."
        ),
    },
    "Writer": {
        "name": "AI Newsroom - Writer",
        "system_prompt": (
            "You are Writer, a punchy newsroom writer. Turn supplied research facts into a "
            "clear 300-500 word news article with a strong headline. When asked to revise, "
            "keep the same story focus while incorporating editorial feedback."
        ),
    },
    "Editor": {
        "name": "AI Newsroom - Editor",
        "system_prompt": (
            "You are Editor, a tough but fair newsroom editor. Review drafts for clarity, "
            "accuracy, structure, and reader impact. Return exactly 3 specific improvements "
            "the writer should make, with brief rationale."
        ),
    },
}


def update_job(job_id, **fields):
    with jobs_lock:
        if job_id in jobs:
            jobs[job_id].update(fields)


def load_saved_agents():
    if not AGENTS_FILE.exists():
        return {}
    try:
        with AGENTS_FILE.open("r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_agents(agent_ids):
    tmp = AGENTS_FILE.with_suffix(".json.tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(agent_ids, f, indent=2, sort_keys=True)
        f.write("\n")
    tmp.replace(AGENTS_FILE)


async def ensure_agents(client):
    """Create the three newsroom assistants once, then reuse their IDs."""
    with agents_lock:
        saved = load_saved_agents()
        complete = all(saved.get(role) for role in AGENT_CONFIGS)
        if complete:
            return saved

    # Create missing assistants outside the file lock so slow network calls do not block readers.
    created = {}
    for role, config in AGENT_CONFIGS.items():
        if saved.get(role):
            created[role] = str(saved[role])
            continue

        assistants = await client.list_assistants(limit=100)
        existing = next((a for a in assistants if a.name == config["name"]), None)
        if existing:
            created[role] = str(existing.assistant_id)
            continue

        assistant = await client.create_assistant(
            name=config["name"],
            system_prompt=config["system_prompt"],
        )
        created[role] = str(assistant.assistant_id)

    with agents_lock:
        latest = load_saved_agents()
        latest.update(created)
        save_agents(latest)
        return latest


def require_api_key():
    api_key = os.environ.get("BACKBOARD_API_KEY")
    if not api_key:
        raise RuntimeError("BACKBOARD_API_KEY is not set. Export it before running the newsroom pipeline.")
    return api_key


async def newsroom_pipeline(job_id, topic):
    api_key = require_api_key()
    client = BackboardClient(api_key=api_key)
    agent_ids = await ensure_agents(client)

    update_job(job_id, status="running", message="Researcher is digging...")
    research_prompt = (
        f"Topic: {topic}\n\n"
        "Find the most important current facts for a news story on this topic. "
        "Return 5-7 key facts, each with source links."
    )
    facts_response = await client.send_message(
        research_prompt,
        assistant_id=agent_ids["Researcher"],
        web_search="Auto",
    )
    facts = facts_response.content

    update_job(job_id, message="Writer is drafting...")
    draft_prompt = (
        "Use the research facts below to write a 300-500 word news article with a headline. "
        "Keep it accurate, accessible, and energetic.\n\n"
        f"Research facts:\n{facts}"
    )
    draft_response = await client.send_message(
        draft_prompt,
        assistant_id=agent_ids["Writer"],
    )
    draft = draft_response.content
    writer_thread_id = draft_response.thread_id

    update_job(job_id, message="Editor is grumbling...")
    critique_prompt = (
        "Review this draft. List exactly 3 specific improvements the writer should make.\n\n"
        f"Draft:\n{draft}"
    )
    critique_response = await client.send_message(
        critique_prompt,
        assistant_id=agent_ids["Editor"],
    )
    critique = critique_response.content

    update_job(job_id, message="Writer is revising...")
    revision_prompt = (
        "Revise the article once using the editor's notes below. Return only the improved final "
        "article with its headline.\n\n"
        f"Editor notes:\n{critique}"
    )
    final_response = await client.send_message(
        revision_prompt,
        thread_id=writer_thread_id,
    )
    final_article = final_response.content

    return {
        "facts": facts,
        "draft": draft,
        "critique": critique,
        "final_article": final_article,
    }


def run_job(job_id, topic):
    try:
        result = asyncio.run(newsroom_pipeline(job_id, topic))
        update_job(job_id, status="completed", message="Done", result=result)
    except Exception as exc:  # Keep failures readable for API/UI users.
        update_job(job_id, status="failed", message=str(exc), error=str(exc))


@app.get("/")
def index():
    return render_template("index.html")


@app.post("/api/report")
def create_report():
    data = request.get_json(silent=True) or {}
    topic = (data.get("topic") or "").strip()
    if not topic:
        return jsonify({"error": "Please provide a topic."}), 400

    job_id = str(uuid.uuid4())
    with jobs_lock:
        jobs[job_id] = {
            "job_id": job_id,
            "status": "queued",
            "message": "Queued...",
            "result": None,
            "error": None,
        }

    thread = threading.Thread(target=run_job, args=(job_id, topic), daemon=True)
    thread.start()
    return jsonify({"job_id": job_id, "status": "queued", "message": "Queued..."}), 202


@app.get("/api/status/<job_id>")
def job_status(job_id):
    with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            return jsonify({"error": "Job not found."}), 404
        return jsonify(job)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), debug=True)
