#!/usr/bin/env python3
"""Generate hyprcursor working themes from the Notwaita SVG sources.

Hyprcursor consumes SVGs directly, so no bitmap rendering is involved. Shape
metadata (hotspots, aliases, animation frames) is read from the XCursor build
config so both formats stay in sync.

Spec: https://standards.hyprland.org/hyprcursor
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# The 'crosshair' source uses #FE0000 for a single dot, which the render config
# does not list. Treat it as #FF0000 so it is not left as a raw red pixel.
COLOR_FIXUPS = {"#FE0000": "#FF0000"}

# All sources are authored on a square canvas of this size; hotspots in the
# XCursor config are absolute pixels on it, while hyprcursor wants a fraction.
CANVAS = 256


def load_colors(render_json: Path) -> dict[str, dict[str, str]]:
    with render_json.open() as f:
        data = json.load(f)
    return {
        theme: {c["match"].upper(): c["replace"] for c in cfg["colors"]}
        for theme, cfg in data.items()
    }


def recolor(svg: str, colors: dict[str, str]) -> str:
    """Replace the placeholder colors in one pass.

    A single pass matters: replacing sequentially could rewrite a color that a
    later rule also matches.
    """

    def sub(m: re.Match[str]) -> str:
        found = m.group(0).upper()
        found = COLOR_FIXUPS.get(found, found)
        return colors.get(found, m.group(0))

    return re.sub(r"#[0-9a-fA-F]{6}", sub, svg)


def frames(svg_dir: Path, png_pattern: str) -> list[Path]:
    """Resolve a config 'png' entry to the SVG source(s) behind it.

    Animated shapes are declared as e.g. 'watch-*.png' and live in a
    subdirectory named after the shape.
    """
    stem = png_pattern[: -len(".png")]
    if "*" not in stem:
        return [svg_dir / f"{stem}.svg"]

    subdir = svg_dir / stem.split("-*")[0]
    return sorted(subdir.glob(f"{stem}.svg"))


def meta(
    hotspot: tuple[float, float], images: list[str], delay: int, overrides: list[str]
) -> str:
    lines = [
        "resize_algorithm = none",
        f"hotspot_x = {hotspot[0]:.6f}",
        f"hotspot_y = {hotspot[1]:.6f}",
        "",
    ]
    animated = len(images) > 1
    for image in images:
        # The size argument is ignored for SVGs, so 0 is the recommended value.
        lines.append(
            f"define_size = 0, {image}, {delay}"
            if animated
            else f"define_size = 0, {image}"
        )
    if overrides:
        lines.append("")
        lines += [f"define_override = {o}" for o in overrides]
    return "\n".join(lines) + "\n"


def manifest(name: str, description: str, version: str, author: str) -> str:
    return (
        "cursors_directory = hyprcursors\n"
        f"name = {name}\n"
        f"description = {description}\n"
        f"version = {version}\n"
        f"author = {author}\n"
    )


def build(
    theme: str,
    colors: dict[str, str],
    cursors: dict,
    out: Path,
    version: str,
    comment: str,
    author: str,
) -> int:
    svg_dir = ROOT / "svg"
    shutil.rmtree(out, ignore_errors=True)
    shapes_dir = out / "hyprcursors"
    shapes_dir.mkdir(parents=True)

    fallback = cursors.get("fallback_settings", {})
    default_delay = fallback.get("x11_delay", 20)
    seen: set[str] = set()
    count = 0

    for key, cfg in cursors.items():
        if key == "fallback_settings":
            continue

        shape = cfg.get("x11_name", key)
        if shape in seen:
            sys.exit(f"duplicate shape name '{shape}' (from [cursors.{key}])")
        seen.add(shape)

        sources = frames(svg_dir, cfg["png"])
        if not sources:
            sys.exit(f"no SVG source for [cursors.{key}] ({cfg['png']})")
        missing = [str(p) for p in sources if not p.is_file()]
        if missing:
            sys.exit(f"missing SVG source(s): {', '.join(missing)}")

        shape_dir = shapes_dir / shape
        shape_dir.mkdir()
        for src in sources:
            shape_dir.joinpath(src.name).write_text(recolor(src.read_text(), colors))

        hotspot = (
            cfg.get("x_hotspot", fallback.get("x_hotspot", 0)) / CANVAS,
            cfg.get("y_hotspot", fallback.get("y_hotspot", 0)) / CANVAS,
        )
        shape_dir.joinpath("meta.hl").write_text(
            meta(
                hotspot,
                [p.name for p in sources],
                cfg.get("x11_delay", default_delay),
                cfg.get("x11_symlinks", []),
            )
        )
        count += 1

    out.joinpath("manifest.hl").write_text(manifest(theme, comment, version, author))
    return count


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "-o",
        "--out",
        default="hyprcursors",
        help="directory to write the working themes into",
    )
    ap.add_argument("-v", "--version", default="unknown")
    ap.add_argument("-a", "--author", default="ful1e5")
    ap.add_argument(
        "-t",
        "--theme",
        action="append",
        dest="themes",
        help="only build this theme (repeatable)",
    )
    args = ap.parse_args()

    palettes = load_colors(ROOT / "render.json")
    with (ROOT / "configs" / "x.build.toml").open("rb") as f:
        cursors = tomllib.load(f)["cursors"]

    out_root = Path(args.out)
    if not out_root.is_absolute():
        out_root = ROOT / out_root

    for theme, colors in palettes.items():
        if args.themes and theme not in args.themes:
            continue
        shade = theme.split("-")[-1]
        count = build(
            theme=theme,
            colors=colors,
            cursors=cursors,
            out=out_root / theme,
            version=args.version,
            comment=f"{shade} Notwaita Hyprcursors - @ful1e5 fork",
            author=args.author,
        )
        print(f"{theme}: {count} shapes -> {out_root / theme}")


if __name__ == "__main__":
    main()
