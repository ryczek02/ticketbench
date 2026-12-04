#!/usr/bin/env python3
"""Turn a terminal frame with ANSI colors (as the simulation dashboard draws
it) into an SVG "screenshot" that looks the same in every browser.

Block elements and box-drawing lines are drawn as shapes, so bars and frames
join up without gaps whatever the font; everything else is text stretched to
the exact cell grid.

    python3 docs/tools/ans2svg.py frame.ans docs/img/frame.svg [rows]

rows keeps only the first rows lines of the frame.

Frames come from the dashboard test: SIM_REAL=1 SIM_SIZE=170x46
SIM_DUMP=dir go test -run TestRealDump ./internal/sim/ui/ (in cli/).
"""
import html
import re
import sys
import unicodedata

CW, LH, FS = 8.0, 17.0, 13.6      # cell width, line height, font size
FG, BG = "#CDD6F4", "#11111B"     # terminal defaults
SGR = re.compile(r"\x1b\[([0-9;]*)m")


def cells(line):
    """Yield (char, fg, bg, bold, width) for every cell of a line."""
    fg, bg, bold = FG, None, False
    pos = 0
    for m in list(SGR.finditer(line)) + [None]:
        end = m.start() if m else len(line)
        for ch in line[pos:end]:
            w = 2 if unicodedata.east_asian_width(ch) in "WF" else 1
            yield ch, fg, bg, bold, w
        if not m:
            break
        pos = m.end()
        p = [int(x) if x else 0 for x in m.group(1).split(";")]
        i = 0
        while i < len(p):
            c = p[i]
            if c == 0:
                fg, bg, bold = FG, None, False
            elif c == 1:
                bold = True
            elif c == 22:
                bold = False
            elif c == 39:
                fg = FG
            elif c == 49:
                bg = None
            elif c in (38, 48) and i + 4 < len(p) and p[i + 1] == 2:
                col = "#%02X%02X%02X" % tuple(p[i + 2:i + 5])
                if c == 38:
                    fg = col
                else:
                    bg = col
                i += 4
            i += 1


EIGHTHS_L = " ▏▎▍▌▋▊▉"
EIGHTHS_B = " ▁▂▃▄▅▆▇"
SHADES = {"░": .25, "▒": .5, "▓": .75}
HLINE = {"─": 1.2, "━": 2.4}
BOX = {  # path in cell units (0..1), midpoint .5
    "│": "M.5 0V1", "┤": "M.5 0V1M0 .5H.5", "└": "M.5 0V.5H1",
    "╭": "M1 .5H.85Q.5 .5 .5 .85V1", "╮": "M0 .5H.15Q.5 .5 .5 .85V1",
    "╰": "M.5 0V.15Q.5 .5 .85 .5H1", "╯": "M.5 0V.15Q.5 .5 .15 .5H0",
}


def convert(src, keep=0):
    lines = src.rstrip("\n").split("\n")
    if keep:
        lines = lines[:keep]
    rows = [list(cells(l)) for l in lines]
    width = max(sum(c[4] for c in r) for r in rows)
    W, H = width * CW, len(rows) * LH
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W:.0f} {H + 16:.0f}" '
           f'font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="{FS}">',
           f'<rect width="100%" height="100%" rx="8" fill="{BG}"/>',
           '<g transform="translate(0 8)">']
    shapes, texts = [], []
    for y, row in enumerate(rows):
        top = y * LH
        x = 0
        run = None  # [x0, fg, bold, chars, cells]

        def flush():
            nonlocal run
            if run:
                x0, fg, bold, chars, n = run
                t = html.escape("".join(chars))
                b = ' font-weight="bold"' if bold else ""
                texts.append(f'<text x="{x0 * CW:.1f}" y="{top + LH * .74:.1f}" fill="{fg}"{b} '
                             f'textLength="{n * CW:.1f}" lengthAdjust="spacingAndGlyphs">{t}</text>')
            run = None

        hl = None  # horizontal line run [x0, x1, fg, thickness]

        def flush_hl():
            nonlocal hl
            if hl:
                x0, x1, fg, th = hl
                shapes.append(f'<rect x="{x0 * CW:.1f}" y="{top + LH / 2 - th / 2:.2f}" '
                              f'width="{(x1 - x0) * CW:.1f}" height="{th}" fill="{fg}"/>')
            hl = None

        for ch, fg, bg, bold, w in row:
            if bg:
                shapes.append(f'<rect x="{x * CW:.1f}" y="{top:.1f}" width="{w * CW + .3:.1f}" '
                              f'height="{LH + .3:.1f}" fill="{bg}"/>')
            if ch in HLINE:
                flush()
                th = HLINE[ch]
                if hl and hl[1] == x and hl[2] == fg and hl[3] == th:
                    hl[1] = x + 1
                else:
                    flush_hl()
                    hl = [x, x + 1, fg, th]
                x += w
                continue
            flush_hl()
            if ch == " " or ch == "⠀":
                flush()
            elif ch == "█":
                flush()
                shapes.append(f'<rect x="{x * CW:.1f}" y="{top:.1f}" width="{CW + .3:.1f}" height="{LH + .3:.1f}" fill="{fg}"/>')
            elif ch in EIGHTHS_L:
                flush()
                k = EIGHTHS_L.index(ch)
                shapes.append(f'<rect x="{x * CW:.1f}" y="{top:.1f}" width="{CW * k / 8:.2f}" height="{LH + .3:.1f}" fill="{fg}"/>')
            elif ch in EIGHTHS_B:
                flush()
                k = EIGHTHS_B.index(ch)
                hgt = LH * k / 8
                shapes.append(f'<rect x="{x * CW:.1f}" y="{top + LH - hgt:.2f}" width="{CW:.1f}" height="{hgt:.2f}" fill="{fg}"/>')
            elif ch in SHADES:
                flush()
                shapes.append(f'<rect x="{x * CW:.1f}" y="{top:.1f}" width="{CW + .3:.1f}" height="{LH + .3:.1f}" '
                              f'fill="{fg}" fill-opacity="{SHADES[ch]}"/>')
            elif ch in BOX:
                flush()
                shapes.append(f'<path transform="translate({x * CW:.1f} {top:.1f}) scale({CW} {LH})" d="{BOX[ch]}" '
                              f'stroke="{fg}" stroke-width="1.2" vector-effect="non-scaling-stroke" fill="none"/>')
            else:
                if run and run[1] == fg and run[2] == bold and run[0] + run[4] == x:
                    run[3].append(ch)
                    run[4] += w
                else:
                    flush()
                    run = [x, fg, bold, [ch], w]
            x += w
        flush()
        flush_hl()
    out += shapes + texts + ["</g>", "</svg>"]
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        sys.exit("usage: ans2svg.py frame.ans out.svg [rows]")
    with open(sys.argv[1], encoding="utf-8") as f:
        svg = convert(f.read(), int(sys.argv[3]) if len(sys.argv) == 4 else 0)
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        f.write(svg)
