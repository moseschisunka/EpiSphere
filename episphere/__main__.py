"""Start EpiSphere from a terminal.

    python -m episphere demo                    try it with made-up data
    python -m episphere serve --db district.db  open your own file in the browser
    python -m episphere import reports.csv --db district.db
    python -m episphere review --db district.db
    python -m episphere demo-site --out site    the demonstration as plain web pages
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from wsgiref.simple_server import WSGIRequestHandler, make_server

from . import __version__, demo, ingest, review, weeks
from .store import Store
from .web import App

LOCAL = ("127.0.0.1", "localhost", "::1")


class _Quiet(WSGIRequestHandler):
    def log_message(self, *args):  # the terminal stays readable
        pass


def serve(store: Store, host: str, port: int) -> None:
    app = App(store, allowed_hosts={host})
    with make_server(host, port, app, handler_class=_Quiet) as server:
        shown = "localhost" if host in LOCAL else host
        print(f"EpiSphere {__version__} is running. Open http://{shown}:{port}/ in a browser on this computer.")
        print(f"Reports are kept in {Path(store.path).resolve()}")
        if host not in LOCAL:
            print("WARNING: EpiSphere has no sign-in yet. Anyone who can reach this address can read and change the reports.")
        print("Press Ctrl+C to stop.")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped. Your reports are saved.")


def cmd_serve(args) -> int:
    serve(Store(args.db), args.host, args.port)
    return 0


def cmd_demo(args) -> int:
    path = Path(args.db)
    store = Store(str(path))
    if not store.has_data():
        print("Writing made-up demonstration data. No number in it describes a real place.")
        summary = demo.fill(store)
        print(f"  {summary['new']:,} weekly counts written to {path}")
    elif store.get("demo") != "1":
        print(f"{path} holds real reports, so the demonstration was not written there. Choose another file with --db.", file=sys.stderr)
        return 2
    if args.no_serve:
        return 0
    serve(store, args.host, args.port)
    return 0


def cmd_demo_site(args) -> int:
    from .site import Site
    base = args.base
    if base is not None:
        base = "/" + base.strip("/") + "/" if base.strip("/") else "/"
    count = Site(weeks_shown=args.weeks).build(Path(args.out), base, Path(args.runtime) if args.runtime else None)
    print(f"Wrote EpiSphere's website to {Path(args.out).resolve()}: {count:,} files.")
    print("It holds the front page, the demonstration (made-up data only) and the copy that runs in a visitor's browser.")
    print("It can be put on any web host that serves files. No visitor's reports ever reach that host.")
    return 0


def cmd_import(args) -> int:
    store = Store(args.db)
    data = Path(args.file).read_bytes()
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    parsed = ingest.parse(text)
    if parsed.problem:
        print(f"Not accepted: {parsed.problem}", file=sys.stderr)
        return 2
    p = ingest.preview(store, parsed)
    print(f"{Path(args.file).name}: {p['accepted']:,} rows read, {p['refused']:,} refused, {p['blanks']:,} blank counts read as no report.")
    print(f"  new counts: {p['new']:,}   corrections: {p['changed']:,}   already held: {p['same']:,}")
    for line, why in parsed.errors[:20]:
        print(f"  line {line}: {why}")
    if parsed.error_count > 20:
        print(f"  ... and {parsed.error_count - 20:,} more refused rows")
    if args.check:
        print("Nothing was saved (--check).")
        return 0
    if p["new"] + p["changed"] == 0:
        print("Nothing new to save.")
        return 0
    ingest.apply(store, parsed.rows, Path(args.file).name)
    print("Saved.")
    return 0


def cmd_review(args) -> int:
    store = Store(args.db)
    if not store.has_data():
        print("There are no reports in this file yet.", file=sys.stderr)
        return 2
    first, last = store.week_range()
    week = max(first, min(weeks.parse(args.week), last)) if args.week else last
    s = review.summary(store, week)
    print(f"{weeks.label(week)} ({weeks.span(week)})")
    print(f"  {len(s.signals)} signals, {len(s.silent)} units silent, {s.within_usual:,} of {s.assessed:,} counts within the usual range")
    for x in s.signals:
        print(f"  SIGNAL  {x['unit']}: {x['disease']}: {x['reason']}")
    for u in s.silent:
        print(f"  SILENT  {u.unit}: no report for {u.weeks_silent} week{'s' if u.weeks_silent != 1 else ''}")
    print("A signal is a reason to check, not a declared outbreak.")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m episphere", description="EpiSphere: which of this week's counts need a call?")
    parser.add_argument("--version", action="version", version=f"EpiSphere {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p, db):
        p.add_argument("--db", default=db, help=f"the file the reports are kept in (default: {db})")

    def network(p):
        p.add_argument("--port", type=int, default=8765)
        p.add_argument("--host", default="127.0.0.1", help="leave as it is unless you know why; there is no sign-in yet")

    p = sub.add_parser("serve", help="open your reports in the browser")
    common(p, "episphere.db"); network(p); p.set_defaults(run=cmd_serve)
    p = sub.add_parser("demo", help="try EpiSphere with made-up data")
    common(p, "episphere-demo.db"); network(p)
    p.add_argument("--no-serve", action="store_true", help="write the file and stop")
    p.set_defaults(run=cmd_demo)
    p = sub.add_parser("demo-site", help="write EpiSphere's website (front page, demonstration, in-browser copy) for a web host that only serves files")
    p.add_argument("--runtime", help="a folder holding Pyodide's files, so the site carries its own copy instead of fetching it from a CDN")
    p.add_argument("--out", default="site", help="the folder to write into (default: site)")
    p.add_argument("--weeks", type=int, default=8, help="how many of the newest weeks to include (default: 8)")
    p.add_argument("--base", help="the address the site will sit under, for example /EpiSphere/; only its 'page not found' page needs it")
    p.set_defaults(run=cmd_demo_site)
    p = sub.add_parser("import", help="add a CSV file of weekly counts")
    p.add_argument("file"); common(p, "episphere.db")
    p.add_argument("--check", action="store_true", help="show what would be saved, and save nothing")
    p.set_defaults(run=cmd_import)
    p = sub.add_parser("review", help="print this week's signals")
    common(p, "episphere.db"); p.add_argument("--week", help="for example 2026W48; the newest week if left out")
    p.set_defaults(run=cmd_review)

    args = parser.parse_args(argv)
    try:
        return args.run(args)
    except ValueError as err:
        print(str(err), file=sys.stderr)
        return 2
    except OSError as err:
        print(f"Could not do that: {err}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
