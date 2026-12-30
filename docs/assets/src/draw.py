"""Draw the pictures of this repository from the real output of an example.

Run it: python docs/assets/src/draw.py

Problem: a picture in a README is usually drawn once and then stays, whatever the code does
later. A reader cannot tell whether its curves were ever real.

Lesson: so nothing in these pictures is typed in. The two curves, the row at which the detector
strikes and every number come from ``examples/planted_leak.py`` and from the detector itself, at
the moment the script runs. A test draws them again and compares them with the files.

Limits: it writes SVG files, and text in an SVG is drawn with the fonts of the reader's machine,
so its width differs a little from one machine to the next. ``social.png`` is ``social.svg`` as
one browser of the Chrome family drew it. For that, ``--png`` needs such a browser and a folder
with the two fonts, see ``docs/assets/README.md``.
"""

from __future__ import annotations

import argparse
import base64
import os
import runpy
import shutil
import struct
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from signal_engine.causality import find_leaks

ROOT = Path(__file__).parents[3]
ASSETS = ROOT / "docs" / "assets"
SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, 'Liberation Mono', monospace"
FONTS = {
    "Atkinson Hyperlegible Next": "atkinson-hyperlegible-next-latin-wght-normal.woff2",
    "Source Serif 4": "source-serif-4-latin-wght-normal.woff2",
}
BROWSERS = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "google-chrome",
    "chromium",
    "chromium-browser",
)
SOCIAL_SIZE = (1280, 640)
PNG_START = b"\x89PNG\r\n\x1a\n"
PNG_PIXELS = {b"IHDR", b"PLTE", b"IDAT", b"IEND"}


@dataclass(frozen=True)
class Story:
    """What the example shows: two results on the same random prices, and what the detector says."""

    shiny: tuple[float, ...]
    honest: tuple[float, ...]
    caught_row: int
    rows_too_early: int
    starting_points: int
    rows_checked: int

    @property
    def days(self) -> int:
        """The number of days in the example."""
        return len(self.shiny)


@dataclass(frozen=True)
class Look:
    """The colours and fonts of one picture. ``edge`` is the line around it, if it has one."""

    ink: str
    muted: str
    faint: str
    shiny: str
    alarm: str
    ground: str
    edge: str | None = None
    words: str = SANS
    code: str = MONO


@dataclass(frozen=True)
class Frame:
    """The part of a picture in which the curves are drawn, and the values at its edges."""

    left: float
    top: float
    right: float
    bottom: float
    story: Story

    def x(self, row: int) -> float:
        """Return where a row lies, from left to right."""
        return self.left + (self.right - self.left) * row / (self.story.days - 1)

    def y(self, value: float) -> float:
        """Return where a value lies, from bottom to top."""
        lowest = min(self.story.honest) - 15
        share = (value - lowest) / (max(self.story.shiny) - lowest)
        return self.bottom - (self.bottom - self.top) * share

    def path(self, values: tuple[float, ...]) -> str:
        """Return a curve as the path data of an SVG."""
        points = (f"{self.x(row):.1f},{self.y(value):.1f}" for row, value in enumerate(values))
        return "M" + " L".join(points)


LIGHT = Look(
    ink="#1f2328",
    muted="#59636e",
    faint="#d1d9e0",
    shiny="#9a6700",
    alarm="#cf222e",
    ground="#f6f8fa",
    edge="#d1d9e0",
)
DARK = Look(
    ink="#f0f6fc",
    muted="#9198a1",
    faint="#3d444d",
    shiny="#d29922",
    alarm="#f85149",
    ground="#0d1117",
    edge="#3d444d",
)
POSTER = Look(
    ink="#f0f6fc",
    muted="#a3abb4",
    faint="#3d444d",
    shiny="#d29922",
    alarm="#ff6a61",
    ground="#0d1117",
    words="'Atkinson Hyperlegible Next', Verdana, sans-serif",
    code="'Atkinson Hyperlegible Next', Verdana, sans-serif",
)
POSTER_TITLE = "'Source Serif 4', Georgia, serif"


