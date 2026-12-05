from __future__ import annotations

import contextlib
import filecmp
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from helpers import FIXTURES, NOW, ROOT, cfg, item
from productpulse import cli, deliver, engine, llm
from productpulse.config import load
from productpulse.net import FixtureTransport
from productpulse.render import badge_url, jsonout, markdown, svg
from productpulse.render import html as html_r

DEMO_DATA = ROOT / "src" / "productpulse" / "demo_data"
EXAMPLE_OUT = ROOT / "examples" / "output"


def fixture_digest():
    c = load(FIXTURES / "pulse.json")
    raw, warnings = engine.collect(c, FixtureTransport(FIXTURES), NOW)
    return engine.analyze(c, raw, NOW, warnings)


def evil_digest():
    evil = '<script>alert(1)</script> | [x](javascript:alert(2)) "quoted"'
    it = item(title=f"Lumenote {evil}", text=evil, author=evil, url="javascript:alert(3)", channel=evil)
    rv = item(id="r", kind="review", rating=1, title=evil, text=evil, author=evil, targeted=True, url="https://apps.apple.com/x")
    mv = item(id="m", kind="release", competitor=evil, title=evil, text=evil, targeted=True, url="https://g.example/r")
    return engine.analyze(cfg(product=f"Acme {evil}"), [it, rv, mv], NOW)


class TestFixturesEndToEnd(unittest.TestCase):
    def test_bundled_demo_data_matches_examples(self):
        cmp = filecmp.dircmp(DEMO_DATA, FIXTURES)
        self.assertEqual(cmp.left_only + cmp.right_only + cmp.diff_files, [])

    def test_fixture_numbers(self):
        d = fixture_digest()
        self.assertEqual(d.warnings, [])
        self.assertEqual(d.stats["mentions"], 80)
        self.assertEqual(d.stats["competitor_moves"], 11)
        self.assertEqual(d.mentions[0].source, "hackernews")
        self.assertGreater(d.stats["dropped"]["duplicate"], 0)
        self.assertEqual(d.stats["dropped"]["excluded"], 1)

    def test_deterministic_and_matches_committed_examples(self):
        a, b = fixture_digest(), fixture_digest()
        self.assertEqual(jsonout.render(a), jsonout.render(b))
        for fmt, fn in {"md": markdown.render, "html": html_r.render, "json": jsonout.render, "svg": svg.render}.items():
            committed = (EXAMPLE_OUT / f"pulse-2026-12-05.{fmt}").read_text(encoding="utf-8")
            self.assertEqual(fn(a), committed, f"examples/output/*.{fmt} is stale; regenerate it")


class TestRenderSafety(unittest.TestCase):
    def test_html_escapes_and_has_csp(self):
        out = html_r.render(evil_digest())
        self.assertNotIn("<script>", out)
        self.assertNotIn('href="javascript:', out)
        self.assertIn("Content-Security-Policy", out)
        self.assertIn("default-src 'none'", out)

    def test_svg_escapes(self):
        out = svg.render(evil_digest())
        self.assertNotIn("<script>", out)
        self.assertTrue(out.startswith("<svg"))
        import xml.etree.ElementTree as ET

        ET.fromstring(out)  # well-formed

    def test_markdown_escapes(self):
        out = markdown.render(evil_digest())
        self.assertNotIn("<script>", out)
        self.assertNotIn(" [x](javascript:", out)
        self.assertIn("\\[x\\](javascript:", out)  # escaped -> rendered as literal text

    def test_json_roundtrip(self):
        data = json.loads(jsonout.render(fixture_digest()))
        self.assertEqual(data["schema_version"], 1)
        self.assertIn("score_parts", data["mentions"][0])

    def test_badge(self):
        self.assertTrue(badge_url(fixture_digest()).startswith("https://img.shields.io/badge/"))


