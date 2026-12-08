"""Command line entry point: python -m freedevtools <command>."""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request

from . import content, readme
from .ai import AI
from .catalog import ROOT, load_catalog, load_changes, load_config, load_status, save_status, validate
from .markdown import split_front_matter
from .watch import Run


def cmd_validate(_args) -> int:
    problems = validate(load_catalog())
    for p in problems:
        print(f"✗ {p}")
    tools = sum(len(c["tools"]) for c in load_catalog())
    print(f"{'✓' if not problems else '✗'} {tools} tools checked, {len(problems)} problems")
    return 1 if problems else 0


def cmd_run(args) -> int:
    cfg = load_config()
    categories = load_catalog()
    problems = validate(categories)
    if problems:
        print("Catalog is invalid, aborting:\n" + "\n".join(problems))
        return 1
    status = load_status()
    ai = AI(cfg["ai"]["max_calls_per_run"], cfg["ai"]["max_calls_per_day"], enabled=not args.no_ai)
    run = Run(categories, status, cfg, ai, dry_run=args.dry_run)

    shards = max(1, int(cfg["checks"]["shards"]))
    if args.shard == "all":
        shard = None
    elif args.shard == "auto":
        every = max(1, int(cfg["checks"].get("every_hours", max(1, 24 // shards))))
        shard = (run.now.hour // every) % shards  # consecutive runs take consecutive shards
    else:
        try:
            shard = int(args.shard)
        except ValueError:
            print(f"✗ Invalid --shard value {args.shard!r}: expected 'auto', 'all', or 0-{shards - 1}", file=sys.stderr)
            return 2
        if not 0 <= shard < shards:
            print(f"✗ Invalid --shard value {shard}: expected 0-{shards - 1}", file=sys.stderr)
            return 2
    tools = run.select(shard, args.limit)
    providers = [p["name"] for p in ai.configured()] or ["none (template mode)"]
    print(f"▶ Checking {len(tools)} tools (shard {'all' if shard is None else f'{shard + 1}/{shards}'}), "
          f"AI providers: {', '.join(providers)}, AI budget left today: {ai.remaining()}")

    results = run.check(tools, workers=args.workers)
    run.verify(results)
    run.bury_long_dead()
    events = run.finish()
    if not args.dry_run:
        save_status(status)
    written = [] if args.dry_run else content.run(categories, status, ai, run.now, int(cfg.get("content", {}).get("compares_per_day", 8)))
    if not args.dry_run:
        ai.save_usage()
        readme.write(load_catalog(), status, cfg)

    c = run.counts
    print(f"✓ checked {c['checked']} · links ok {c['ok']} · verified {c['verified']} · updated {c['updated']} "
          f"· flagged {c['flagged']} · removed {c['removed']} · dead {c['dead']} · AI calls {ai.run_calls}")
    for ev in events:
        print(f"  • {ev['type']}: {ev['name']}" + (f" → {ev.get('new')}" if ev.get("new") else ""))
    for title in written:
        print(f"  ✎ wrote: {title}")
    for line in ai.log[-10:]:
        print(f"  ai: {line}")

    msg = f"verify: {c['checked']} tools checked"
    if events:
        msg += f", {len(events)} change{'s' if len(events) != 1 else ''}"
    if written:
        msg += f", wrote {len(written)} post{'s' if len(written) != 1 else ''}"
    details = [f"- {ev['type']}: {ev['name']}" for ev in events[:20]] + [f"- wrote: {t}" for t in written]
    if not args.dry_run:
        (ROOT / ".commit-msg").write_text(msg + "\n\n" + "\n".join(details) + "\n")
    return 0


def cmd_build(args) -> int:
    from .site import Site
    cfg = load_config()
    categories = load_catalog()
    status = load_status()
    readme.write(categories, status, cfg)
    pages = Site(categories, status, cfg, base=args.base).build()
    print(f"✓ built {pages} pages into site/ and refreshed README.md")
    return 0


def cmd_indexnow(_args) -> int:
    """Tell Bing/Yandex (IndexNow) which pages changed in the last run. Free, no account needed."""
    cfg = load_config()
    key = cfg.get("seo", {}).get("indexnow_key")
    if not key:
        return 0
    url = cfg["site"]["url"].rstrip("/")
    last_run = load_status().get("meta", {}).get("last_run")
    changed: set[str] = set()
    if last_run:
        for ev in load_changes():
            if ev.get("time") != last_run:
                continue
            if ev.get("type") == "removed":
                changed.add(f"{url}/graveyard/")
            elif ev.get("slug"):
                changed.add(f"{url}/tool/{ev['slug']}/")
        run_date = str(last_run)[:10]
        for folder, prefix in ((content.COMPARE, "compare"), (content.BLOG, "blog")):
            if not folder.exists():
                continue
            for path in folder.glob("*.md"):
                meta, _ = split_front_matter(path.read_text())
                if str(meta.get("date", "")) == run_date:
                    changed.add(f"{url}/{prefix}/{path.stem}/")
    urls = sorted(changed | {f"{url}/", f"{url}/changes/"})
    host = url.split("/")[2]
    payload = {"host": host, "key": key, "keyLocation": f"{url}/{key}.txt", "urlList": urls}
    req = urllib.request.Request("https://api.indexnow.org/indexnow", data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json; charset=utf-8"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            print(f"✓ IndexNow: submitted {len(urls)} URLs (HTTP {resp.status})")
    except (urllib.error.URLError, TimeoutError) as exc:
        print(f"IndexNow skipped: {exc}")  # never fail the run over this
    return 0


def cmd_submit(_args) -> int:
    from .submit import main
    return main()


def load_dotenv() -> None:
    """Read KEY=value lines from .env for local runs. Real environment variables win."""
    import os
    path = ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.removeprefix("export ").split("=", 1)
        value = value.strip().strip('"').strip("'")
        if value and key.strip() not in os.environ:
            os.environ[key.strip()] = value


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(prog="freedevtools", description="Free Dev Tools: verify, write, build.")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="check links and free plans, write content, update README")
    run.add_argument("--shard", default="auto", help="auto (by UTC hour), all, or a shard number")
    run.add_argument("--limit", type=int, help="check at most N tools (for testing)")
    run.add_argument("--workers", type=int, default=8)
    run.add_argument("--no-ai", action="store_true", help="skip AI calls")
    run.add_argument("--dry-run", action="store_true", help="do not write any files")
    run.set_defaults(func=cmd_run)
    build = sub.add_parser("build", help="build the website into site/")
    build.add_argument("--base", default=None, help="URL path prefix (default from config)")
    build.set_defaults(func=cmd_build)
    sub.add_parser("validate", help="validate data/tools/*.yml").set_defaults(func=cmd_validate)
    sub.add_parser("indexnow", help="ping IndexNow with changed pages").set_defaults(func=cmd_indexnow)
    sub.add_parser("submit", help="process a tool suggestion issue (used by Actions)").set_defaults(func=cmd_submit)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
