#!/usr/bin/env python3
"""
Standalone Chromium Playwright Runner for Pinterest Autopilot Kit.

Subcommands:
  extract-share <url>   Open a /multi-pin-share/ URL, scroll, and extract all /pin/<id>/ URLs.
  login                 Open headed Chromium so the user can log into Pinterest once and save
                        session state to config/pinterest_state.json.
  publish <batch_json>  Load config/pinterest_state.json, open Pinterest Pin Creation Tool,
                        upload <=10 images in one set_input_files([...]) call, fill fields,
                        and publish each pin.
"""

import argparse
import json
import re
import sys
from pathlib import Path

KIT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_STATE_PATH = KIT_ROOT / "config" / "pinterest_state.json"
PIN_CREATION_URL = "https://www.pinterest.com/pin-creation-tool/"
PIN_ID_RE = re.compile(r"/pin/(\d+)/?")
SELECT_ALL_KEY = "Meta+A" if sys.platform == "darwin" else "Control+A"


def _require_playwright():
    try:
        from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError
        return sync_playwright, PlaywrightTimeoutError
    except ImportError as exc:
        raise SystemExit(
            "ERROR: playwright is not installed. Run:\n"
            "  pip install -r requirements.txt\n"
            "  playwright install chromium"
        ) from exc


def cmd_extract_share(args: argparse.Namespace) -> int:
    sync_playwright, _ = _require_playwright()
    url = args.url
    found_urls: list[str] = []
    seen_ids: set[str] = set()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not args.headed)
        try:
            context_kwargs = {}
            state_path = Path(args.state)
            if state_path.exists():
                context_kwargs["storage_state"] = str(state_path)
            context = browser.new_context(viewport={"width": 1440, "height": 900}, **context_kwargs)
            page = context.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(2000)

            stagnant_rounds = 0
            for _ in range(args.max_scrolls):
                hrefs = page.eval_on_selector_all(
                    'a[href*="/pin/"]',
                    "els => els.map(e => e.getAttribute('href'))",
                )
                added = 0
                for href in hrefs:
                    if not href:
                        continue
                    m = PIN_ID_RE.search(href)
                    if m:
                        pin_id = m.group(1)
                        if pin_id not in seen_ids:
                            seen_ids.add(pin_id)
                            found_urls.append(f"https://www.pinterest.com/pin/{pin_id}/")
                            added += 1

                if added == 0:
                    stagnant_rounds += 1
                    if stagnant_rounds >= 3:
                        break
                else:
                    stagnant_rounds = 0

                page.evaluate("window.scrollBy(0, document.body.scrollHeight)")
                page.wait_for_timeout(1200)
        finally:
            browser.close()

    if args.json:
        print(json.dumps(found_urls, indent=2))
    else:
        for u in found_urls:
            print(u)
    return 0


def cmd_login(args: argparse.Namespace) -> int:
    sync_playwright, _ = _require_playwright()
    state_path = Path(args.state)
    state_path.parent.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        try:
            context = browser.new_context(viewport={"width": 1440, "height": 900})
            page = context.new_page()
            page.goto("https://www.pinterest.com/login/", wait_until="domcontentloaded", timeout=30000)
            print("Browser opened. Please log into Pinterest in the Chromium window.")
            input("Press Enter here once you are logged in and see your Pinterest home/feed...")
            context.storage_state(path=str(state_path))
        finally:
            browser.close()

    print(f"Saved Pinterest session state to: {state_path}")
    return 0


def resolve_batch_images(batch: list[dict], batch_json_path: Path) -> list[str]:
    uploads_dir = batch_json_path.parent / "uploads"
    resolved: list[str] = []
    for pin in batch:
        candidates = []
        if pin.get("staged_filename"):
            candidates.append(uploads_dir / pin["staged_filename"])
        if pin.get("source_file"):
            candidates.append(Path(pin["source_file"]))
        if pin.get("file"):
            candidates.append(Path(pin["file"]))
            candidates.append(batch_json_path.parent / pin["file"])

        found = next((str(c.resolve()) for c in candidates if c.exists()), None)
        if not found:
            raise FileNotFoundError(f"Could not locate image for pin: {pin.get('title', '<untitled>')}")
        resolved.append(found)
    return resolved


