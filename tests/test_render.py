"""Rendering logic: headline, text fitting, chart buckets, card layout, terminal output."""

from __future__ import annotations

import io
import re
import unittest
import xml.etree.ElementTree as ET

from helpers import NOW, cfg, item
from productpulse import engine
from productpulse.render import daily, finding, lede, peak, peak_head, svg, terminal, textfit
from productpulse.render import html as html_r
from productpulse.render import markdown as md
from test_outputs import evil_digest, fixture_digest

ANSI = re.compile(r"\x1b\[[0-9;]*m")


class TestFinding(unittest.TestCase):
    def test_fixture_headline(self):
        self.assertEqual(finding(fixture_digest()), "Design & UX won praise; bugs & reliability drew the complaints")

    def test_empty_window(self):
        d = engine.analyze(cfg(), [], NOW)
        self.assertEqual(finding(d), "A quiet month: no one mentioned Lumenote")
        self.assertIn("Nothing about Lumenote", lede(d))

    def test_no_themes_falls_back_to_count(self):
        d = engine.analyze(cfg(), [item(title="Lumenote")], NOW)
        d.themes = []
        self.assertEqual(finding(d), "Lumenote came up 1 time in 30 days")

    def test_lede_names_peak_story(self):
        self.assertIn("Busiest day: Dec 2, 6 mentions, mostly negative. Top story:", lede(fixture_digest()))


class TestPeakNote(unittest.TestCase):
    def test_annotation_mood_matches_chart_dot(self):
        d = fixture_digest()
        days = daily(d)
        idx, _ = peak(d, days)
        head = peak_head(d, days[idx])
        self.assertEqual(head, "Dec 2, 6 mentions, mostly negative")
        self.assertEqual(days[idx].mood, "negative")
        for out in (html_r.render(d), svg.render(d), md.render(d)):
            self.assertIn(head, out)
        card = svg.render(d)
        self.assertIn("Busiest day: Dec 2, 6 mentions, mostly negative", card)
        self.assertNotIn("Top story", card)


class TestDaily(unittest.TestCase):
    def test_buckets_cover_window_and_sum(self):
        d = fixture_digest()
        days = daily(d)
        self.assertEqual(len(days), 31)
        self.assertEqual(sum(x.total for x in days), d.stats["mentions"])
        self.assertEqual(sum(sum(x.by_source.values()) for x in days), d.stats["mentions"])
        idx, lead = peak(d, days)
        self.assertEqual(days[idx].total, max(x.total for x in days))
        self.assertIsNotNone(lead)

    def test_long_windows_bucket_by_week(self):
        d = engine.analyze(cfg(window_days=180), [item()], NOW)
        days = daily(d)
        self.assertLessEqual(len(days), 27)
        self.assertEqual(sum(x.total for x in days), 1)


class TestTextFit(unittest.TestCase):
    def test_width_grows_with_text_and_size(self):
        self.assertLess(textfit.text_width("abc", 20), textfit.text_width("abcd", 20))
        self.assertAlmostEqual(textfit.text_width("abc", 40), 2 * textfit.text_width("abc", 20))

    def test_ellipsize_fits(self):
        s = textfit.ellipsize("x" * 500, 300, 20)
        self.assertTrue(s.endswith("…"))
        self.assertLessEqual(textfit.text_width(s, 20), 300)
        self.assertEqual(textfit.ellipsize("short", 300, 20), "short")

    def test_fit_shrinks_then_truncates(self):
        size, lines = textfit.fit("word " * 4, 1072, (60, 48), 2)
        self.assertEqual(size, 60)
        self.assertEqual(len(lines), 1)
        size, lines = textfit.fit("a much longer headline " * 20, 1072, (60, 48), 2)
        self.assertEqual(size, 48)
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[-1].endswith("…"))
        for line in lines:
            self.assertLessEqual(textfit.text_width(line, size), 1072)

    def test_ellipsize_cuts_at_word_boundary(self):
        text = "Lumenote 3.0 is out and the encrypted sync is fantastic"
        for width in range(120, 520, 7):
            out = textfit.ellipsize(text, width, 17, 600)
            if out == text:
                continue
            self.assertTrue(out.endswith("…"))
            self.assertIn(out[:-1], text)
            words = out[:-1].split(" ")
            self.assertTrue(all(w in text.split(" ") for w in words), out)

    def test_long_single_word_is_cut(self):
        lines = textfit.wrap("W" * 200, 400, 40)
        self.assertEqual(len(lines), 1)
        self.assertLessEqual(textfit.text_width(lines[0], 40), 400)


