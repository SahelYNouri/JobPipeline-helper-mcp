"""
server.py - PHASE 3: a tiny MCP server so Muse can start runs.

It gives Muse two tools:
    tailor_jobs(links)  -> starts the "Tailor jobs" GitHub Actions workflow with those links
    find_new_jobs()     -> starts the "Find new jobs" workflow right now (outside the schedule)

That's ALL it does. It doesn't tailor anything itself: it calls GitHub's
workflow-dispatch API and returns. GitHub Actions does the real work and
writes the sheet, same as the scheduled run. So Muse's VM never needs LaTeX
or your Gemini key, only a GitHub token, and nothing needs hosting.

Settings (environment variables, entered through Muse's secure credential entry):
    GITHUB_TOKEN  - fine-grained token with "Actions: Read and write" on your repo only
    GITHUB_REPO   - "your-username/job-pipeline"
    GITHUB_REF    - optional: branch to run on. If unset, we ask GitHub for the
                    repo's default branch (yours is "master"), so you normally
                    don't need it.

Proxies: if the machine running this has proxy settings (HTTPS_PROXY etc.),
we use a plain http(s) proxy from them and ignore any we can't use (socks://,
malformed values), instead of crashing. Set JOB_HELPER_NO_PROXY=1 to ignore
proxy settings completely.

Run it:  job-helper-mcp            (stdio, what Muse uses)
         MCP_TRANSPORT=streamable-http job-helper-mcp   (if you ever host it at a URL)
"""

from __future__ import annotations

import os
import re
from urllib.parse import urlparse

import httpx
from mcp.server import MCPServer

mcp = MCPServer(
    name="job-app-helper",
    instructions=("Starts Sahel's Job App Helper pipeline on GitHub Actions. Use tailor_jobs when "
                  "the user sends job links; use find_new_jobs when they want fresh postings now. "
                  "Results land in the Google Sheet a few minutes later."),
)

TAILOR_WORKFLOW = "tailor_jobs.yml"
FIND_WORKFLOW = "find_new_jobs.yml"
API = "https://api.github.com"

# Remember the default branch after the first lookup (one API call per session).
_branch_cache: dict[str, str] = {}


def _proxy() -> str | None:
    """
    Pick a proxy we can actually use from the usual environment variables.

    httpx reads these by itself, but it raises an error on values it can't
    parse, or on socks:// proxies unless an extra package is installed. Some
    hosted VMs (Muse's included) set several of these, and one bad value
    used to stop the server before it sent anything. So we read them
    ourselves, keep the first http:// or https:// one, and skip the rest.
    """
    if os.environ.get("JOB_HELPER_NO_PROXY", "").strip() in ("1", "true", "yes"):
        return None
    # api.github.com listed in NO_PROXY means "connect directly".
    no_proxy = (os.environ.get("NO_PROXY") or os.environ.get("no_proxy") or "").lower()
    if any(h.strip().lstrip(".") in ("*", "api.github.com", "github.com")
           for h in no_proxy.split(",") if h.strip()):
        return None
    for name in ("HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy", "HTTP_PROXY", "http_proxy"):
        value = os.environ.get(name, "").strip().strip('"').strip("'")
        if not value:
            continue
        if "://" not in value:          # "proxy.example:8080" -> assume http
            value = "http://" + value
        parsed = urlparse(value)
        if parsed.scheme in ("http", "https") and parsed.hostname:
            try:
                parsed.port  # raises ValueError on a malformed port
            except ValueError:
                continue
            return value
    return None


def _client() -> httpx.Client:
    """
    An HTTP client that ignores the environment's proxy variables
    (trust_env=False) and uses only the proxy _proxy() vetted, if any.
    """
    options = dict(trust_env=False, timeout=30,
                   headers={"Accept": "application/vnd.github+json",
                            "X-GitHub-Api-Version": "2022-11-28",
                            "User-Agent": "job-helper-mcp"})
    try:
        return httpx.Client(proxy=_proxy(), **options)
    except Exception:
        # The proxy value still couldn't be used (odd characters, etc.):
        # connect directly rather than fail.
        return httpx.Client(**options)


def _branch(client: httpx.Client, repo: str, token: str) -> str:
    """
    Which branch to start the workflow on:
      1. GITHUB_REF if you set it ("master", or "refs/heads/master"),
      2. otherwise the repo's default branch, from GET /repos/{repo}
         (every fine-grained token can read this basic repo info),
      3. "main" only if that lookup fails.
    """
    ref = os.environ.get("GITHUB_REF", "").strip()
    if ref:
        return ref.removeprefix("refs/heads/")
    if repo not in _branch_cache:
        try:
            resp = client.get(f"{API}/repos/{repo}", headers={"Authorization": f"Bearer {token}"})
            resp.raise_for_status()
            _branch_cache[repo] = resp.json().get("default_branch") or "main"
        except Exception:
            return "main"  # don't cache a failure; try again next call
    return _branch_cache[repo]


def _dispatch(workflow: str, inputs: dict) -> str:
    """POST /repos/{repo}/actions/workflows/{workflow}/dispatches  (GitHub REST API)."""
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    repo = os.environ.get("GITHUB_REPO", "").strip().removeprefix("https://github.com/").strip("/")
    if not token or not repo:
        return "Not configured: set GITHUB_TOKEN and GITHUB_REPO for this connector."
    try:
        with _client() as client:
            ref = _branch(client, repo, token)
            resp = client.post(
                f"{API}/repos/{repo}/actions/workflows/{workflow}/dispatches",
                headers={"Authorization": f"Bearer {token}"},
                json={"ref": ref, "inputs": inputs},
            )
    except httpx.HTTPError as err:
        return f"Could not reach GitHub ({err.__class__.__name__}: {err})."
    if resp.status_code in (200, 204):
        return (f"Started {workflow} on {repo} (branch {ref}). Results appear in the sheet in a "
                f"few minutes. Progress: https://github.com/{repo}/actions/workflows/{workflow}")
    return f"GitHub refused the request ({resp.status_code}, branch {ref}): {resp.text[:300]}"


@mcp.tool()
def tailor_jobs(links: list[str]) -> str:
    """Tailor a resume for each job link and log it in the job sheet.
    Pass the posting URLs exactly as the user sent them."""
    clean = [l.strip() for l in links if re.match(r"https?://", l.strip())]
    if not clean:
        return "No valid http(s) links found."
    return _dispatch(TAILOR_WORKFLOW, {"links": "\n".join(clean)})


@mcp.tool()
def find_new_jobs() -> str:
    """Check the internship lists for new postings right now, tailor the good fits,
    and log them in the job sheet."""
    return _dispatch(FIND_WORKFLOW, {})


def main() -> None:
    mcp.run(transport=os.environ.get("MCP_TRANSPORT", "stdio"))


if __name__ == "__main__":
    main()
