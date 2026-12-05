## What does this change?

<!-- One or two sentences. Link the issue if there is one. -->

## Checklist

- [ ] `python -m pytest` passes (tests use fixtures only, no network)
- [ ] `ruff check src tests` and `ruff format --check src tests` pass
- [ ] No new runtime dependencies (standard library only)
- [ ] If output changed: regenerated `examples/output/` with `pulse run --offline examples/fixtures/ -o examples/output`
- [ ] New source? Registered with `@register`, has fixture-based tests, respects timeouts/HTTPS via `ctx.transport`
- [ ] CHANGELOG.md updated under "Unreleased"
