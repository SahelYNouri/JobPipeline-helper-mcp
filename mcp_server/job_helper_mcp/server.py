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
    GITHUB_REF    - branch to run on (default "main")

Run it:  job-helper-mcp            (stdio, what Muse uses)
         MCP_TRANSPORT=streamable-http job-helper-mcp   (if you ever host it at a URL)
"""

from __future__ import annotations

import os
import re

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


def _dispatch(workflow: str, inputs: dict) -> str:
    """POST /repos/{repo}/actions/workflows/{workflow}/dispatches  (GitHub REST API)."""
    token, repo = os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPO")
    if not token or not repo:
        return "Not configured: set GITHUB_TOKEN and GITHUB_REPO for this connector."
    ref = os.environ.get("GITHUB_REF", "main")
    resp = httpx.post(
        f"https://api.github.com/repos/{repo}/actions/workflows/{workflow}/dispatches",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28"},
        json={"ref": ref, "inputs": inputs},
        timeout=30,
    )
    if resp.status_code in (200, 204):
        return (f"Started {workflow} on {repo}. Results appear in the sheet in a few minutes. "
                f"Progress: https://github.com/{repo}/actions/workflows/{workflow}")
    return f"GitHub refused the request ({resp.status_code}): {resp.text[:300]}"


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
