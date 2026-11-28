"""Screenshots of the site for the thesis: desktop light and dark, phone.

python tools/screenshots.py --base http://127.0.0.1:8001 --out docs/thesis/screenshots \\
    --page results=/r/volgograd/moskva/2026-12-05/ --page trip=/trip/410/
Admin pages need a logged-in session: --session <sessionid> --admin-url admin/
"""

import argparse
from pathlib import Path

from playwright.sync_api import Error, sync_playwright

PAGES = {
    "home": "/",
    "analytics": "/analytics/",
    "about": "/about/",
    "calendar": "/r/volgograd/moskva/",
}
ADMIN_PAGES = {
    "admin-dashboard": "",
    "admin-jobs": "sync/syncjob/",
    "admin-tasks": "sync/synctask/",
    "admin-routes": "catalog/route/",
}
DESKTOP = {"viewport": {"width": 1440, "height": 900}, "device_scale_factor": 1}
PHONE = {
    "viewport": {"width": 390, "height": 844},
    "device_scale_factor": 2,
    "is_mobile": True,
    "has_touch": True,
}


def launch(pw):
    # bundled Chromium does not start on some Windows builds (D-21)
    for channel in (None, "chrome", "msedge"):
        try:
            return pw.chromium.launch(channel=channel)
        except Error:
            continue
    raise SystemExit("no browser available")


def shoot(browser, base, pages, out, name_suffix, cookies=(), **context):
    ctx = browser.new_context(base_url=base, locale="ru-RU", **context)
    if cookies:
        ctx.add_cookies(list(cookies))
    page = ctx.new_page()
    for name, path in pages.items():
        page.goto(path, wait_until="networkidle")
        page.wait_for_timeout(800)  # chart animation
        target = out / f"{name}{name_suffix}.png"
        page.screenshot(path=str(target), full_page=True)
        print("saved", target)
    ctx.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True)
    parser.add_argument("--out", default="docs/thesis/screenshots")
    parser.add_argument("--page", action="append", default=[], help="name=/path/")
    parser.add_argument("--session", help="sessionid cookie for the admin")
    parser.add_argument("--admin-url", default="admin/")
    parser.add_argument("--admin-only", action="store_true")
    args = parser.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    pages = dict(PAGES, **dict(p.split("=", 1) for p in args.page))

    with sync_playwright() as pw:
        browser = launch(pw)
        if not args.admin_only:
            shoot(browser, args.base, pages, out, "", color_scheme="light", **DESKTOP)
            shoot(browser, args.base, pages, out, "-dark", color_scheme="dark", **DESKTOP)
            shoot(browser, args.base, pages, out, "-phone", color_scheme="light", **PHONE)
        if args.session:
            host = args.base.split("//", 1)[1].split(":")[0]
            cookie = {"name": "sessionid", "value": args.session, "domain": host, "path": "/"}
            admin = {k: f"/{args.admin_url}{v}" for k, v in ADMIN_PAGES.items()}
            shoot(browser, args.base, admin, out, "", [cookie], color_scheme="light", **DESKTOP)
            shoot(browser, args.base, admin, out, "-dark", [cookie], color_scheme="dark", **DESKTOP)
        browser.close()


if __name__ == "__main__":
    main()
