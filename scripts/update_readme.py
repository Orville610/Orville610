import json
import os
import re
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timezone

USERNAME = os.environ["GITHUB_USERNAME"]
TOKEN = os.environ["GH_TOKEN"]
README_PATH = "README.md"


def gh_get(url: str):
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Accept": "application/vnd.github+json",
            "User-Agent": f"{USERNAME}-readme-bot",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def replace_section(text: str, section: str, body: str) -> str:
    pattern = rf"(<!--START_SECTION:{re.escape(section)}-->)(.*?)(<!--END_SECTION:{re.escape(section)}-->)"
    replacement = rf"\1\n{body}\n\3"
    new_text, count = re.subn(pattern, replacement, text, flags=re.S)
    if count == 0:
        raise RuntimeError(f"Marker not found for section: {section}")
    return new_text


def build_stats_and_repos():
    repos = gh_get(f"https://api.github.com/users/{USERNAME}/repos?per_page=100&sort=updated")
    own_repos = [
        r for r in repos
        if not r.get("fork") and not r.get("private") and r["name"].lower() != USERNAME.lower()
    ]

    total_repos = len(own_repos)
    total_stars = sum(r.get("stargazers_count", 0) for r in own_repos)
    langs = Counter(r["language"] for r in own_repos if r.get("language"))
    top_lang = langs.most_common(1)[0][0] if langs else "N/A"

    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    stats_md = (
        f"![Repos](https://img.shields.io/badge/Public%20Repos-{total_repos}-0f172a?style=flat-square) "
        f"![Stars](https://img.shields.io/badge/Total%20Stars-{total_stars}-eab308?style=flat-square) "
        f"![Top%20Lang](https://img.shields.io/badge/Top%20Lang-{urllib.parse.quote(top_lang)}-2563eb?style=flat-square)\n\n"
        f"<sub>Last synced: {now_utc}</sub>"
    )

    active_repos = [r for r in own_repos if not r.get("archived")]
    active_repos.sort(key=lambda r: r.get("created_at", ""), reverse=True)
    top_five = active_repos[:5]

    rows = [
        "| Repository | Language | Stars | Description |",
        "| :--- | :---: | :---: | :--- |",
    ]
    for r in top_five:
        name = r["name"]
        url = r["html_url"]
        lang = f"`{r['language']}`" if r.get("language") else "—"
        stars = r.get("stargazers_count", 0)
        desc = (r.get("description") or "No description").replace("|", "\\|")
        if len(desc) > 90:
            desc = desc[:87].rstrip() + "..."
        rows.append(f"| **[{name}]({url})** | {lang} | ⭐ {stars} | {desc} |")

    repos_md = "\n".join(rows) if top_five else "_No public repositories found._"
    return stats_md, repos_md


def build_activity():
    events = gh_get(f"https://api.github.com/users/{USERNAME}/events/public?per_page=30")
    lines = []
    seen = set()

    for ev in events:
        etype = ev.get("type")
        repo_name = ev.get("repo", {}).get("name", "")
        repo_url = f"https://github.com/{repo_name}"
        payload = ev.get("payload", {})

        line = None
        if etype == "CreateEvent" and payload.get("ref_type") == "repository":
            line = f"- Created repository **[{repo_name}]({repo_url})**"
        elif etype == "PushEvent":
            commits = payload.get("commits", [])
            n = len(commits) if commits else payload.get("size", 1)
            line = f"- Pushed {n} commit(s) to **[{repo_name}]({repo_url})**"
        elif etype == "PullRequestEvent" and payload.get("action") in ("opened", "closed"):
            pr = payload.get("pull_request", {})
            state = "merged" if pr.get("merged") else payload.get("action")
            line = f"- {state.capitalize()} PR #{pr.get('number')} in **[{repo_name}]({repo_url})**"
        elif etype == "ReleaseEvent" and payload.get("action") == "published":
            tag = payload.get("release", {}).get("tag_name", "")
            line = f"- Released `{tag}` on **[{repo_name}]({repo_url})**"

        if line and line not in seen:
            seen.add(line)
            lines.append(line)
        if len(lines) >= 6:
            break

    return "\n".join(lines) if lines else "- No recent public activity."


def main():
    stats_md, repos_md = build_stats_and_repos()
    activity_md = build_activity()

    with open(README_PATH, "r", encoding="utf-8") as f:
        readme = f.read()

    readme = replace_section(readme, "stats", stats_md)
    readme = replace_section(readme, "latest_repos", repos_md)
    readme = replace_section(readme, "activity", activity_md)

    with open(README_PATH, "w", encoding="utf-8") as f:
        f.write(readme)


if __name__ == "__main__":
    main()
