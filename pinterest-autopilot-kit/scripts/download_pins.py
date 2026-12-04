#!/usr/bin/env python3
"""
Parallel Original-Resolution Pinterest Pin Downloader (Zero Dependencies).

Supports:
  - Short links (https://pin.it/...)
  - Full pin URLs (https://www.pinterest.com/pin/123456789/)
  - Raw pasted text / WhatsApp chat dumps via --input-file or stdin
  - Automatic detection of client-rendered /multi-pin-share/ collections
  - Full original resolution fetching (/originals/... with .jpg/.png fallback -> og:image)
"""

import argparse
import html as html_lib
import json
import os
import re
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

URL_PATTERN = re.compile(
    r"https?://(?:pin\.it/[A-Za-z0-9]+|(?:www\.)?pinterest\.[a-z.]+/(?:pin/\d+|multi-pin-share/\d+)[^\s\"'<>]*)",
    re.IGNORECASE,
)


def extract_urls(raw_text: str) -> list[str]:
    seen = set()
    urls = []
    for match in URL_PATTERN.findall(raw_text):
        cleaned = match.rstrip(".,);]>\"'")
        if cleaned not in seen:
            seen.add(cleaned)
            urls.append(cleaned)
    return urls


def get_meta(page_html: str, prop: str) -> str | None:
    m = re.search(
        rf'<meta[^>]+(?:property|name)=["\']{re.escape(prop)}["\'][^>]+content=["\']([^"\']+)["\']',
        page_html,
        re.I,
    )
    if not m:
        m = re.search(
            rf'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\']{re.escape(prop)}["\']',
            page_html,
            re.I,
        )
    return html_lib.unescape(m.group(1)) if m else None


def sanitize_filename(text: str | None, max_len: int = 45) -> str:
    if not text:
        return "pin"
    text = text.split("|")[0].strip()
    text = re.sub(r'[\\/:*?"<>|#\n\r\t]+', "", text)
    text = re.sub(r"\s+", "_", text).strip("_")
    return text[:max_len] if text else "pin"


def download_bytes(url: str, timeout: int = 25) -> tuple[bytes, str]:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read(), resp.headers.get("Content-Type", "")


def process_url(idx: int, url: str, out_dir: Path) -> dict:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=20) as resp:
        final_url = resp.geturl()
        page_html = resp.read().decode("utf-8", errors="ignore")

    # Detect multi-pin-share collections (client-rendered by Pinterest JS)
    if "/multi-pin-share/" in final_url:
        title_m = re.search(r"<title>(.*?)</title>", page_html, re.S | re.I)
        title = html_lib.unescape(title_m.group(1)).strip() if title_m else "Multi-Pin Share"
        return {
            "index": idx,
            "status": "multi_pin_share",
            "input_url": url,
            "final_url": final_url,
            "title": title,
            "action_required": (
                "Client-rendered multi-pin-share collection. Open final_url in browser, "
                "extract all a[href*='/pin/'] links, and re-run download_pins.py with those pin URLs."
            ),
        }

    m_id = re.search(r"/pin/(\d+)", final_url)
    pin_id = m_id.group(1) if m_id else re.sub(r"\W+", "", url.rstrip("/").split("/")[-1])
    og_img = get_meta(page_html, "og:image")
    og_title = get_meta(page_html, "og:title")

    candidates: list[str] = []
    if og_img:
        m_hash = re.search(
            r"/([0-9a-f]{2}/[0-9a-f]{2}/[0-9a-f]{2}/[0-9a-f]+)(\.[a-zA-Z0-9]+)",
            og_img,
        )
        if m_hash:
            base_hash, orig_ext = m_hash.group(1), m_hash.group(2)
            candidates.append(f"https://i.pinimg.com/originals/{base_hash}{orig_ext}")
            if orig_ext.lower() == ".jpg":
                candidates.append(f"https://i.pinimg.com/originals/{base_hash}.png")
        candidates.append(og_img)

    data = None
    used_url = None
    content_type = ""
    for cand in candidates:
        try:
            data, content_type = download_bytes(cand)
            if len(data) > 500:
                used_url = cand
                break
        except (urllib.error.HTTPError, urllib.error.URLError):
            continue

    if not data or not used_url:
        return {
            "index": idx,
            "status": "error",
            "input_url": url,
            "final_url": final_url,
            "error": "No downloadable image URL found (may be video-only or login-gated).",
        }

    ext = Path(used_url.split("?")[0]).suffix.lower()
    if ext not in {".jpg", ".jpeg", ".png", ".webp", ".gif"}:
        if "png" in content_type:
            ext = ".png"
        elif "webp" in content_type:
            ext = ".webp"
        else:
            ext = ".jpg"

    title_slug = sanitize_filename(og_title)
    filename = f"{idx:02d}_{pin_id}_{title_slug}{ext}"
    out_path = out_dir / filename
    out_path.write_bytes(data)

    return {
        "index": idx,
        "status": "ok",
        "input_url": url,
        "final_url": final_url,
        "pin_id": pin_id,
        "title": og_title or "",
        "file": str(out_path.resolve()),
        "filename": filename,
        "bytes": len(data),
        "source_image_url": used_url,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Download Pinterest pins in original resolution.")
    parser.add_argument("--urls", nargs="*", default=[], help="One or more pin.it or pinterest.com URLs.")
    parser.add_argument("--input-file", type=Path, help="Text file (e.g. raw chat paste) containing URLs.")
    parser.add_argument("--out-dir", type=Path, required=True, help="Directory to save downloaded images.")
    parser.add_argument("--workers", type=int, default=8, help="Parallel download threads (default: 8).")
    parser.add_argument("--report", type=Path, help="Optional JSON report path (default: <out-dir>/download_report.json).")
    args = parser.parse_args()

    raw_chunks = list(args.urls)
    if args.input_file:
        raw_chunks.append(args.input_file.read_text(encoding="utf-8", errors="ignore"))
    if not raw_chunks and not sys.stdin.isatty():
        raw_chunks.append(sys.stdin.read())

    urls = extract_urls("\n".join(raw_chunks))
    if not urls:
        print("ERROR: No pin.it or pinterest.com URLs found in input.", file=sys.stderr)
        return 1

    args.out_dir.mkdir(parents=True, exist_ok=True)
    results = []
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        future_map = {
            pool.submit(process_url, idx, url, args.out_dir): (idx, url)
            for idx, url in enumerate(urls, 1)
        }
        for fut in as_completed(future_map):
            idx, url = future_map[fut]
            try:
                res = fut.result()
            except Exception as exc:
                res = {"index": idx, "status": "error", "input_url": url, "error": str(exc)}
            results.append(res)
            if res["status"] == "ok":
                print(f"OK   [{idx:02d}] {res['filename']} ({res['bytes']:,} bytes)")
            elif res["status"] == "multi_pin_share":
                print(f"COLL [{idx:02d}] MULTI-PIN-SHARE: {res['title']} -> {res['final_url']}")
            else:
                print(f"ERR  [{idx:02d}] {url}: {res.get('error')}")

    results.sort(key=lambda r: r["index"])
    report_path = args.report or (args.out_dir / "download_report.json")
    report_path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")

    ok_count = sum(1 for r in results if r["status"] == "ok")
    coll_count = sum(1 for r in results if r["status"] == "multi_pin_share")
    err_count = sum(1 for r in results if r["status"] == "error")
    print(f"\nSummary: {ok_count} downloaded, {coll_count} multi-pin-share collections, {err_count} errors.")
    print(f"Report written to: {report_path.resolve()}")
    return 0 if (ok_count > 0 or coll_count > 0) and err_count == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
