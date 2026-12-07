"""Generate static/description/icon.png for the module.

Odoo shows a 140x140 PNG on the Apps page. Drawn procedurally from the Odoo
plum accent (#714b67) so the icon matches the App Store without shipping a
binary of unknown provenance.

The glyph is two order tickets merging into one: two rounded cards on the left
converging on a single card on the right, with the second card ticked. It reads
at 140px and still reads at 48px in the module list.
"""

from pathlib import Path

from PIL import Image, ImageDraw

SIZE = 140
SS = 4  # supersample, then downscale for clean edges

ACCENT = (113, 75, 103)
ACCENT_DARK = (92, 61, 84)
WHITE = (255, 255, 255)
MUTED = (206, 186, 200)


def rounded(draw, box, radius, fill):
    draw.rounded_rectangle(box, radius=radius, fill=fill)


def card(draw, x, y, w, h, fill, radius, rules=(0.30, 0.58)):
    """A ticket card with one or more text rules."""
    rounded(draw, [x, y, x + w, y + h], radius, fill)
    pad = int(w * 0.22)
    rule_h = max(2, int(h * 0.11))
    for i in rules:
        ry = y + int(h * i)
        rounded(
            draw,
            [x + pad, ry, x + w - pad, ry + rule_h],
            max(1, rule_h // 2),
            ACCENT if fill == WHITE else ACCENT_DARK,
        )


def build():
    img = Image.new("RGB", (SIZE * SS, SIZE * SS), ACCENT)
    d = ImageDraw.Draw(img)

    S = SIZE * SS
    radius = int(S * 0.045)

    # Two incoming orders, stacked and slightly offset.
    cw, ch = int(S * 0.30), int(S * 0.20)
    left_x = int(S * 0.09)
    top_y = int(S * 0.20)
    bot_y = int(S * 0.55)

    card(d, left_x, top_y, cw, ch, WHITE, radius)
    card(d, left_x, bot_y, cw, ch, WHITE, radius)

    # Converging arrows into the merged card.
    lw = max(2, int(S * 0.018))
    mid_x = int(S * 0.535)
    for sy, ey in (
        (top_y + ch // 2, int(S * 0.44)),
        (bot_y + ch // 2, int(S * 0.60)),
    ):
        d.line([(left_x + cw + int(S * 0.02), sy), (mid_x, ey)], fill=MUTED, width=lw)
        # small head
        hx, hy = mid_x, ey
        d.polygon(
            [(hx, hy), (hx - int(S * 0.05), hy - int(S * 0.028)),
             (hx - int(S * 0.05), hy + int(S * 0.028))],
            fill=MUTED,
        )

    # Merged order: taller card, one rule at the top, tick in the space below.
    mw, mh = int(S * 0.27), int(S * 0.34)
    mx = int(S * 0.60)
    my = (S - mh) // 2
    card(d, mx, my, mw, mh, WHITE, radius, rules=(0.22,))

    # Tick in the merged card's lower half.
    tx, ty = mx + int(mw * 0.28), my + int(mh * 0.66)
    bw = max(3, int(S * 0.017))
    d.line(
        [(tx, ty), (tx + int(S * 0.045), ty + int(S * 0.048))],
        fill=ACCENT_DARK, width=bw,
    )
    d.line(
        [(tx + int(S * 0.045), ty + int(S * 0.048)),
         (tx + int(S * 0.125), ty - int(S * 0.058))],
        fill=ACCENT_DARK, width=bw,
    )

    return img.resize((SIZE, SIZE), Image.LANCZOS)


if __name__ == "__main__":
    out = Path(__file__).with_name("icon.png")
    build().save(out, "PNG")
    print(f"wrote {out}")
