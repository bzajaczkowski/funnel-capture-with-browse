# funnel-capture-with-browse

A [Claude Code skill](https://docs.anthropic.com/en/docs/claude-code) that walks through a product funnel as a real user would, capturing every distinct screen as a full-page PNG screenshot.

This skill is **fully self-contained** — it bundles the `browse` headless browser source and builds the binary locally. No external `gstack` install required.

## Quick install

> **Prerequisite:** [Bun](https://bun.sh/) v1.0+ must be installed. If you don't have it:
> ```bash
> curl -fsSL https://bun.sh/install | bash
> ```

Paste this single command — it clones the skill, builds the binary, downloads Chromium, and wires up the Claude permission:

```bash
git clone https://github.com/bzajaczkowski/funnel-capture-with-browse.git ~/.claude/skills/funnel-capture-with-browse \
  && bash ~/.claude/skills/funnel-capture-with-browse/setup.sh \
  && /usr/bin/python3 -c "
import json
from pathlib import Path
p = Path.home() / '.claude/settings.json'
s = json.loads(p.read_text()) if p.exists() else {}
s.setdefault('permissions', {}).setdefault('allow', [])
entry = 'Bash(' + str(Path.home()) + '/.claude/skills/funnel-capture-with-browse/browse/dist/browse *)'
if entry not in s['permissions']['allow']:
    s['permissions']['allow'].append(entry)
    p.write_text(json.dumps(s, indent=2))
    print('Permission added to ~/.claude/settings.json')
else:
    print('Permission already present')
"
```

Then restart Claude Code and you're ready.

---

## Manual installation (step by step)

### Prerequisites

- [Claude Code](https://docs.anthropic.com/en/docs/claude-code)
- [Bun](https://bun.sh/) v1.0+

Install Bun if you don't have it:
```bash
curl -fsSL https://bun.sh/install | bash
```

### 1. Clone this skill

```bash
git clone https://github.com/bzajaczkowski/funnel-capture-with-browse.git ~/.claude/skills/funnel-capture-with-browse
```

### 2. Run setup (one-time)

```bash
bash ~/.claude/skills/funnel-capture-with-browse/setup.sh
```

This will:
- Install npm dependencies (`playwright`, `diff`)
- Compile the `browse` binary (~15 seconds)
- Download Chromium (~170MB, one-time)

### 3. Add permission to `~/.claude/settings.json`

```json
{
  "permissions": {
    "allow": [
      "Bash(/Users/YOUR_USERNAME/.claude/skills/funnel-capture-with-browse/browse/dist/browse *)"
    ]
  }
}
```

Replace `YOUR_USERNAME` with your macOS username.

## Usage

In Claude Code, invoke the skill:

```
/funnel-capture-with-browse https://example.com/start
```

Claude will walk through the funnel, capture every screen as a full-page PNG, run a QA pass, and generate a `capture_manifest.json` for downstream analysis.

## What it captures

- Landing pages (full scroll)
- Every quiz/onboarding step
- Approval / interstitial screens
- Pricing and plan selection
- Checkout contact & shipping form
- Payment form (stops before card entry)

## Output

```
~/Downloads/{site}_{timestamp}/
  01_landing_hero.png
  02_quiz_q1.png
  ...
  capture_manifest.json
```

All screenshots are upscaled to 780px width (390px mobile viewport × 2 DPR).

## Bundled helpers

| File | Purpose |
|------|---------|
| `js/scroll_load.js` | Scrolls the full page to trigger lazy-loaded content |
| `js/dedup_key.js` | Returns `url::heading` for duplicate screen detection |
| `js/find_buttons.js` | Lists all buttons with visibility and disabled state |
| `js/click_submit.js` | Clicks the first submit button on the page |
| `scripts/write_manifest.py` | Generates `capture_manifest.json` from captured screens |

## CRO analysis

After capturing, run:

```
Analyse the funnel captures at ~/Downloads/{folder}/capture_manifest.json
```

## How it works

The skill bundles the TypeScript source for the `browse` headless browser CLI (originally from [gstack](https://github.com/garrytan/gstack)). On first use, `setup.sh` compiles it into a standalone binary using Bun's `--compile` flag. No binary is committed to the repo — just the source and a build script.

## Difference from funnel-capture-with-gstack

[`funnel-capture-with-gstack`](https://github.com/bzajaczkowski/funnel-capture-with-gstack) requires gstack to be installed separately. This skill (`funnel-capture-with-browse`) bundles the `browse` source directly, so a single `git clone` + `bash setup.sh` is all you need.