class TestCard(unittest.TestCase):
    def test_root_and_full_bleed(self):
        out = svg.render(fixture_digest())
        self.assertTrue(out.startswith('<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" viewBox="0 0 1200 630"'))
        self.assertIn('<rect width="1200" height="630" fill="#FFFFFF"/>', out)
        self.assertIn("@font-face", out)
        ET.fromstring(out)

    def test_long_evil_text_fits_and_escapes(self):
        d = evil_digest()
        d.product = "Acme <b>" + "Very Long Product Name " * 10
        out = svg.render(d)
        ET.fromstring(out)
        self.assertNotIn("<b>", out)
        lay = svg.layout(d)
        self.assertLessEqual(len(lay["headline"]), 2)
        for line in lay["headline"]:
            self.assertLessEqual(textfit.text_width(line, lay["headline_size"]), 1072)
        self.assertLessEqual(textfit.text_width(lay["nameplate"], 30, 900) + textfit.text_width(lay["edition"], 20, 600), 1072)

    def test_empty_digest_card(self):
        out = svg.render(engine.analyze(cfg(), [], NOW))
        ET.fromstring(out)
        self.assertIn("No mentions in this window", out)


class TestHTML(unittest.TestCase):
    def test_structure(self):
        out = html_r.render(fixture_digest())
        self.assertIn("font-src data:", out)
        self.assertIn("@font-face", out)
        self.assertIn("prefers-color-scheme:dark", out)
        self.assertIn(":root[data-theme=dark]", out)
        self.assertIn("Part of the PM tools family", out)
        self.assertEqual(out.count('class="col"'), 31)
        self.assertIn("<h1>Design &amp; UX won praise", out)

    def test_nice_step(self):
        self.assertEqual(html_r.nice_step(3), 1)
        self.assertEqual(html_r.nice_step(6), 2)
        self.assertEqual(html_r.nice_step(40), 20)

    def test_empty_digest(self):
        out = html_r.render(engine.analyze(cfg(), [], NOW))
        self.assertIn("A quiet month", out)


class TestMarkdown(unittest.TestCase):
    def test_reads_like_a_newsletter(self):
        out = md.render(fixture_digest())
        self.assertTrue(out.startswith("# Design & UX won praise"))
        self.assertIn("## Top stories", out)
        self.assertIn("Part of the PM tools family", out)

    def test_sparkline(self):
        self.assertEqual(md.sparkline([0, 1, 2]), "·▅█")
        self.assertEqual(md.sparkline([0, 0]), "··")


class TestTerminal(unittest.TestCase):
    def test_plain_fits_80_columns(self):
        out = terminal.summary(fixture_digest(), [], color=False)
        self.assertNotIn("\x1b", out)
        self.assertTrue(all(len(line) <= 80 for line in out.splitlines()))

    def test_color_only_on_tty_without_no_color(self):
        out = terminal.summary(fixture_digest(), [], color=True)
        self.assertIn("\x1b[1m", out)
        self.assertTrue(all(len(ANSI.sub("", line)) <= 80 for line in out.splitlines()))
        tty = io.StringIO()
        tty.isatty = lambda: True  # type: ignore[method-assign]
        self.assertTrue(terminal.use_color(tty, {}))
        self.assertFalse(terminal.use_color(tty, {"NO_COLOR": ""}))
        self.assertFalse(terminal.use_color(io.StringIO(), {}))


if __name__ == "__main__":
    unittest.main()
