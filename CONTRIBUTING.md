# Contributing to pulse

Thanks for helping. pulse is small on purpose: standard library only at runtime, a deterministic core, and every
number explainable. Contributions that keep it that way are very welcome.

## Dev setup

```bash
git clone https://github.com/yashkkapilesh/pulse
cd pulse
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
python -m pytest            # all tests use recorded fixtures; no network
ruff check src tests && ruff format --check src tests
pulse demo                  # keyless offline demo
```

If you change ranking, sentiment, themes or rendering, regenerate the committed examples (a test checks they are
up to date):

```bash
pulse run --offline examples/fixtures/ -o examples/output
```

## Adding a source

Sources live in `src/productpulse/sources/`, one module each.

1. Create `src/productpulse/sources/mysource.py`:

   ```python
   from productpulse.models import Item
   from productpulse.sources import Context, Source, register
   from productpulse.sources._util import parse_date, parse_json

   @register
   class MySource(Source):
       name = "mysource"                       # used in pulse.json "sources"
       description = "What it reads (keyless?)"
       targeted = False                        # True if every item is inherently about the product

       def enabled(self, ctx: Context) -> bool:
           return True                         # False when config gives it nothing to do

       def collect(self, ctx: Context) -> list[Item]:
           url = "https://api.example.com/search?q=..."
           body = ctx.transport.get(url, fixture="mysource.json")   # ALWAYS fetch via ctx.transport
           data = parse_json(body, "mysource")
           return [Item(source=self.name, id=..., title=..., url=..., created=parse_date(...),
                        points=..., comments=...) for ... in data]
   ```

2. Import it at the bottom of `src/productpulse/sources/__init__.py` so it registers.
3. Add a default weight in `DEFAULT_SOURCE_WEIGHTS` (`config.py`) and a label in `render/__init__.py`.
4. Add a recorded response under `tests/` or `examples/fixtures/` (named after the `fixture=` key) and tests that use
   `FakeTransport` / `FixtureTransport`. **Tests must never hit the network.**
5. Document config keys in the README.

Rules for sources: HTTPS only, go through `ctx.transport` (it handles timeouts, size caps, retries and the
User-Agent), respect the service's terms and rate limits, never put personal data in requests, and read keys only
from `ctx.env` (add the variable name to `engine.env_snapshot()`).

### Third-party source plugins

You can also ship a source in your own package without forking:

```toml
[project.entry-points."productpulse.sources"]
mysource = "my_package.mysource:MySource"
```

## Adding sentiment words or themes

- Sentiment: edit `POSITIVE` / `NEGATIVE` / `LEXICON` in `src/productpulse/sentiment.py` and add a test case.
- Themes: add or edit an entry in `TAXONOMY` in `src/productpulse/themes.py`.

## Pull requests

- Keep PRs focused; include tests.
- No new runtime dependencies.
- Update `CHANGELOG.md` under "Unreleased".
- By contributing you agree your work is released under the MIT license and that you follow the
  [Code of Conduct](CODE_OF_CONDUCT.md).