def fill_and_publish_pin(page, pin: dict, idx: int, total: int, dry_run: bool, timeout_err_cls) -> None:
    # In dry-run mode, previous drafts remain in the sidebar, so select the idx-th draft explicitly.
    if dry_run and idx > 1:
        draft_items = page.locator('[data-test-id="storyboard-draft-item"], [data-test-id^="storyboard-item"]')
        if draft_items.count() >= idx:
            draft_items.nth(idx - 1).click()
            page.wait_for_timeout(400)

    # 1. Title
    title_input = page.locator('#storyboard-selector-title, input[placeholder*="Add a title" i]').first
    title_input.wait_for(state="visible", timeout=15000)
    title_input.click()
    title_input.fill(pin["title"])

    # 2. Description (Draft.js contenteditable safe)
    desc_editor = page.locator(
        '[data-test-id="editor-with-mentions"] [contenteditable="true"], '
        '[aria-label*="detailed description" i], '
        'textarea[placeholder*="description" i]'
    ).first
    desc_editor.wait_for(state="visible", timeout=10000)
    desc_editor.click()
    page.keyboard.press(SELECT_ALL_KEY)
    page.keyboard.press("Backspace")
    page.keyboard.insert_text(pin["description"])

    # 3. Destination Link
    if pin.get("link"):
        link_input = page.locator('#WebsiteField, input[placeholder*="Add a link" i]').first
        if link_input.is_visible():
            link_input.fill(pin["link"])

    # 4. Alt Text
    if pin.get("alt_text"):
        alt_input = page.locator(
            '#AltTextField, input[placeholder*="alt text" i], textarea[placeholder*="alt text" i]'
        ).first
        if not alt_input.is_visible():
            more_btn = page.get_by_role("button", name=re.compile(r"More options|Add alt text", re.I)).first
            if more_btn.is_visible():
                more_btn.click()
                page.wait_for_timeout(300)
        if alt_input.is_visible():
            alt_input.fill(pin["alt_text"])

    # 5. Board (safe against quotes in board names)
    if pin.get("board"):
        board_name = pin["board"]
        board_picker = page.locator(
            '[data-test-id="board-dropdown-select-button"], button:has-text("Choose a board")'
        ).first
        board_picker.click()
        board_search = page.locator('#pickerSearchField, input[placeholder*="Search" i]').first
        try:
            board_search.wait_for(state="visible", timeout=3000)
            board_search.fill(board_name)
            page.wait_for_timeout(500)
        except timeout_err_cls:
            pass

        board_option = page.get_by_role("button", name=board_name, exact=False).first
        try:
            board_option.wait_for(state="visible", timeout=5000)
            board_option.click()
        except timeout_err_cls as exc:
            raise RuntimeError(f"Board '{board_name}' not found in board picker.") from exc
        page.wait_for_timeout(300)

    # 6. Publish
    if dry_run:
        print(f"[dry-run] Filled pin {idx}/{total}: {pin['title']}")
        return

    draft_items = page.locator('[data-test-id="storyboard-draft-item"], [data-test-id^="storyboard-item"]')
    before_count = draft_items.count()

    publish_btn = page.locator('[data-test-id="storyboard-creation-nav-done"], button:has-text("Publish")').first
    publish_btn.click()

    # Wait for draft count to decrement or publish toast to appear (up to 15s)
    if before_count > 1:
        try:
            page.wait_for_function(
                f"() => document.querySelectorAll('[data-test-id=\"storyboard-draft-item\"], [data-test-id^=\"storyboard-item\"]').length < {before_count}",
                timeout=15000,
            )
        except timeout_err_cls:
            page.wait_for_timeout(2500)
    else:
        page.wait_for_timeout(2500)

    print(f"Published ({idx}/{total}): {pin['title']}")


