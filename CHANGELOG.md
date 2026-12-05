# Changelog

## Unreleased

- Add a script-free report section index, keyboard skip link, mobile navigation, print styles, and explicit table header scope.

All notable changes to this project are documented here.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed
- Redesigned every output as a weekly newspaper: emerald masthead, the finding as the headline, a mentions-per-day
  chart stacked by source with each day's mood marked, top stories in columns, real tables.
- Markdown digest now reads like a newsletter (headline, numbers, top stories, reviews, themes, competitor moves).
- New 1200×630 share card with measured, ellipsized text; terminal summary fits 80 columns and respects `NO_COLOR`.
- Reports embed Schibsted Grotesk and JetBrains Mono (SIL OFL 1.1) as data URIs; no external requests.

## [0.1.0] - 2026-12-05

### Added
- `pulse run`: collect mentions of one product from Hacker News (Algolia API), Reddit (public JSON),
  Apple App Store reviews (RSS JSON), competitor GitHub releases and any RSS/Atom feed.
- Pluggable source registry (`@register` + `productpulse.sources` entry points).
- Deterministic ranking: source weight x log engagement x recency half-life x keyword relevance.
- Dedupe by normalised URL and title similarity; cross-posts merge their engagement.
- Transparent sentiment lexicon (negation + intensifiers; star ratings dominate for reviews).
- Theme clustering: readable taxonomy plus emergent keywords.
- Outputs: Markdown digest, self-contained HTML report (strict CSP), JSON, SVG share card, shields.io badge.
- Delivery: files, Slack incoming webhook, SMTP email (STARTTLS / SSL).
- Optional BYOK LLM executive summary (Anthropic, OpenAI-compatible, Ollama); numbers stay code-computed.
- `pulse demo` / `pulse run --offline DIR`: keyless offline demo with recorded fixtures for a fictional product.
- Composite GitHub Action (`action.yml`) and example weekly workflow that commits the digest.
- Agent Skill (`skill/pulse/SKILL.md`).
- CI gates: `--fail-under PCT` (positive share) and `--max-negative PCT`.

[Unreleased]: https://github.com/yashkkapilesh/pulse/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/yashkkapilesh/pulse/releases/tag/v0.1.0
