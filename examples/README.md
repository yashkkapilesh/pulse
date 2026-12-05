# examples

| Path | What it is |
|------|-----------|
| `fixtures/` | Recorded API responses (HN, Reddit, App Store, GitHub, RSS/Atom) for **Lumenote**, a fictional notes app, plus its `pulse.json` and a `manifest.json` that pins "now" so runs are reproducible. Not real data. |
| `output/` | What pulse produced from those fixtures: Markdown digest, HTML report, JSON, SVG share card. |
| `workflows/pulse-weekly.yml` | Copy to `.github/workflows/` in your repo to get a weekly digest committed automatically. |

Regenerate the outputs (CI checks they are current):

```bash
pulse run --offline examples/fixtures/ -o examples/output
```
