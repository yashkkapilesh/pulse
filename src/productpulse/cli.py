"""Command-line interface: ``pulse run | demo | init | sources``."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from importlib import resources
from pathlib import Path

from productpulse import __version__, config, engine, llm
from productpulse.deliver import DeliveryError, send_email, send_slack, write_files
from productpulse.net import FixtureTransport, LiveTransport, Transport
from productpulse.render import badge_markdown, jsonout, markdown, svg, terminal
from productpulse.render import html as html_r
from productpulse.sources import get_sources

FORMATS = ("md", "html", "json", "svg")
RENDERERS = {"md": markdown.render, "html": html_r.render, "json": jsonout.render, "svg": svg.render}

EXIT_OK, EXIT_GATE, EXIT_USAGE, EXIT_DELIVERY = 0, 1, 2, 3


def _parse_now(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as e:
        raise argparse.ArgumentTypeError(f"invalid --now timestamp: {value!r}") from e
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _formats(value: str) -> list[str]:
    if value == "all":
        return list(FORMATS)
    fmts = [f.strip() for f in value.split(",") if f.strip()]
    bad = [f for f in fmts if f not in FORMATS]
    if bad:
        raise argparse.ArgumentTypeError(f"unknown format(s): {', '.join(bad)} (choose from {', '.join(FORMATS)}, all)")
    return fmts


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="pulse",
        description="What the internet said about your product in the last 30 days. "
        "Collects Hacker News, Reddit, App Store reviews, competitor GitHub releases and RSS feeds, "
        "ranks them with a transparent formula and writes a shareable digest.",
    )
    p.add_argument("--version", action="version", version=f"pulse {__version__}")
    sub = p.add_subparsers(dest="cmd", metavar="COMMAND")

    def add_run_args(sp: argparse.ArgumentParser, demo: bool = False) -> None:
        if not demo:
            sp.add_argument("-c", "--config", help="config file (default: pulse.json, or pulse.toml on 3.11+)")
            sp.add_argument("--offline", metavar="DIR", help="read recorded responses from DIR instead of the network")
            sp.add_argument("--window-days", type=int, help="override window_days from the config")
        sp.add_argument("-o", "--out", default="pulse-demo" if demo else "pulse-reports", help="output directory (default: %(default)s)")
        sp.add_argument("--format", type=_formats, default=list(FORMATS), help="comma list of md,html,json,svg or 'all' (default: all)")
        sp.add_argument("--stem", default="pulse-{date}", help="output file name stem; {date} is replaced (default: %(default)s)")
        sp.add_argument("--stdout", choices=("md", "json", "none"), default="none", help="also print the digest to stdout")
        sp.add_argument("--now", help="pretend it is this ISO timestamp (reproducible runs)")
        sp.add_argument("--llm", action="store_true", help="let an LLM (BYOK) write the summary paragraph; numbers stay code-computed")
        sp.add_argument("--llm-provider", choices=("anthropic", "openai", "ollama"), help="force an LLM provider")
        sp.add_argument("--slack", action="store_true", help="post the digest to PULSE_SLACK_WEBHOOK")
        sp.add_argument("--email", action="store_true", help="email the digest via PULSE_SMTP_* settings")
        sp.add_argument("--fail-under", type=int, metavar="PCT", help="exit 1 if positive share is below PCT")
        sp.add_argument("--max-negative", type=int, metavar="PCT", help="exit 1 if negative share is above PCT")
        sp.add_argument("-q", "--quiet", action="store_true", help="only print errors")

    run = sub.add_parser("run", help="collect, rank and write the digest")
    add_run_args(run)
    demo = sub.add_parser("demo", help="keyless offline demo using bundled fixtures for a fictional product")
    add_run_args(demo, demo=True)
    init = sub.add_parser("init", help="write a starter pulse.json")
    init.add_argument("--product", default="YourProduct")
    init.add_argument("--path", default="pulse.json")
    init.add_argument("--force", action="store_true")
    sub.add_parser("sources", help="list available sources (built-in + plugins)")
    return p


def _demo_dir() -> Path:
    return Path(str(resources.files("productpulse") / "demo_data"))


def _manifest_now(directory: Path) -> datetime | None:
    m = directory / "manifest.json"
    if m.is_file():
        try:
            return _parse_now(json.loads(m.read_text(encoding="utf-8")).get("now"))
        except (ValueError, argparse.ArgumentTypeError, AttributeError):
            return None
    return None


def _log(args: argparse.Namespace, msg: str) -> None:
    if not args.quiet:
        print(msg, file=sys.stderr)


def _color() -> bool:
    return terminal.use_color(sys.stderr)


def cmd_run(args: argparse.Namespace, demo: bool = False) -> int:
    env = dict(os.environ)
    offline_dir: Path | None
    if demo:
        offline_dir = _demo_dir()
        cfg_path: Path = offline_dir / "pulse.json"
    else:
        offline_dir = Path(args.offline) if args.offline else None
        if args.config:
            cfg_path = Path(args.config)
        elif offline_dir and (offline_dir / "pulse.json").is_file():
            cfg_path = offline_dir / "pulse.json"
        elif not Path("pulse.json").exists() and Path("pulse.toml").exists():
            cfg_path = Path("pulse.toml")
        else:
            cfg_path = Path("pulse.json")
    try:
        cfg = config.load(cfg_path)
        if not demo and args.window_days:
            cfg.window_days = int(config._num(args.window_days, "--window-days", 1, 365))
        now = _parse_now(args.now)
    except (config.ConfigError, argparse.ArgumentTypeError) as e:
        print(terminal.error(str(e), _color()), file=sys.stderr)
        return EXIT_USAGE

    transport: Transport
    if offline_dir is not None:
        try:
            transport = FixtureTransport(offline_dir)
        except FileNotFoundError as e:
            print(terminal.error(str(e), _color()), file=sys.stderr)
            return EXIT_USAGE
        now = now or _manifest_now(offline_dir) or engine.utcnow()
        _log(args, f"pulse: offline mode, reading fixtures from {offline_dir}")
    else:
        transport = LiveTransport()
        now = now or engine.utcnow()

    raw, warnings = engine.collect(cfg, transport, now, env=engine.env_snapshot())
    digest = engine.analyze(cfg, raw, now, warnings)

    if args.llm:
        prov = llm.detect_provider(env, args.llm_provider)
        _log(
            args,
            f"pulse: --llm: sending computed stats + top mention titles (no review bodies, no author names) to {prov or 'no provider'}",
        )
        try:
            digest.summary, label = llm.summarize(digest, env, args.llm_provider)
            digest.summary_source = f"LLM ({label})"
        except llm.LLMError as e:
            digest.warnings.append(f"LLM summary skipped: {e}")
            _log(args, terminal.warning(f"{e}; using the template summary", _color()))

    for w in digest.warnings:
        _log(args, terminal.warning(w, _color()))

    stem = args.stem.replace("{date}", f"{now:%Y-%m-%d}")
    if "/" in stem or "\\" in stem or stem.startswith("."):
        print(terminal.error("--stem must be a plain file name", _color()), file=sys.stderr)
        return EXIT_USAGE
    outputs = {fmt: RENDERERS[fmt](digest) for fmt in args.format}
    written = write_files(outputs, Path(args.out), stem)

    if args.stdout == "md":
        print(outputs.get("md") or markdown.render(digest))
    elif args.stdout == "json":
        print(outputs.get("json") or jsonout.render(digest))

    if "md" in outputs:
        md_path = next(p for p in written if p.suffix == ".md")
        hint = f"README badge: copy the last line of {md_path}"
    else:
        hint = f"README badge: {badge_markdown(digest)}"
    _log(args, "")
    _log(args, terminal.summary(digest, written, _color(), hint))

    rc = EXIT_OK
    if args.slack:
        try:
            send_slack(digest, env)
            _log(args, "  posted to Slack")
        except DeliveryError as e:
            print(terminal.error(str(e), _color()), file=sys.stderr)
            rc = EXIT_DELIVERY
    if args.email:
        try:
            send_email(digest, outputs.get("md") or markdown.render(digest), outputs.get("html") or html_r.render(digest), env)
            _log(args, "  sent email")
        except DeliveryError as e:
            print(terminal.error(str(e), _color()), file=sys.stderr)
            rc = EXIT_DELIVERY

    s = digest.stats
    if args.fail_under is not None and s["positive_pct"] < args.fail_under:
        print(f"pulse: positive share {s['positive_pct']}% is below --fail-under {args.fail_under}%", file=sys.stderr)
        return EXIT_GATE
    if args.max_negative is not None and s["negative_pct"] > args.max_negative:
        print(f"pulse: negative share {s['negative_pct']}% is above --max-negative {args.max_negative}%", file=sys.stderr)
        return EXIT_GATE
    return rc


def cmd_init(args: argparse.Namespace) -> int:
    path = Path(args.path)
    if path.exists() and not args.force:
        print(f"pulse: {path} already exists (use --force to overwrite)", file=sys.stderr)
        return EXIT_USAGE
    path.write_text(json.dumps(config.template(args.product), indent=2) + "\n", encoding="utf-8")
    print(f"wrote {path}; edit it, then run: pulse run")
    return EXIT_OK


def cmd_sources() -> int:
    for name, cls in sorted(get_sources().items()):
        print(f"{name:<16} {cls.description}")
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.cmd == "run":
        return cmd_run(args)
    if args.cmd == "demo":
        return cmd_run(args, demo=True)
    if args.cmd == "init":
        return cmd_init(args)
    if args.cmd == "sources":
        return cmd_sources()
    parser.print_help()
    return EXIT_OK


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