class TestDelivery(unittest.TestCase):
    def test_slack_requires_slack_https_host(self):
        d = fixture_digest()
        with self.assertRaises(deliver.DeliveryError):
            deliver.send_slack(d, {})
        with self.assertRaises(Exception):
            deliver.send_slack(d, {"PULSE_SLACK_WEBHOOK": "http://hooks.slack.com/x"})
        with self.assertRaises(deliver.DeliveryError):
            deliver.send_slack(d, {"PULSE_SLACK_WEBHOOK": "https://evil.example/x"})

    def test_slack_payload_escapes(self):
        p = deliver.slack_payload(evil_digest())
        self.assertNotIn("<script>", p["text"])

    def test_slack_post_mocked(self):
        with mock.patch("urllib.request.urlopen") as uo:
            uo.return_value.__enter__.return_value.read.return_value = b"ok"
            deliver.send_slack(fixture_digest(), {"PULSE_SLACK_WEBHOOK": "https://hooks.slack.com/services/T/B/X"})
            req = uo.call_args[0][0]
            self.assertEqual(req.get_method(), "POST")
            self.assertIn("Lumenote", json.loads(req.data)["text"])

    def test_email_message(self):
        d = fixture_digest()
        env = {"PULSE_EMAIL_FROM": "pulse@example.com", "PULSE_EMAIL_TO": "a@example.com, b@example.com"}
        msg = deliver.build_email(d, "md", "<p>html</p>", env)
        self.assertIn("Lumenote pulse", msg["Subject"])
        self.assertEqual(msg["To"], "a@example.com, b@example.com")
        with self.assertRaises(deliver.DeliveryError):
            deliver.build_email(d, "md", "h", {"PULSE_EMAIL_FROM": "x@example.com"})


class TestLLM(unittest.TestCase):
    def test_no_provider_by_default(self):
        self.assertIsNone(llm.detect_provider({}))
        with self.assertRaises(llm.LLMError):
            llm.summarize(fixture_digest(), {})

    def test_prompt_excludes_authors_and_review_bodies(self):
        d = fixture_digest()
        prompt = llm.build_prompt(d)
        self.assertIn("80 mentions", prompt)
        self.assertNotIn("reviewer0", prompt)
        self.assertNotIn("hnuser", prompt)
        self.assertNotIn("Lost work twice", prompt)  # review body

    def test_anthropic_call_mocked(self):
        captured = {}

        def fake_post(url, payload, headers):
            captured.update(url=url, payload=payload, headers=headers)
            return {"content": [{"type": "text", "text": "  A  calm   month. "}]}

        with mock.patch.object(llm, "_post", side_effect=fake_post):
            text, prov = llm.summarize(fixture_digest(), {"ANTHROPIC_API_KEY": "k"})
        self.assertEqual((text, prov), ("A calm month.", "anthropic"))
        self.assertTrue(captured["url"].startswith("https://api.anthropic.com/"))

    def test_plain_http_only_for_localhost(self):
        with self.assertRaises(llm.LLMError):
            llm._post("http://remote.example.com/api/chat", {}, {})


class TestCLI(unittest.TestCase):
    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = cli.main(list(args))
        return rc, out.getvalue(), err.getvalue()

    def test_demo_writes_all_formats(self):
        with tempfile.TemporaryDirectory() as tmp:
            rc, _, err = self.run_cli("demo", "-o", tmp)
            self.assertEqual(rc, 0, err)
            self.assertEqual(sorted(p.suffix for p in Path(tmp).iterdir()), [".html", ".json", ".md", ".svg"])
            self.assertIn("80  mentions", err)
            self.assertIn("Design & UX won praise", err)

    def test_offline_run_and_gates(self):
        with tempfile.TemporaryDirectory() as tmp:
            rc, out, _ = self.run_cli("run", "--offline", str(FIXTURES), "-o", tmp, "--format", "json", "--stdout", "json", "-q")
            self.assertEqual(rc, 0)
            self.assertEqual(json.loads(out)["stats"]["mentions"], 80)
            rc, _, err = self.run_cli("run", "--offline", str(FIXTURES), "-o", tmp, "--format", "md", "--fail-under", "90", "-q")
            self.assertEqual(rc, 1)
            self.assertIn("below --fail-under", err)
            rc, _, _ = self.run_cli("run", "--offline", str(FIXTURES), "-o", tmp, "--format", "md", "--max-negative", "10", "-q")
            self.assertEqual(rc, 1)

    def test_bad_config_exit_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "pulse.json"
            p.write_text("{not json", encoding="utf-8")
            rc, _, err = self.run_cli("run", "-c", str(p), "-o", tmp)
            self.assertEqual(rc, 2)
            self.assertIn("invalid JSON", err)

    def test_init_and_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "pulse.json"
            rc, _, _ = self.run_cli("init", "--product", "Acme", "--path", str(p))
            self.assertEqual(rc, 0)
            self.assertEqual(load(p).product, "Acme")
            rc, _, _ = self.run_cli("init", "--path", str(p))
            self.assertEqual(rc, 2)
        rc, out, _ = self.run_cli("sources")
        self.assertIn("hackernews", out)

    def test_stem_cannot_escape_out_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            rc, _, _ = self.run_cli("demo", "-o", tmp, "--stem", "../evil")
            self.assertEqual(rc, 2)


if __name__ == "__main__":
    unittest.main()
