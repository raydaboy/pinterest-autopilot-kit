# Pinterest Autopilot Kit (Portable Multi-Agent Edition)

A self-contained, zero-dependency workflow kit that turns **any AI coding/browser agent** (Antigravity, Claude Code, Cursor, Codex, OpenClaw, Windsurf, Gemini CLI, etc.) into a studio-grade Pinterest acquisition, copywriting, seasonal SEO, QA, and **jev-ultrafast** batch-publishing pipeline.

---

## Folder Map

```text
pinterest-autopilot-kit/
├── AGENTS.md                                # Auto-loaded by Codex, Antigravity, OpenClaw
├── CLAUDE.md                                # Auto-loaded by Claude Code
├── GEMINI.md                                # Auto-loaded by Gemini CLI / Antigravity
├── .cursorrules                             # Auto-loaded by Cursor
├── config/
│   ├── brand_config.json                    # Edit here to change brand, boards, CTAs, or seasonal SEO
│   └── copy_manifest.schema.json            # Strict JSON schema for copy manifests
├── .agents/skills/
│   ├── pinterest-autopilot/SKILL.md         # Master 6-step runbook (/pinterest-autopilot)
│   ├── harambe-studio-pin-writer/SKILL.md   # Visual inspection, voice, CTA & seasonal SEO rules
│   └── jev-ultrafast-pinterest/SKILL.md     # <=10-file batch upload + atomic browser publishing rules
├── scripts/
│   ├── download_pins.py                     # Parallel original-res pin downloader + multi-pin-share detector
│   ├── validate_manifest.py                 # Automated QA gatekeeper (chars, files, CTA, tags, seasonal SEO)
│   ├── prepare_batches.py                   # <=10-pin batch chunker, collision-safe stager & prompt generator
│   ├── jev_snapshot.js                      # window.__jevFast zero-screenshot DOM snapshot engine
│   └── pinterest_batch_publisher.js         # Reference Playwright / webview_browser atomic publisher
└── examples/
    └── sample_manifest.json                 # Golden 2-pin reference showing target voice & SEO
```

---

## Quick Start

### In Antigravity (Slash Command)
Just type in any conversation:
```text
/pinterest-autopilot <paste pin.it links OR local folder path> --season christmas_new_year
```
Or combine with `/swarm` for large multi-collection batches:
```text
/pinterest-autopilot /swarm post ./pins/collection_1 and ./pins/collection_2 with Christmas & New Year SEO
```

### Migrating to ANY Other AI Agent
1. Copy or zip this entire `pinterest-autopilot-kit/` folder onto the target machine/workspace.
2. Open the folder in Claude Code, Cursor, Codex, OpenClaw, Gemini CLI, or Antigravity.
3. Say:
   > *"Read `AGENTS.md` and run the Pinterest Autopilot pipeline on these links/folders: ..."*
4. **Requirements:** Python 3.10+ (standard library only — **zero `pip install` needed!**) + any browser automation tool (Antigravity browser subagent, Playwright, Chrome DevTools MCP, or Puppeteer) logged into Pinterest.

---

## Adapting to a Different Brand or Season (30 Seconds)

Open `config/brand_config.json` and edit:
- `brand_name`, `pinterest_handle`, `default_link`
- `boards` (your exact Pinterest board names)
- `pillars` (your CTAs, core hashtags, and tone emojis)
- `seasonal_seo_presets` (built-in presets: `evergreen`, `christmas_new_year`, `spring_rebirth`, `autumn_shadow` — or add your own!)

---

## Built-In Production Safeguards

| Problem We Solved | How This Kit Prevents It Automatically |
|---|---|
| Slow single-pin browser downloads | `scripts/download_pins.py` downloads 8 pins in parallel at full `/originals/` resolution (auto-upgrading `.jpg` -> `.png`) |
| Client-rendered `/multi-pin-share/` links | `download_pins.py` detects them and instructs the agent to extract `/pin/<id>/` URLs once in browser, then parallel-download |
| Pinterest's 10-draft batch upload limit | `scripts/prepare_batches.py` hard-chunks any manifest into `<=10`-pin batches so pins #11+ are never silently dropped |
| Per-file upload permission fatigue | Uploads all `<=10` images per batch in ONE `setInputFiles([...])` call |
| Context compaction truncating pin copy | `prepare_batches.py` writes compact per-batch `browser_prompt.md` + `batch.json` files (<=10 pins each) |
| Broken paths, >500 char descriptions, missing CTAs | `scripts/validate_manifest.py` blocks publishing until 100% of pins pass schema + seasonal SEO checks |
| Slow screenshot-by-screenshot clicking | `jev-ultrafast-pinterest` + `jev_snapshot.js` + `pinterest_batch_publisher.js` fill & publish atomically via `keyboard.insertText` (Draft.js safe) |
