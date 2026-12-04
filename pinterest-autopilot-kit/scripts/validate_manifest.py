#!/usr/bin/env python3
"""
Strict QA Gatekeeper for Pinterest Copy Manifests (Zero Dependencies).

Validates every pin record against config/brand_config.json before any browser
upload begins, catching broken file paths, Pinterest character limit violations,
missing Gumroad CTAs, bad boards, or missing seasonal SEO terms.
"""

import argparse
import json
import re
import sys
from pathlib import Path

KIT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = KIT_ROOT / "config" / "brand_config.json"
VALID_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
BANNED_TITLES = {"art. com", "untitled", "pin", "image", "photo"}


def resolve_image_path(raw_path: str, manifest_dir: Path) -> Path:
    p = Path(raw_path)
    if p.is_absolute() and p.exists():
        return p
    for base in (manifest_dir, KIT_ROOT, Path.cwd()):
        cand = base / raw_path
        if cand.exists():
            return cand.resolve()
    return p


def validate_manifest(manifest_path: Path, config: dict, season: str | None) -> tuple[list[str], list[str], int]:
    errors: list[str] = []
    warnings: list[str] = []

    try:
        items = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return [f"{manifest_path}: invalid JSON ({exc})"], [], 0

    if not isinstance(items, list) or not items:
        return [f"{manifest_path}: manifest must be a non-empty JSON array"], [], 0

    limits = config["pinterest_limits"]
    known_boards = set(config.get("boards", []))
    default_domain = re.sub(r"^https?://", "", config.get("default_link", "")).strip("/").lower()
    season_cfg = config.get("seasonal_seo_presets", {}).get(season) if season else None

    for i, item in enumerate(items, 1):
        prefix = f"{manifest_path.name} [Pin #{i}]"
        if not isinstance(item, dict):
            errors.append(f"{prefix}: entry is not a JSON object")
            continue

        for req_key in ("file", "title", "description", "alt_text", "board", "link"):
            if not str(item.get(req_key, "")).strip():
                errors.append(f"{prefix}: missing required field '{req_key}'")

        # 1. File check
        raw_file = str(item.get("file", "")).strip()
        if raw_file:
            img_path = resolve_image_path(raw_file, manifest_path.parent)
            if not img_path.exists():
                errors.append(f"{prefix}: image file not found -> {raw_file}")
            elif img_path.suffix.lower() not in VALID_EXTS:
                errors.append(f"{prefix}: unsupported extension '{img_path.suffix}' (allowed: {sorted(VALID_EXTS)})")
            elif img_path.stat().st_size < 1024:
                errors.append(f"{prefix}: image file suspiciously small ({img_path.stat().st_size} bytes)")

        # 2. Title check
        title = str(item.get("title", "")).strip()
        if title:
            if len(title) > limits["max_title_chars"]:
                errors.append(f"{prefix}: title is {len(title)} chars (max {limits['max_title_chars']})")
            if title.lower() in BANNED_TITLES:
                errors.append(f"{prefix}: placeholder/generic title '{title}'")

        # 3. Description, CTA & Hashtags check
        desc = str(item.get("description", "")).strip()
        if desc:
            if len(desc) > limits["max_description_chars"]:
                errors.append(f"{prefix}: description is {len(desc)} chars (max {limits['max_description_chars']})")
            if default_domain and default_domain not in desc.lower():
                warnings.append(f"{prefix}: description does not mention CTA domain '{default_domain}'")
            tags = re.findall(r"#[A-Za-z0-9_]+", desc)
            if len(tags) < limits["min_hashtags"]:
                errors.append(f"{prefix}: only {len(tags)} hashtags (min {limits['min_hashtags']})")
            elif len(tags) > limits["max_hashtags"]:
                warnings.append(f"{prefix}: {len(tags)} hashtags exceeds recommended max ({limits['max_hashtags']})")

        # 4. Alt text check
        alt = str(item.get("alt_text", "")).strip()
        if alt:
            if len(alt) < 20:
                warnings.append(f"{prefix}: alt_text is very short ({len(alt)} chars)")
            if len(alt) > limits["max_alt_text_chars"]:
                errors.append(f"{prefix}: alt_text is {len(alt)} chars (max {limits['max_alt_text_chars']})")

        # 5. Board check
        board = str(item.get("board", "")).strip()
        if board and known_boards and board not in known_boards:
            warnings.append(f"{prefix}: board '{board}' not in brand_config.json boards {sorted(known_boards)}")

        # 6. Link check
        link = str(item.get("link", "")).strip()
        if link and not re.match(r"^https?://", link, re.I):
            errors.append(f"{prefix}: link must start with http:// or https:// -> {link}")

        # 7. Seasonal SEO check (if requested)
        if season_cfg and (season_cfg.get("keywords") or season_cfg.get("hashtags")):
            haystack = f"{title}\n{desc}".lower()
            seasonal_terms = [t.lower() for t in season_cfg.get("keywords", []) + season_cfg.get("hashtags", [])]
            if not any(term in haystack for term in seasonal_terms):
                errors.append(
                    f"{prefix}: missing seasonal SEO for '{season}'. "
                    f"Include at least one keyword/hashtag from brand_config.json."
                )

    return errors, warnings, len(items)


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Pinterest copy manifest JSON files.")
    parser.add_argument("manifests", nargs="+", type=Path, help="One or more *_copy.json manifest paths.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="Path to brand_config.json.")
    parser.add_argument(
        "--season",
        type=str,
        default=None,
        help="Optional seasonal preset key from brand_config.json (e.g., christmas_new_year).",
    )
    args = parser.parse_args()

    config = json.loads(args.config.read_text(encoding="utf-8"))
    all_errors: list[str] = []
    all_warnings: list[str] = []
    total_pins = 0

    for mf in args.manifests:
        errs, warns, count = validate_manifest(mf, config, args.season)
        all_errors.extend(errs)
        all_warnings.extend(warns)
        total_pins += count

    for w in all_warnings:
        print(f"WARN: {w}")
    for e in all_errors:
        print(f"FAIL: {e}")

    if all_errors:
        print(f"\nVALIDATION FAILED: {len(all_errors)} error(s), {len(all_warnings)} warning(s) across {total_pins} pins.")
        return 1

    print(f"VALIDATION PASSED: {total_pins} pins valid ({len(all_warnings)} warning(s)).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
