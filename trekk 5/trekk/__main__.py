"""Command line:

  python -m trekk serve [--host 0.0.0.0] [--port 8000]   run the web app (scrapes every TREKK_SCRAPE_INTERVAL_MIN)
  python -m trekk scrape [--scope app|all]                scrape Recreation.gov once, write the workbook + JSON, check alerts
  python -m trekk check-alerts                            check every active alert against the current data
  python -m trekk routes ...                              the original route finder CLI (see trekk/engine.py)
"""
import argparse
import asyncio
import json
import logging
import os
import sys


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "routes":
        from . import engine
        engine.main(argv[1:])
        return 0
    ap = argparse.ArgumentParser(prog="python -m trekk")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sv = sub.add_parser("serve")
    sv.add_argument("--host", default=os.environ.get("HOST", "0.0.0.0"))
    sv.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    sc = sub.add_parser("scrape")
    sc.add_argument("--scope", choices=["app", "all"])
    sub.add_parser("check-alerts")
    a = ap.parse_args(argv)
    logging.basicConfig(level=os.environ.get("TREKK_LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    if a.cmd == "serve":
        import uvicorn
        from .web import create_app
        uvicorn.run(create_app(), host=a.host, port=a.port, proxy_headers=True, forwarded_allow_ips="*", workers=1)
        return
    from .config import settings
    from .web import Trekk
    if a.cmd == "scrape":
        if a.scope:
            settings.scrape_scope = a.scope
        res = asyncio.run(Trekk(settings).run_scrape())
        print(json.dumps(res, indent=1, default=str))
        return 0 if res.get("status") == "ok" else 1
    if a.cmd == "check-alerts":
        from . import alerts
        T = Trekk(settings)
        print(json.dumps(alerts.check_all(T.svc, T.db, T.notifier, settings, T.today()), indent=1))


if __name__ == "__main__":
    sys.exit(main())
