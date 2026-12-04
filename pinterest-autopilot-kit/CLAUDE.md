# Pinterest Autopilot Kit — Claude Code Entry Point

Read and strictly follow `AGENTS.md` and `.agents/skills/pinterest-autopilot/SKILL.md` from start to finish whenever the user asks to download, caption, SEO-optimize, or publish Pinterest pins.

Quick command sequence:
1. Download: `python scripts/download_pins.py --input-file links.txt --out-dir ./pins/run_01`
2. Inspect every image visually + write JSON manifest(s) per `.agents/skills/harambe-studio-pin-writer/SKILL.md` and `config/brand_config.json`
3. Validate: `python scripts/validate_manifest.py ./pins/*_copy.json [--season christmas_new_year]`
4. Chunk & stage (<=10/batch): `python scripts/prepare_batches.py ./pins/*_copy.json --out-dir ./pins/_batches --batch-size 10`
5. Publish live via browser automation following `.agents/skills/jev-ultrafast-pinterest/SKILL.md` and `scripts/pinterest_batch_publisher.js`.
