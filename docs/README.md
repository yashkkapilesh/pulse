# docs

- `report.png`: screenshot of the HTML report for the bundled example, used in the README. Regenerate it with
  Playwright at 1280×800, device scale factor 2, after `pulse run --offline examples/fixtures/ -o examples/output`.
- `demo.tape`: [vhs](https://github.com/charmbracelet/vhs) script that records a terminal demo GIF:
  `vhs docs/demo.tape` (writes `docs/demo.gif`, which is not committed).
