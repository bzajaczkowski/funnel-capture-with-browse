#!/usr/bin/env python3
"""
write_manifest.py — Funnel Capture Manifest Generator
======================================================
Generates a timestamped capture folder and capture_manifest.json from a list
of captured screens.

The output folder is derived automatically from the funnel URL:
  https://www.hims.com/weight-loss  →  ~/Downloads/hims_com_2026-03-26_13-45/
  https://noom.com/lp/clinical      →  ~/Downloads/noom_com_2026-03-26_13-45/

Usage:
    python3 write_manifest.py \
        --name "Hims Weight Loss" \
        --url "https://www.hims.com/weight-loss" \
        --base-dir ~/Downloads \
        --profile-sex male --profile-age 38 --profile-height "5'10\"" --profile-weight 230 \
        --screens \
          "1,01_landing_hero.gif,landing,Landing Page – Hero" \
          "2,02_quiz_sex.gif,quiz,Sex at Birth"

Each --screens entry is a comma-separated string: num,filename,stage,title

The script prints the manifest path to stdout so it can be captured by a calling script:
    MANIFEST=$(python3 write_manifest.py ...)
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

STAGE_META = {
    "landing":      ("Landing",      "#2563eb"),
    "quiz":         ("Quiz",         "#7c3aed"),
    "interstitial": ("Interstitial", "#0891b2"),
    "loading":      ("Loading",      "#6b7280"),
    "lead":         ("Lead",         "#db2777"),
    "approved":     ("Approved",     "#16a34a"),
    "checkout":     ("Checkout",     "#ea580c"),
}


def make_folder_name(url: str) -> str:
    """
    Derive a filesystem-safe folder name from a URL + current timestamp.

    https://www.hims.com/weight-loss  →  hims_com_2026-03-26_13-45
    https://noom.com/lp/clinical      →  noom_com_2026-03-26_13-45
    """
    hostname = urlparse(url).netloc or url
    # Strip www. prefix
    hostname = re.sub(r'^www\.', '', hostname)
    # Replace any non-alphanumeric character with underscore, collapse runs
    slug = re.sub(r'[^a-zA-Z0-9]+', '_', hostname).strip('_')
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M")
    return f"{slug}_{timestamp}"


def parse_screen(s: str, url: str) -> dict:
    """Parse 'num,filename,stage,title' into a screen dict."""
    parts = s.split(",", 3)
    if len(parts) < 4:
        raise ValueError(f"Screen entry needs 4 comma-separated fields: {s!r}")
    num, filename, stage_key, title = [p.strip() for p in parts]
    stage_key = stage_key.lower()
    if stage_key not in STAGE_META:
        print(f"  ⚠  Unknown stage '{stage_key}' for screen {num} — defaulting to 'quiz'",
              file=sys.stderr)
        stage_key = "quiz"
    display, color = STAGE_META[stage_key]
    return {
        "num": int(num),
        "filename": filename,
        "stage": stage_key,
        "stage_display": display,
        "stage_color": color,
        "title": title,
        "url": url,
    }


def main():
    p = argparse.ArgumentParser(
        description="Generate a timestamped capture folder and capture_manifest.json"
    )
    p.add_argument("--name",     required=True, help="Human-readable funnel name")
    p.add_argument("--url",      required=True, help="Funnel start URL (used to name the folder)")
    p.add_argument("--base-dir", default="~/Downloads",
                   help="Parent directory in which to create the capture folder "
                        "(default: ~/Downloads)")
    p.add_argument("--screens",  nargs="+", required=True,
                   help="Screen entries: 'num,filename,stage,title'")
    p.add_argument("--profile-sex",    default=None)
    p.add_argument("--profile-age",    default=None, type=int)
    p.add_argument("--profile-height", default=None)
    p.add_argument("--profile-weight", default=None, type=int)
    p.add_argument("--viewport", default="390x844")
    args = p.parse_args()

    # Build the output folder path
    base_dir   = Path(args.base_dir).expanduser().resolve()
    folder_name = make_folder_name(args.url)
    output_dir  = base_dir / folder_name
    output_dir.mkdir(parents=True, exist_ok=True)

    # Parse screens
    screens = []
    for s in args.screens:
        try:
            screens.append(parse_screen(s, args.url))
        except ValueError as e:
            print(f"  ✗ {e}", file=sys.stderr)
            sys.exit(1)
    screens.sort(key=lambda x: x["num"])

    # Warn about missing GIF files
    missing = [sc["filename"] for sc in screens
               if not (output_dir / sc["filename"]).exists()]
    if missing:
        print(f"\n  ⚠  {len(missing)} GIF file(s) not found in {output_dir}:", file=sys.stderr)
        for m in missing:
            print(f"      - {m}", file=sys.stderr)
        print("     Manifest written anyway — move the GIFs into this folder before analysis.",
              file=sys.stderr)

    # Build profile dict (only include provided fields)
    profile = {}
    if args.profile_sex:    profile["sex"]        = args.profile_sex
    if args.profile_age:    profile["age"]         = args.profile_age
    if args.profile_height: profile["height"]      = args.profile_height
    if args.profile_weight: profile["weight_lbs"]  = args.profile_weight

    manifest = {
        "funnel_name":   args.name,
        "funnel_url":    args.url,
        "captured_at":   datetime.now(timezone.utc).isoformat(),
        "profile":       profile,
        "viewport":      args.viewport,
        "output_folder": str(output_dir),
        "screen_count":  len(screens),
        "screens":       screens,
    }

    manifest_path = output_dir / "capture_manifest.json"
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)

    print(f"\n✅  Capture folder : {output_dir}", file=sys.stderr)
    print(f"    Manifest       : {manifest_path}", file=sys.stderr)
    print(f"    Screens        : {len(screens)}  |  GIFs missing: {len(missing)}", file=sys.stderr)
    print(f"\n    To run CRO analysis:", file=sys.stderr)
    print(f'    "Analyse the funnel captures at {manifest_path}"', file=sys.stderr)

    # Print manifest path to stdout for shell capture
    print(str(manifest_path))


if __name__ == "__main__":
    main()