def tell_story() -> Story:
    """Run the functions of the example and ask the detector about the shiny one."""
    example = runpy.run_path(str(ROOT / "examples" / "planted_leak.py"))
    prices = example["random_prices"]()

    def what_becomes_of_100(positions: str) -> tuple[float, ...]:
        held = example[positions](prices)
        grown = 100 * (1 + prices.pct_change().where(held, 0.0)).cumprod()
        return tuple(float(value) for value in grown)

    report = find_leaks(example["shiny_positions"], prices, lag=1)
    return Story(
        shiny=what_becomes_of_100("shiny_positions"),
        honest=what_becomes_of_100("honest_positions"),
        caught_row=report.leaks[0].moved_row,
        rows_too_early=report.looks_ahead,
        starting_points=len(report.leaks),
        rows_checked=report.rows_checked,
    )


def hero(story: Story, look: Look) -> str:
    """Return the picture at the top of the README."""
    frame = Frame(left=84, top=124, right=708, bottom=492, story=story)
    return _svg(
        960,
        540,
        look,
        "The same random prices twice. With a look-ahead leak 100 becomes "
        f"{story.shiny[-1]:,.0f}. The detector fails it on row {story.caught_row}. After one "
        f"shift 100 becomes {story.honest[-1]:,.0f}.",
        [
            _text(40, 56, f"{story.days} days of random prices", look.ink, 30, look.words, "600"),
            _text(
                40,
                88,
                "On average no strategy earns anything with them.",
                look.muted,
                23,
                look.words,
            ),
            *_curves(frame, look, width=3),
            *_caught(frame, look, size=27, top=122),
            *_ends(frame, look, number=72, words=24),
        ],
    )


def social(story: Story) -> str:
    """Return the picture that is shown where a link to the repository is shared."""
    look = POSTER
    frame = Frame(left=72, top=336, right=1000, bottom=560, story=story)
    sentence = [
        "Small Python modules from a paper-trading system: a look-ahead",
        "detector for any pandas function, an order ledger that never sends",
        "twice, an emergency stop, and tests that tell skill from luck.",
    ]
    return _svg(
        *SOCIAL_SIZE,
        look,
        f"Signal Engine. {' '.join(sentence)}",
        [
            _text(70, 118, "Signal Engine", look.ink, 84, POSTER_TITLE, "650"),
            *(
                _text(72, 180 + 44 * number, line, look.ink, 34, look.words)
                for number, line in enumerate(sentence)
            ),
            *_curves(frame, look, width=3.5),
            *_caught(frame, look, size=26, top=330),
            *_ends(frame, look, number=64, words=24),
            _text(72, 610, "Paper money only. No claim of profit.", look.muted, 24, look.words),
            _text(
                1208,
                610,
                f"The curves: {story.days} days of random prices",
                look.muted,
                24,
                look.words,
                anchor="end",
            ),
        ],
    )


def draw_social_png(picture: str, png: Path, fonts: Path) -> None:
    """Let a browser of the Chrome family draw the SVG, with these fonts and nothing but pixels."""
    wanted = os.environ.get("BROWSER_FOR_PICTURES")
    names = (wanted,) if wanted else BROWSERS
    browser = next((found for name in names if (found := shutil.which(name)) is not None), None)
    if browser is None:
        raise SystemExit(
            "no browser of the Chrome family was found; set BROWSER_FOR_PICTURES to its path"
        )
    faces = "".join(
        f"@font-face{{font-family:'{family}';font-weight:200 900;src:url(data:font/woff2;base64,"
        f"{base64.b64encode((fonts / file).read_bytes()).decode()})}}"
        for family, file in FONTS.items()
    )
    with tempfile.TemporaryDirectory() as folder:
        with_fonts = Path(folder) / "picture.svg"
        with_fonts.write_text(
            picture.replace("<title", f"<style>{faces}</style>\n<title", 1), encoding="utf-8"
        )
        subprocess.run(  # noqa: S603 - the browser draws a file that this script has just written
            [
                browser,
                "--headless",
                "--hide-scrollbars",
                "--force-device-scale-factor=1",
                "--virtual-time-budget=2000",
                "--window-size={},{}".format(*SOCIAL_SIZE),
                f"--screenshot={png}",
                with_fonts.as_uri(),
            ],
            check=True,
            capture_output=True,
            timeout=120,
        )
    png.write_bytes(PNG_START + b"".join(_pixels_of(png.read_bytes())))


def _pixels_of(png: bytes) -> Iterator[bytes]:
    """Yield the parts of a PNG that hold its pixels, and leave out all that is written about it."""
    place = len(PNG_START)
    while place < len(png):
        size, kind = struct.unpack_from(">I4s", png, place)
        end = place + size + 12  # the length, the kind and a check sum
        if kind in PNG_PIXELS:
            yield png[place:end]
        place = end


