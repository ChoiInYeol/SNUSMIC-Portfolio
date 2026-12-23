"""Keep only the live production deployment on Vercel and GitHub; delete the rest.

Run by prune-deployments.yml after each successful production deploy (and on demand). Deployments
still building are left alone, so a deploy in flight is never cut. Rollback to an older build is
given up on purpose: the owner keeps only the latest version.

Env: VERCEL_TOKEN, VERCEL_PROJECT_ID, VERCEL_ORG_ID, GITHUB_TOKEN, GITHUB_REPOSITORY.
"""
from __future__ import annotations

import os

import requests

VERCEL = "https://api.vercel.com"
GITHUB = "https://api.github.com"


def call(method: str, url: str, *, label: str, **kwargs) -> requests.Response:
    """No URLs or bodies in errors: they can carry tokens."""
    try:
        response = requests.request(method, url, timeout=30, **kwargs)
    except requests.RequestException:
        raise RuntimeError(f"{label}: connection failure") from None
    if not response.ok:
        raise RuntimeError(f"{label}: HTTP {response.status_code}")
    return response


def prune_vercel(token: str, project: str, team: str) -> int:
    headers = {"Authorization": f"Bearer {token}"}
    deployments, until = [], None
    while True:
        params = {"projectId": project, "teamId": team, "limit": 100, **({"until": until} if until else {})}
        page = call("GET", f"{VERCEL}/v6/deployments", label="Vercel list", headers=headers, params=params).json()
        deployments += page["deployments"]
        until = page.get("pagination", {}).get("next")
        if not until:
            break
    ready = [d for d in deployments if d.get("target") == "production" and d.get("state") == "READY"]
    if not ready:
        print("Vercel: no ready production deployment; nothing deleted.")
        return 0
    live = max(ready, key=lambda d: d["created"])
    doomed = [d for d in deployments if d["uid"] != live["uid"] and d.get("state") in ("READY", "ERROR", "CANCELED")]
    for d in doomed:
        call("DELETE", f"{VERCEL}/v13/deployments/{d['uid']}", label="Vercel delete", headers=headers, params={"teamId": team})
    print(f"Vercel: kept {live['uid']}, deleted {len(doomed)}.")
    return len(doomed)


def prune_github(token: str, repo: str) -> int:
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    deployments, page = [], 1
    while True:
        batch = call("GET", f"{GITHUB}/repos/{repo}/deployments", label="GitHub list", headers=headers,
                     params={"per_page": 100, "page": page}).json()
        deployments += batch
        if len(batch) < 100:
            break
        page += 1

    def state(d: dict) -> str | None:
        statuses = call("GET", d["statuses_url"], label="GitHub statuses", headers=headers, params={"per_page": 1}).json()
        return statuses[0]["state"] if statuses else None

    production = sorted((d for d in deployments if d["environment"] == "Production"), key=lambda d: d["created_at"], reverse=True)
    live = next((d for d in production if state(d) == "success"), None)
    if live is None:
        print("GitHub: no successful production deployment; nothing deleted.")
        return 0
    deleted = 0
    for d in deployments:
        if d["id"] == live["id"] or d["created_at"] > live["created_at"]:
            continue  # the live one, and anything newer that may still be deploying
        url = f"{GITHUB}/repos/{repo}/deployments/{d['id']}"
        call("POST", f"{url}/statuses", label="GitHub deactivate", headers=headers, json={"state": "inactive"})
        call("DELETE", url, label="GitHub delete", headers=headers)
        deleted += 1
    print(f"GitHub: kept {live['id']}, deleted {deleted}.")
    return deleted


def main() -> int:
    prune_vercel(os.environ["VERCEL_TOKEN"], os.environ["VERCEL_PROJECT_ID"], os.environ["VERCEL_ORG_ID"])
    prune_github(os.environ["GITHUB_TOKEN"], os.environ["GITHUB_REPOSITORY"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
