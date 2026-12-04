# Pinterest Autopilot Kit — Agent Instructions (`AGENTS.md`)

**STOP AND READ THIS FIRST.** You are operating inside a portable, self-contained **Pinterest Autopilot** workspace designed to reproduce studio-grade Pinterest downloading, visual copywriting, seasonal SEO optimization, automated QA, and ultra-fast batch publishing on any AI agent platform.

## Your Mandatory Playbook (Follow Step-by-Step Like a Checklist)

1. **Read the Master Runbook FIRST:**
   - `.agents/skills/pinterest-autopilot/SKILL.md`
2. **Read the Brand Config & Example:**
   - `config/brand_config.json` (boards, CTAs, pillars, seasonal SEO presets)
   - `examples/sample_manifest.json` (target voice & JSON format)
3. **Load Companion Skills as You Reach Each Phase:**
   - **Copywriting & Seasonal SEO:** `.agents/skills/harambe-studio-pin-writer/SKILL.md`
   - **Browser Publishing (Jev-Ultrafast):** `.agents/skills/jev-ultrafast-pinterest/SKILL.md`

## Non-Negotiable Guardrails (Learned From Production)

1. **Never download pins via slow browser clicks** — always use `scripts/download_pins.py` (parallel original-resolution downloader). Only use a browser to extract `/pin/<id>/` URLs from client-rendered `/multi-pin-share/` pages.
2. **Never write copy from filenames** — visually inspect every image first.
3. **Never publish without passing QA** — run `scripts/validate_manifest.py <manifests> [--season <preset>]` and require exit code `0`.
4. **Never batch-upload more than 10 images at once** — Pinterest silently drops files #11+. Always run `scripts/prepare_batches.py --batch-size 10` first!
5. **Never upload 1 file per turn** — use ONE `setInputFiles([...])` call per <=10-pin batch so the user approves at most 1 upload prompt per batch.
6. **Use Jev-Ultrafast atomic browser scripts** (`scripts/pinterest_batch_publisher.js` + `scripts/jev_snapshot.js`) — fill Title, Description (via `keyboard.insertText` for Draft.js), Link, Alt Text, Board, and Publish in one atomic script without intermediate screenshots.
7. **Swarm / Multi-Agent rule:** Parallelize **copywriting** across worker agents (1 worker per 6–10 pins), but run **browser publishing** from the main agent / coordinator that actually holds browser tools.
