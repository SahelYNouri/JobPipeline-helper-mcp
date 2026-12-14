# Job App Helper MCP server (Phase 3)

Two tools for Muse: `tailor_jobs(links)` and `find_new_jobs()`. Each one only starts a
GitHub Actions workflow in your repo and returns. Actions does the real work.

## Connect it to Muse

There's no "add MCP server" button in Muse. In a Muse chat, ask something like:

> Build a custom connector for me. Install this Python package on your VM:
> `pip install "git+https://github.com/<you>/<repo>.git#subdirectory=mcp_server"`
> then run it with the command `job-helper-mcp` (stdio MCP server).
> It needs two credentials, GITHUB_TOKEN and GITHUB_REPO. Ask me for them through secure credential entry.
> Save it as a skill so I can use it in later chats.

When Muse asks for credentials, use its secure credential entry (never paste them in chat):

- `GITHUB_TOKEN`: a fine-grained personal access token. GitHub, then Settings, Developer settings,
  Fine-grained tokens. Repository access: only your job pipeline repo. Permissions: **Actions: Read and write**.
- `GITHUB_REPO`: `your-username/your-repo-name`
- `GITHUB_REF` (optional): the branch to run on. Leave it out: the server asks GitHub for
  the repo's default branch (for you, `master`).

Proxy settings on the machine running the server are handled for you: unusable values
(like `socks5://...`) are skipped instead of crashing. Set `JOB_HELPER_NO_PROXY=1` to
ignore proxies entirely.

If your pipeline repo is private (recommended, since it holds your resume), Muse can't
`pip install` from it. Copy just this `mcp_server` folder into its own small **public** repo
(it contains no secrets or personal data) and point the install command at that repo instead.
The token still only grants access to the private pipeline repo's Actions.

## Test it locally

```
pip install -e mcp_server
set GITHUB_TOKEN=...   &  set GITHUB_REPO=you/repo
job-helper-mcp
```
