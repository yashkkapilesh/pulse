# Security Policy

## Supported versions

| Version | Supported |
| ------- | --------- |
| 0.1.x   | Yes       |
| < 0.1   | No        |

## Reporting a vulnerability

Please **do not open a public issue**. Use GitHub private vulnerability reporting:
go to the repository's **Security** tab, then **Report a vulnerability**.

- We acknowledge reports within **3 business days**.
- We aim to ship a fix or mitigation for confirmed high-severity issues within **14 days**, and will credit you in
  the release notes unless you prefer otherwise.

## Scope

In scope: the `pulse` CLI and library (`src/productpulse`), the composite GitHub Action (`action.yml`), the
generated HTML/SVG/Markdown reports, and the Agent Skill instructions.

Out of scope: vulnerabilities in third-party services pulse reads from (Hacker News, Reddit, Apple, GitHub, feed
hosts) and in your own Slack/SMTP/LLM accounts.

## Threat model (local-first)

pulse runs on your machine or in your CI. It has no server, no telemetry and no account.

- **Untrusted input**: every fetched response (JSON, RSS/Atom) and config file is treated as untrusted. Responses are
  capped at 5 MB, config at 256 KB. XML with DOCTYPE/ENTITY declarations is rejected before parsing. No `eval`,
  `exec`, `pickle`, shell, or unsafe YAML.
- **Network**: HTTPS only (redirects to non-HTTPS are refused), 15 s timeouts, retries with backoff, polite per-host
  delays and a descriptive User-Agent that identifies the tool, not you. Offline/fixture mode makes no network calls.
- **Output**: all user-derived text is escaped in HTML, SVG, Markdown and Slack output; only `http(s)` links are
  rendered; HTML reports carry a strict Content-Security-Policy (`default-src 'none'`) and contain no JavaScript.
- **Secrets**: `GITHUB_TOKEN`, `PULSE_SLACK_WEBHOOK`, SMTP credentials and LLM API keys are read from environment
  variables only, never written to disk, never logged (error messages omit URLs and headers). `GITHUB_TOKEN` is
  only sent to api.github.com.
- **LLM (opt-in)**: only with `--llm`. Only aggregate numbers, theme names and top titles are sent; mention titles
  are wrapped as untrusted data in the prompt, and the model's output is escaped like any other text.
- **GitHub Action**: inputs are passed through environment variables, never interpolated into shell scripts.
