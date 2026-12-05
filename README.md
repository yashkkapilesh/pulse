# pulse

**What the internet said about your product in the last 30 days**, as a weekly digest: Hacker News and Reddit
mentions, App Store reviews and competitor releases, ranked by engagement. For PMs, PMMs and founders who want
voice-of-customer and competitor monitoring without paying for a tool or checking five tabs by hand.

![Share card generated from the bundled example](examples/output/pulse-2026-12-05.svg)

[![CI](https://github.com/yashkkapilesh/pulse/actions/workflows/ci.yml/badge.svg)](https://github.com/yashkkapilesh/pulse/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
![Dependencies: 0](https://img.shields.io/badge/runtime%20deps-0-brightgreen)

Each run writes a Markdown newsletter, a self-contained HTML report laid out like a newspaper, JSON and the share
card above. The HTML report for the bundled example:

[![HTML report: masthead, headline, mentions per day](docs/report.png)](examples/output/pulse-2026-12-05.html)

## What's New

- **v0.1.0** (2026-12-05): first release. Five sources (Hacker News, Reddit, App Store, GitHub releases, RSS/Atom),
  deterministic ranking, sentiment and themes, Markdown/HTML/JSON/SVG output, Slack and email delivery, a GitHub
  Action that commits a weekly digest, an Agent Skill, and a keyless offline demo.

## Quickstart

```bash
pip install product-pulse          # or: pipx install product-pulse
pulse demo                         # keyless, offline: bundled example for a fictional product
pulse init --product "YourApp"     # writes pulse.json; edit keywords, app ids, competitors
pulse run                          # live run; writes pulse-reports/pulse-YYYY-MM-DD.{md,html,json,svg}
```

From source:

```bash
git clone https://github.com/yashkkapilesh/pulse && cd pulse
pip install -e .
pulse run --offline examples/fixtures/ -o pulse-demo
# no install at all:
PYTHONPATH=src python -m productpulse demo
```

No API key, no account, no telemetry. Standard library only.

## Sample output

Real output of `pulse demo` (fictional product "Lumenote", recorded fixtures, so it is reproducible). The terminal:

```text
$ pulse demo
Lumenote Pulse  Nov 5 – Dec 5, 2026

Design & UX won praise; bugs & reliability drew the complaints

     80  mentions
    48%  positive
    25%  negative
    3.7  average App Store rating (26 reviews)
     11  competitor moves

Top stories
  113.2  Show HN: Lumenote 3.0 – local-first notes with end-to-…  Hacker News
   96.4  Lumenote 3.0 is out and the encrypted sync is fantastic  Reddit
   74.4  Lumenote's sync engine: how we built conflict-free off…  Hacker News

Wrote
  pulse-demo/pulse-2026-12-05.md
  pulse-demo/pulse-2026-12-05.html
  pulse-demo/pulse-2026-12-05.json
  pulse-demo/pulse-2026-12-05.svg
```

The top of the Markdown digest (`pulse demo --stdout md`), the file you commit or paste into Slack:

````markdown
# Design & UX won praise; bugs & reliability drew the complaints

**Lumenote Pulse**, 30-day edition, Nov 5 – Dec 5, 2026

Lumenote came up 80 times in 30 days, most often on Reddit. Busiest day: Dec 2, 6 mentions, mostly negative.
Top story: “Lumenote 3.0 is out and the encrypted sync is fantastic”.

| Mentions | Positive | Negative | App Store | Competitor moves |
|---:|---:|---:|---:|---:|
| **80** | **48%** | **25%** | **3.7** of 5 (26 reviews) | **11** |

## Top stories

### [Show HN: Lumenote 3.0 – local-first notes with end-to-end encrypted sync](https://news.ycombinator.com/item?id=46100000)

Hacker News, Dec 3. 412 points and 187 comments. Neutral.
…
````

It goes on with the rest of the top stories, what reviewers said (verbatim quotes with links), themes, competitor
moves grouped by competitor, where the mentions came from and what was filtered out, and a README badge:

[![pulse](https://img.shields.io/badge/pulse%20%2830d%29-80%20mentions%20%C2%B7%2048%25%20positive-yellow)](https://github.com/yashkkapilesh/pulse)

Full files: [Markdown](examples/output/pulse-2026-12-05.md), [HTML report](examples/output/pulse-2026-12-05.html),
[JSON](examples/output/pulse-2026-12-05.json), [SVG card](examples/output/pulse-2026-12-05.svg).

## Why not Brand24 / Mention / Talkwalker / a Google Alert?

Social-listening suites are built for marketing teams and priced like it; Google Alerts misses Reddit, HN and app
reviews entirely; and doing it by hand means five tabs every Monday. pulse is the opposite trade-off: one product,
the places your users and competitors actually talk, a ranking you can read and argue with, and a digest you can
paste into Slack or commit to a repo. It runs on your laptop or in your own CI, for free.

## How scoring works

Every number is computed by code. Same input, same output.

```
score = 10 × source_weight × engagement × recency × relevance
```

| Factor | Formula | Why |
|--------|---------|-----|
| `engagement` | `1 + ln(1 + points + 2·comments + rating_extremity)` | Log scale so one viral thread can't drown everything. Comments count double (discussion > drive-by upvote). |
| `rating_extremity` | `2 × |stars − 3|` (reviews only) | 1★ and 5★ reviews carry the most signal. Helpful votes count as points. |
| `recency` | `0.5 ^ (age_days / half_life_days)` | Default half-life 7 days: last week matters twice as much as the week before. |
| `relevance` | `1 + 0.5·min(title_hits, 2) + 0.25·min(body_hits, 2)` | Keyword in the title beats a passing mention in a comment. |
| `source_weight` | HN 1.2 · App Store 1.1 · Reddit 1.0 · GitHub 1.0 · RSS 0.8 | Configurable via `source_weights`. |

**Filtering:** outside the window, matching an `exclude` phrase, or (for search-based sources) not mentioning a
keyword as a whole word are dropped and counted. **Dedupe:** items with the same normalised URL or external link
(tracking params, `www`, trailing slashes stripped) or titles with ≥ 0.8 Jaccard similarity merge; the survivor
keeps the combined engagement.

**Sentiment** is a transparent lexicon (`sentiment.py`): +1/−1 per word, a negator in the previous 3 words flips
it, intensifiers ×1.5, `score = sum / sqrt(hits + 1)`, positive ≥ 0.3, negative ≤ −0.3. Star ratings dominate for
reviews (1–2★ negative, 4–5★ positive). **Themes** combine a readable taxonomy (Pricing, Performance, Bugs, Sync,
Design, Feature requests, Integrations, Support, AI, Privacy) with emergent keywords that appear in ≥ 3 items.

Every item's `score_parts` is in the JSON output, so you can see exactly why something ranked where it did.

## Sources

| Source | Endpoint | Key needed? | Config |
|--------|----------|-------------|--------|
| `hackernews` | Algolia HN search API (stories + comments) | No | `keywords` |
| `reddit` | Public `search.json` / `r/<sub>/new.json` | No | `keywords`, `subreddits` |
| `appstore` | `itunes.apple.com/{country}/rss/customerreviews/.../json` | No | `apps` |
| `github_releases` | GitHub REST `repos/{owner}/{repo}/releases` | Optional `GITHUB_TOKEN` | `competitors[].github` |
| `feeds` | Any RSS 2.0 / Atom feed | No | `feeds`, `competitors[].feeds` |

If your product has its own subreddit (its name matches a keyword, like `r/lumenote`), pulse reads its newest
posts even when they don't say the product name. Sources are plugins: see
[CONTRIBUTING.md](CONTRIBUTING.md#adding-a-source). `pulse sources` lists what is installed.

## Configuration

`pulse.json` (JSON so it works on Python 3.10; `pulse.toml` also works on 3.11+):

```json
{
  "product": "Lumenote",
  "keywords": ["lumenote"],
  "exclude": ["lumenote cosmetics"],
  "window_days": 30,
  "half_life_days": 7,
  "apps": [{ "id": "1600000001", "country": "us" }],
  "subreddits": ["lumenote", "productivity"],
  "feeds": [{ "url": "https://alerts.example.com/feeds/lumenote.atom", "name": "Web alerts" }],
  "competitors": [
    { "name": "Inkroot", "github": ["inkroot-app/inkroot"] },
    { "name": "Notefold", "feeds": ["https://notefold.example.com/changelog.rss"] }
  ],
  "top_n": 10
}
```

Other keys: `sources` (which to run), `source_weights`, `theme_stopwords`, `max_items_per_source` (100),
`appstore_pages` (1–10).

CLI highlights (`pulse run --help` for all):

| Flag | Meaning |
|------|---------|
| `-o DIR`, `--format md,html,json,svg` | Where and what to write (default: all formats to `pulse-reports/`) |
| `--offline DIR` | Replay recorded responses; no network |
| `--window-days N`, `--now ISO` | Override the window; pin "now" for reproducible runs |
| `--stdout md\|json` | Also print the digest |
| `--fail-under PCT`, `--max-negative PCT` | Exit 1 if positive share is too low / negative share too high |
| `--slack`, `--email` | Deliver via `PULSE_SLACK_WEBHOOK` or SMTP |
| `--llm [--llm-provider P]` | Let an LLM write the summary paragraph (opt-in, BYOK) |

Exit codes: `0` ok, `1` gate failed, `2` usage/config error, `3` delivery failed.

### Environment variables

| Variable | Used for |
|----------|----------|
| `GITHUB_TOKEN` | Higher GitHub API rate limit (sent only to api.github.com) |
| `PULSE_SLACK_WEBHOOK` | Slack incoming webhook (`https://hooks.slack.com/...`) |
| `PULSE_SMTP_HOST`, `PULSE_SMTP_PORT`, `PULSE_SMTP_USER`, `PULSE_SMTP_PASSWORD`, `PULSE_SMTP_SSL` | SMTP (STARTTLS on 587 by default; `PULSE_SMTP_SSL=1` for 465) |
| `PULSE_EMAIL_FROM`, `PULSE_EMAIL_TO` | Sender and comma-separated recipients |
| `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` + `OPENAI_BASE_URL` / `OLLAMA_HOST` | Optional LLM summary (Anthropic default model `claude-sonnet-5-5`) |
| `PULSE_LLM_MODEL` | Model override (required for OpenAI-compatible and Ollama) |

## GitHub Action: weekly digest committed to your repo

Copy [`examples/workflows/pulse-weekly.yml`](examples/workflows/pulse-weekly.yml) to
`.github/workflows/pulse-weekly.yml` and add `pulse.json` to your repo:

```yaml
on:
  schedule: [{ cron: "17 7 * * 1" }]   # Mondays
  workflow_dispatch: {}
permissions:
  contents: write
jobs:
  digest:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683 # v4.2.2
      - uses: yashkkapilesh/pulse@v0.1.0
        with:
          output-dir: pulse
          formats: md,svg,json
          # extra-args: "--slack --fail-under 40"
        env:
          GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
          # PULSE_SLACK_WEBHOOK: ${{ secrets.PULSE_SLACK_WEBHOOK }}
```

Each run writes `pulse/pulse-YYYY-MM-DD.md` (+ `latest.md`, `latest.svg`), adds the digest to the job summary and
commits it. Inputs: `config`, `output-dir`, `formats`, `window-days`, `commit`, `commit-message`, `extra-args`,
`python-version`.

## Use it from your AI agent

pulse ships an [Agent Skill](skill/pulse/SKILL.md): the agent runs the deterministic CLI, then writes PM
commentary (what changed, risks, competitor implications, next actions) on top of the computed numbers.

- **Claude Code:** `cp -r skill/pulse ~/.claude/skills/` then ask "what did the internet say about our product this month?"
- **Codex CLI:** reference `skill/pulse/SKILL.md` from your `AGENTS.md`.
- **Cursor:** add `skill/pulse/SKILL.md` as a project rule (`.cursor/rules/pulse.md`).
- **Gemini CLI:** point `GEMINI.md` at `skill/pulse/SKILL.md`.

## Privacy

- **By default pulse only makes read-only HTTPS GET requests** to the sources you configure (hn.algolia.com,
  www.reddit.com, itunes.apple.com, api.github.com, your feed URLs). The User-Agent identifies the tool
  (`product-pulse/0.1.0 (+https://github.com/yashkkapilesh/pulse)`), never you.
- `pulse demo` and `--offline` make **no network calls at all**.
- Nothing is sent anywhere else unless you opt in: `--slack` posts the headline, summary and top 5 titles/links to
  your webhook; `--email` sends the digest to your SMTP server; `--llm` sends **only** the computed stats, theme
  names, and titles/sources/sentiment of the top 10 mentions and top 5 competitor moves to the provider you chose.
  No review bodies, no author names. pulse prints a notice before it does this.
- Keys are read from environment variables only and never written to disk or logs.
- Reports contain public posts by real people. Be thoughtful about where you publish them.

## Roadmap

- More sources: Google Play reviews, Bluesky, Mastodon, Product Hunt, YouTube comments, G2/Capterra via feeds
- Week-over-week deltas ("mentions up 40%") using the previous JSON as a baseline
- Per-competitor share of voice
- PNG share card when a converter is available
- `--redact` for author names in shared reports

Ideas welcome: [open a "new source" issue](https://github.com/yashkkapilesh/pulse/issues/new/choose).

## Contributing

Bug reports, new sources, lexicon and theme improvements are all welcome. See [CONTRIBUTING.md](CONTRIBUTING.md)
for dev setup and the 30-line source template. Tests run fully offline: `python -m pytest`. To record a terminal
demo GIF, run `vhs docs/demo.tape` ([vhs](https://github.com/charmbracelet/vhs)).

## Part of the PM tools family

Small, local-first, open-source tools for product people:

- [momtest-lint](https://github.com/yashkkapilesh/momtest-lint): grades the interviewer, not the interview: a deterministic Interviewer Score for customer-interview transcripts
- [contradiction-miner](https://github.com/yashkkapilesh/contradiction-miner): research synthesis that surfaces disagreement (tensions backed by verified quotes) instead of averaging it away
- [pulse](https://github.com/yashkkapilesh/pulse): **this repo**
- [churn-autopsy](https://github.com/yashkkapilesh/churn-autopsy): a cause-of-death certificate and coroner's report for every customer you lost
- [interview-copilot](https://github.com/yashkkapilesh/interview-copilot): a quiet Chrome side-panel co-pilot for live interviews, with a coverage heatmap
- [prdroast](https://github.com/yashkkapilesh/prdroast): roast my PRD: a deterministic 12-dimension critic with a shareable score card
- [reqlint](https://github.com/yashkkapilesh/reqlint): ESLint for requirements: 25 EARS/INCOSE rules, SARIF, GitHub Action and VS Code extension
- [spec-bridge](https://github.com/yashkkapilesh/spec-bridge): compiles a PRD into GitHub Spec Kit / OpenSpec specs with EARS criteria and a gap report
- [receipts](https://github.com/yashkkapilesh/receipts): an evidence-graded PRD: every claim tagged Evidence / Assumption / Opinion and linked to its source
- [edge-oracle](https://github.com/yashkkapilesh/edge-oracle): the unhappy-path generator: turns a user story into a ranked edge-case matrix and Gherkin
- [rice-calibrate](https://github.com/yashkkapilesh/rice-calibrate): a forecasting score for PMs
- [hippo-detector](https://github.com/yashkkapilesh/hippo-detector): roadmap provenance for PMs and product ops: tags every roadmap item by where it came from (customer evidence, product data, exec request, competitor parity, tech debt, unknown) with a confidence and the reason, then prints your Roadmap DNA: '38% HiPPO'
- [roadmap-timemachine](https://github.com/yashkkapilesh/roadmap-timemachine): churn analytics for roadmaps
- [statusd](https://github.com/yashkkapilesh/statusd): cross-tool status diffs for PMs and TPMs
- [trace-graph](https://github.com/yashkkapilesh/trace-graph): why does this feature exist?
- [premortem](https://github.com/yashkkapilesh/premortem): A red-team panel for product bets
- [spec-drift](https://github.com/yashkkapilesh/spec-drift): did we build what we specified?
- [decision-ledger](https://github.com/yashkkapilesh/decision-ledger): product decisions vanish into Slack
- [meeting-receipt](https://github.com/yashkkapilesh/meeting-receipt): the cost and outcome of every meeting
- [launch-gate](https://github.com/yashkkapilesh/launch-gate): launch readiness in CI
- [alignment-radar](https://github.com/yashkkapilesh/alignment-radar): do we actually agree?
- [exec-lens](https://github.com/yashkkapilesh/exec-lens): read any PRD or spec through three lenses: a 3-line exec brief, a sales FAQ and a legal/risk view, each line linked to its source paragraph
- [ab-sanity](https://github.com/yashkkapilesh/ab-sanity): would your A/B test survive a stats reviewer?
- [metric-tree](https://github.com/yashkkapilesh/metric-tree): north-star decomposition for PMs
- [post-launch-review](https://github.com/yashkkapilesh/post-launch-review): the post-launch review nobody runs, in one command
- [track-audit](https://github.com/yashkkapilesh/track-audit): tracking plan vs code
- [uat-runner](https://github.com/yashkkapilesh/uat-runner): from acceptance criteria to a recorded UAT run
- [screen2process](https://github.com/yashkkapilesh/screen2process): as-is processes from screen recordings and click logs
- [rules-archaeologist](https://github.com/yashkkapilesh/rules-archaeologist): business rules dug out of legacy code
- [change-impact](https://github.com/yashkkapilesh/change-impact): diff two versions of a BRD or PRD and see which Jira/Linear stories, tests and API endpoints the change reaches
- [pm-wrapped](https://github.com/yashkkapilesh/pm-wrapped): your year in product as eight bold story cards
- [pm-bench](https://github.com/yashkkapilesh/pm-bench): an open benchmark of LLMs on real PM work: 100 tasks across PRD critique, prioritisation, synthesis faithfulness, metric reasoning and requirement quality
- [product-sense-daily](https://github.com/yashkkapilesh/product-sense-daily): A daily product-sense puzzle for PMs
- [pm-interview-gym](https://github.com/yashkkapilesh/pm-interview-gym): mock PM interviews scored like a boxing judge
- [product-md](https://github.com/yashkkapilesh/product-md): product.md: an open standard for a /product/ folder (product, personas, metrics, strategy, decisions) that every agent and PM tool can read

If pulse saves you a Monday morning, a star on GitHub helps other PMs find it. Thank you!

## License

[MIT](LICENSE) © 2026 yashkkapilesh. The reports embed two fonts, both under the SIL Open Font License 1.1:
Schibsted Grotesk ([licence](src/productpulse/assets/fonts/OFL-SchibstedGrotesk.txt)) and JetBrains Mono
([licence](src/productpulse/assets/fonts/OFL-JetBrainsMono.txt)).