def main() -> None:
    """Write the pictures."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=ASSETS, help="the directory to write into")
    parser.add_argument(
        "--png", type=Path, metavar="FONTS", help="also draw social.png, with the fonts in there"
    )
    arguments = parser.parse_args()

    story = tell_story()
    pictures = {
        "hero-light.svg": hero(story, LIGHT),
        "hero-dark.svg": hero(story, DARK),
        "social.svg": social(story),
    }
    arguments.out.mkdir(parents=True, exist_ok=True)
    for name, picture in pictures.items():
        (arguments.out / name).write_text(picture, encoding="utf-8")
    if arguments.png:
        draw_social_png(pictures["social.svg"], arguments.out / "social.png", arguments.png)
    sys.stdout.write(f"wrote {', '.join(pictures)} into {arguments.out}\n")


def _svg(width: int, height: int, look: Look, words: str, parts: list[str]) -> str:
    ground = f'<rect width="{width}" height="{height}" fill="{look.ground}"/>'
    if look.edge is not None:
        ground = (
            f'<rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="12" '
            f'fill="{look.ground}" stroke="{look.edge}" stroke-width="2"/>'
        )
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" role="img" aria-labelledby="words">',
        f'<title id="words">{words}</title>',
        ground,
        *parts,
        "</svg>",
    ]
    return "\n".join(lines) + "\n"


def _text(
    x: float,
    y: float,
    words: str,
    colour: str,
    size: int,
    font: str,
    weight: str = "400",
    anchor: str = "start",
) -> str:
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" fill="{colour}" font-family="{font}" font-size="{size}" '
        f'font-weight="{weight}" text-anchor="{anchor}">{words}</text>'
    )


def _curves(frame: Frame, look: Look, *, width: float) -> list[str]:
    start = frame.y(100)
    shiny, honest = frame.path(frame.story.shiny), frame.path(frame.story.honest)
    return [
        f'<path d="M{frame.left:.1f},{start:.1f} H{frame.right:.1f}" stroke="{look.faint}" '
        'stroke-width="1.5" stroke-dasharray="2 6" fill="none"/>',
        _text(frame.left - 10, start + 6, "100", look.muted, 17, look.code, anchor="end"),
        f'<path d="{shiny} V{start:.1f} H{frame.left:.1f} Z" '
        f'fill="{look.shiny}" fill-opacity="0.12"/>',
        f'<path d="{shiny}" stroke="{look.shiny}" stroke-width="{width}" '
        'stroke-linejoin="round" fill="none"/>',
        f'<path d="{honest}" stroke="{look.ink}" stroke-width="{width}" '
        'stroke-linejoin="round" fill="none"/>',
    ]


def _caught(frame: Frame, look: Look, *, size: int, top: float) -> list[str]:
    story = frame.story
    x = frame.x(story.caught_row)
    rows = "1 row" if story.rows_too_early == 1 else f"{story.rows_too_early} rows"
    return [
        f'<path d="M{x:.1f},{top:.1f} V{frame.bottom:.1f}" stroke="{look.alarm}" '
        'stroke-width="2.5" fill="none"/>',
        f'<circle cx="{x:.1f}" cy="{frame.y(story.shiny[story.caught_row]):.1f}" r="6" '
        f'fill="{look.alarm}"/>',
        _text(
            x + 16,
            top + size,
            f"assert_causal fails on row {story.caught_row}",
            look.alarm,
            size,
            look.code,
            "600",
        ),
        _text(x + 16, top + size * 2.3, f"{rows} too early", look.muted, size - 5, look.code),
        _text(
            x + 16,
            top + size * 3.35,
            f"with {story.starting_points} of {story.rows_checked} starting points",
            look.muted,
            size - 5,
            look.code,
        ),
    ]


def _ends(frame: Frame, look: Look, *, number: int, words: int) -> list[str]:
    x = frame.right + 22
    earned, left = frame.story.shiny[-1], frame.story.honest[-1]
    shiny, honest = frame.y(earned) + number * 0.72, frame.y(left)
    return [
        _text(x, shiny, f"{earned:,.0f}", look.shiny, number, look.words, "700"),
        _text(x, shiny + words * 1.5, "with the leak", look.muted, words, look.words),
        _text(x, honest - words * 1.9, f"{left:,.0f}", look.ink, number, look.words, "700"),
        _text(x, honest - words * 0.4, "after one shift", look.muted, words, look.words),
    ]


if __name__ == "__main__":
    main()
