#!/usr/bin/env python3
"""Deadline Agent — a personal agent that lives on a Fly.io Sprite.

Tracks side-income contests/bounties/services: what is due today, what is
due in the next 7 days, and income progress toward a monthly goal. For the
next technical task on the list it pulls current, version-specific docs
through one live Context7 call made via a Sprites connector, so the API
key never enters the Sprite: the agent only knows the gateway URL.

Connector call (inside an authorized Sprite, no Authorization header):
  Sprites 2: GET http://sprite.internal/v1/gateway/context7/<connection_id>/api/v2/libs/search?...
  Sprites 1: GET https://api.sprites.dev/v1/gateway/context7/<connection_id>/api/v2/libs/search?...
Set CONTEXT7_GATEWAY_BASE_URL to the gateway base URL from the connector
page, or let the agent discover it via `sprite-env connectors find context7`.
Locally (outside a Sprite) it calls context7.com directly, with
CONTEXT7_API_KEY if set, or run with --offline for a labeled sample.

Zero dependencies: Python 3 standard library only.
"""
import argparse, json, os, subprocess, urllib.parse, urllib.request
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data.json"

def load():
    return json.loads(DATA.read_text(encoding="utf-8"))

def parse(ts):
    return datetime.fromisoformat(ts)

def buckets(data, now):
    items = sorted(data["items"], key=lambda x: x["deadline"])
    today, week, later = [], [], []
    for it in items:
        d = parse(it["deadline"])
        if d.date() == now.date():
            today.append(it)
        elif now < d <= now + timedelta(days=7):
            week.append(it)
        elif d > now:
            later.append(it)
    return today, week, later

def fmt(it, now):
    d = parse(it["deadline"])
    hrs = (d - now).total_seconds() / 3600
    when = f"{hrs:.1f}h left" if 0 <= hrs < 48 else f"{(d - now).days}d left"
    if hrs < 0:
        when = "overdue"
    return (f"- {it['name']} [{it['platform']}] due {d:%Y-%m-%d %H:%M} ({when})\n"
            f"  prize: {it['prize']} | status: {it['status']}\n  next: {it['next']}")

def discover_gateway():
    """Ask the Sprite runtime where the Context7 connector lives."""
    try:
        out = subprocess.run(["sprite-env", "connectors", "find", "context7"],
                             capture_output=True, text=True, timeout=10)
        info = json.loads(out.stdout)
        if info.get("match") == "connected":
            return info["connector"]["gateway_base_url"].rstrip("/")
    except Exception:
        pass
    return None

def context7_get(path, params):
    """One Context7 GET. Gateway path sends no Authorization header: the
    gateway identifies the calling Sprite and attaches the stored key."""
    qs = urllib.parse.urlencode(params)
    base = os.environ.get("CONTEXT7_GATEWAY_BASE_URL", "").rstrip("/") or discover_gateway()
    if base:
        url, headers = f"{base}{path}?{qs}", {}
        source = "Sprites connector gateway (Context7), key stays off the Sprite"
    else:
        url = f"https://context7.com{path}?{qs}"
        headers = {}
        if os.environ.get("CONTEXT7_API_KEY"):
            headers["Authorization"] = "Bearer " + os.environ["CONTEXT7_API_KEY"]
            source = "Context7 API direct with key (local dev only)"
        else:
            source = "Context7 API direct, anonymous low rate limit (local dev only)"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read()), source

def docs_for_next_task(items, offline=False):
    """Find the first tracked item that names a docs library, resolve it via
    Context7 search, then fetch one current doc snippet for its query."""
    task = next((i for i in items if i.get("docs_library")), None)
    if task is None:
        return {"source": "no tracked item names a docs library", "lines": []}
    if offline:
        return {"source": "offline sample (not a live call)",
                "lines": [f"task: {task['name']}",
                          f"library: {task['docs_library']} (sample)",
                          "snippet: sample documentation text"]}
    found, source = context7_get("/api/v2/libs/search", {
        "libraryName": task["docs_library"],
        "query": task.get("docs_query", task["name"])})
    results = found.get("results") or []
    if not results:
        return {"source": source, "lines": [f"task: {task['name']}",
                                            "no matching library found"]}
    top = results[0]
    lines = [f"task: {task['name']}",
             f"library: {top.get('title')} ({top.get('id')}, "
             f"trust score {top.get('trustScore')})"]
    ctx, _ = context7_get("/api/v2/context", {
        "libraryId": top["id"],
        "query": task.get("docs_query", task["name"]), "type": "json"})
    snippets = ctx.get("codeSnippets") or ctx.get("infoSnippets") or []
    if snippets:
        first = snippets[0]
        title = first.get("codeTitle") or first.get("title") or "doc snippet"
        lines.append(f"current docs: {title}")
    return {"source": source, "lines": lines}

def report(now, offline=False):
    data = load()
    today, week, later = buckets(data, now)
    goal, income = data["goal_monthly_cny"], data["income_month_cny"]
    pct = income / goal * 100 if goal else 0
    lines = [f"Deadline Agent — {now:%Y-%m-%d %H:%M %Z}",
             f"Income progress: ¥{income} / ¥{goal} per month ({pct:.0f}%)", ""]
    lines.append("Due today:")
    lines += [fmt(i, now) for i in today] or ["- nothing due today"]
    lines.append("\nDue in the next 7 days:")
    lines += [fmt(i, now) for i in week] or ["- nothing in the next 7 days"]
    if later:
        lines.append("\nLater:")
        lines += [fmt(i, now) for i in later]
    docs = docs_for_next_task(today + week + later, offline)
    lines.append(f"\nDocs for the next technical task (via Context7 connector) "
                 f"[{docs['source']}]:")
    lines += [f"- {x}" for x in docs["lines"]] or ["- none"]
    return "\n".join(lines)

def serve(port):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            body = report(datetime.now().astimezone(),
                          offline="offline" in self.path).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(body)
        def log_message(self, *a):
            pass
    print(f"serving on :{port}")
    HTTPServer(("0.0.0.0", port), H).serve_forever()

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="sample connector response")
    ap.add_argument("--serve", type=int, metavar="PORT")
    ap.add_argument("--now", help="ISO time override for demos/tests")
    a = ap.parse_args()
    if a.serve:
        serve(a.serve)
    else:
        now = parse(a.now) if a.now else datetime.now().astimezone()
        print(report(now, offline=a.offline))