def cmd_publish(args: argparse.Namespace) -> int:
    sync_playwright, PlaywrightTimeoutError = _require_playwright()
    state_path = Path(args.state)
    if not state_path.exists():
        print(
            f"ERROR: Session state not found at {state_path}. Run `python scripts/playwright_runner.py login` first.",
            file=sys.stderr,
        )
        return 1

    batch_path = Path(args.batch_json).resolve()
    batch = json.loads(batch_path.read_text(encoding="utf-8"))
    if not isinstance(batch, list) or not batch:
        print("ERROR: batch_json must be a non-empty JSON array.", file=sys.stderr)
        return 1
    if len(batch) > 10:
        print(
            f"ERROR: Batch has {len(batch)} pins; Pinterest caps uploads at 10. Use prepare_batches.py first.",
            file=sys.stderr,
        )
        return 1

    image_paths = resolve_batch_images(batch, batch_path)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not args.headed)
        try:
            context = browser.new_context(
                storage_state=str(state_path),
                viewport={"width": 1440, "height": 900},
            )
            page = context.new_page()
            page.goto(PIN_CREATION_URL, wait_until="domcontentloaded", timeout=30000)

            if "/login" in page.url:
                raise RuntimeError(
                    "Pinterest session expired (redirected to /login). Re-run `python scripts/playwright_runner.py login`."
                )

            file_input = page.locator('input[type="file"][data-test-id="storyboard-upload-input"], input[type="file"]').first
            file_input.wait_for(state="attached", timeout=15000)
            file_input.set_input_files(image_paths)

            # Wait for first draft title input to become visible
            page.locator('#storyboard-selector-title, input[placeholder*="Add a title" i]').first.wait_for(
                state="visible", timeout=25000
            )

            total = len(batch)
            for idx, pin in enumerate(batch, 1):
                print(f"[{idx}/{total}] Processing: {pin['title']}")
                fill_and_publish_pin(page, pin, idx, total, dry_run=args.dry_run, timeout_err_cls=PlaywrightTimeoutError)
        finally:
            browser.close()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Standalone Chromium Playwright runner for Pinterest Autopilot Kit.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_ext = sub.add_parser("extract-share", help="Extract /pin/<id>/ URLs from a /multi-pin-share/ URL.")
    p_ext.add_argument("url", help="Pinterest /multi-pin-share/ URL.")
    p_ext.add_argument("--headed", action="store_true", help="Run Chromium headed.")
    p_ext.add_argument("--json", action="store_true", help="Output JSON array instead of one URL per line.")
    p_ext.add_argument("--max-scrolls", type=int, default=30, help="Max scroll iterations.")
    p_ext.add_argument("--state", default=str(DEFAULT_STATE_PATH), help="Optional storage_state JSON path.")
    p_ext.set_defaults(func=cmd_extract_share)

    p_login = sub.add_parser("login", help="Log into Pinterest in headed Chromium and save session state.")
    p_login.add_argument("--state", default=str(DEFAULT_STATE_PATH), help="Path to save storage_state JSON.")
    p_login.set_defaults(func=cmd_login)

    p_pub = sub.add_parser("publish", help="Upload and publish a <=10-pin batch.json via Pin Creation Tool.")
    p_pub.add_argument("batch_json", help="Path to batch.json (from prepare_batches.py).")
    p_pub.add_argument("--state", default=str(DEFAULT_STATE_PATH), help="Path to storage_state JSON.")
    p_pub.add_argument("--headed", action="store_true", help="Run Chromium headed.")
    p_pub.add_argument("--dry-run", action="store_true", help="Fill fields without clicking Publish.")
    p_pub.set_defaults(func=cmd_publish)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
