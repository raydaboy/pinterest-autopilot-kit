#!/usr/bin/env python3
"""
Pinterest 10-Pin Batch Chunker & Staging Utility (Zero Dependencies).

Solves two real-world browser automation failure modes:
  1. Pinterest Pin Creation Tool caps batch uploads at 10 drafts per upload.
     This script automatically splits N pins into <=10-pin batches.
  2. Context compaction can truncate long prompts sent to browser subagents.
     This script generates compact, self-contained per-batch JSON + Markdown
     prompts AND stages the exact batch images (preventing filename collisions).
"""

import argparse
import json
import shutil
import sys
from pathlib import Path

KIT_ROOT = Path(__file__).resolve().parent.parent


def resolve_image(raw_path: str, manifest_dir: Path) -> Path:
    p = Path(raw_path)
    if p.is_absolute() and p.exists():
        return p
    for base in (manifest_dir, KIT_ROOT, Path.cwd()):
        cand = base / raw_path
        if cand.exists():
            return cand.resolve()
    raise FileNotFoundError(f"Image not found: {raw_path}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Chunk validated manifests into <=10-pin Pinterest batches.")
    parser.add_argument("manifests", nargs="+", type=Path, help="Validated *_copy.json manifest paths.")
    parser.add_argument("--out-dir", type=Path, required=True, help="Output folder for batch_01/, batch_02/, ...")
    parser.add_argument("--batch-size", type=int, default=10, help="Max pins per batch (Pinterest cap: 10).")
    parser.add_argument(
        "--stage-batch",
        type=int,
        default=None,
        help="Optional 1-based batch number whose images should ALSO be copied into --upload-dir right now.",
    )
    parser.add_argument(
        "--upload-dir",
        type=Path,
        default=None,
        help="Target browser_sandbox/uploads directory to populate when --stage-batch is set.",
    )
    args = parser.parse_args()

    if args.batch_size < 1 or args.batch_size > 10:
        print("ERROR: --batch-size must be between 1 and 10 (Pinterest caps batch uploads at 10).", file=sys.stderr)
        return 1

    all_pins: list[dict] = []
    used_names: set[str] = set()

    for m_idx, mf in enumerate(args.manifests, 1):
        items = json.loads(mf.read_text(encoding="utf-8"))
        for p_idx, item in enumerate(items, 1):
            src_path = resolve_image(item["file"], mf.parent)
            staged_name = src_path.name
            if staged_name in used_names:
                staged_name = f"m{m_idx:02d}_{p_idx:02d}_{src_path.name}"
            used_names.add(staged_name)
            all_pins.append(
                {
                    "global_index": len(all_pins) + 1,
                    "source_manifest": mf.name,
                    "source_file": str(src_path),
                    "staged_filename": staged_name,
                    "title": item["title"].strip(),
                    "description": item["description"].strip(),
                    "alt_text": item["alt_text"].strip(),
                    "board": item["board"].strip(),
                    "link": item["link"].strip(),
                }
            )

    args.out_dir.mkdir(parents=True, exist_ok=True)
    batches = [all_pins[i : i + args.batch_size] for i in range(0, len(all_pins), args.batch_size)]

    summary = []
    for b_num, batch in enumerate(batches, 1):
        b_dir = args.out_dir / f"batch_{b_num:02d}"
        b_uploads = b_dir / "uploads"
        b_uploads.mkdir(parents=True, exist_ok=True)

        filenames = []
        for pin in batch:
            dst = b_uploads / pin["staged_filename"]
            shutil.copy2(pin["source_file"], dst)
            filenames.append(pin["staged_filename"])

        (b_dir / "batch.json").write_text(json.dumps(batch, indent=2, ensure_ascii=False), encoding="utf-8")

        lines = [
            f"# Pinterest Batch {b_num:02d} ({len(batch)} pins)",
            "",
            "1. Open `https://www.pinterest.com/pin-creation-tool/`.",
            "2. Call `setInputFiles` ONCE with all bare filenames below (single upload prompt for the entire batch):",
            "",
            "```json",
            json.dumps(filenames, ensure_ascii=False),
            "```",
            "",
            "3. Wait for all drafts to appear in the left sidebar, then fill Title, Description, Link, Alt text, select Board, and click Publish using jev-ultrafast atomic script steps:",
            "",
        ]
        for local_i, pin in enumerate(batch, 1):
            lines.extend(
                [
                    f"### Pin {local_i}/{len(batch)} (`{pin['staged_filename']}`)",
                    f"- **Title:** {pin['title']}",
                    f"- **Board:** {pin['board']}",
                    f"- **Link:** {pin['link']}",
                    f"- **Alt text:** {pin['alt_text']}",
                    "- **Description:**",
                    pin["description"],
                    "",
                ]
            )

        prompt_path = b_dir / "browser_prompt.md"
        prompt_path.write_text("\n".join(lines), encoding="utf-8")

        if args.stage_batch == b_num and args.upload_dir:
            args.upload_dir.mkdir(parents=True, exist_ok=True)
            for existing in args.upload_dir.iterdir():
                if existing.is_file():
                    existing.unlink()
            for pin in batch:
                shutil.copy2(pin["source_file"], args.upload_dir / pin["staged_filename"])

        summary.append(
            {
                "batch": b_num,
                "count": len(batch),
                "batch_json": str((b_dir / "batch.json").resolve()),
                "browser_prompt": str(prompt_path.resolve()),
                "uploads_dir": str(b_uploads.resolve()),
                "filenames": filenames,
            }
        )
        print(f"Prepared batch_{b_num:02d}: {len(batch)} pins -> {b_dir.resolve()}")

    (args.out_dir / "batches_index.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    if args.stage_batch and args.upload_dir:
        print(f"Staged batch_{args.stage_batch:02d} into {args.upload_dir.resolve()}")
    print(f"\nTotal: {len(all_pins)} pins split into {len(batches)} batch(es) (max {args.batch_size}/batch).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
