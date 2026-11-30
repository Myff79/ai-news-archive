"""Select the masthead art using the publication date of the weekly overview."""
import base64
import json
import math
import random
from datetime import date
from pathlib import Path

COVERS = Path(__file__).parent / "studio" / "covers"


def image_theme(week, media_type, image, ink, accent):
    encoded = base64.b64encode(image).decode("ascii")
    return {
        "EDITION_COVER_THEME": f":root{{--teal:{ink};--orange:{accent};"
                               f"--hero-image:url(data:image/{media_type};base64,{encoded})}}",
        "EDITION_COVER_MOTIF": "illustration",
        "EDITION_WEEK": f"WEEK {week:02d}",
    }


def automatic_art(index, ink, tint, accent):
    """Make a repeatable drawing for weeks without a commissioned illustration."""
    rng = random.Random(index)
    shapes = []
    style = index % 3
    if style == 0:
        # Offset ink lines describe a ridgeline. Each edition has its own contour.
        phase = rng.uniform(0, 6)
        frequency = rng.uniform(0.017, 0.029)
        for row in range(20):
            points = []
            for x in range(-4, 405, 4):
                y = 30 + row * 11 + 25 * math.sin(x * frequency + phase + row * 0.10)
                y += 16 * math.sin(x * 0.041 - phase)
                points.append(f"{x},{y:.1f}")
            stroke = accent if row == 9 else tint
            shapes.append(f'<polyline fill="none" stroke="{stroke}" stroke-width="2" points="{" ".join(points)}"/>')
        ground = ink
    elif style == 1:
        # Overlapping translucent shapes with the registration of a screen print.
        for col in range(4):
            for row in range(3):
                x, y = 10 + 100 * col, 8 + 84 * row
                r = rng.randint(28, 58)
                shapes.append(f'<circle cx="{x + r}" cy="{y + 21}" r="{r}" fill="{ink}"/>')
                shapes.append(f'<circle cx="{x + r + 9}" cy="{y + 13}" r="{r}" fill="{tint}" opacity=".73"/>')
        ground = accent
    else:
        # A cut-paper staircase repeated at different heights.
        for x in range(-25, 425, 25):
            y = rng.randrange(15, 145, 10)
            shapes.append(f'<path d="M{x} {y}l25 -14v94l-25 14z" fill="{ink}"/>')
            shapes.append(f'<path d="M{x} {y}l-15 -8 25 -14 15 8z" fill="{accent}"/>')
        ground = tint
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 230">'
            f'<rect width="400" height="230" fill="{ground}"/>{"".join(shapes)}</svg>').encode()


def edition_cover(day):
    published = date.fromisoformat(day)
    year, week, _ = published.isocalendar()
    record = json.loads((COVERS / "editions.json").read_text()).get(f"{year}-W{week:02d}")
    if record:
        return image_theme(week, "webp", (COVERS / record["image"]).read_bytes(), record["ink"], record["accent"])
    # Week 49 of 2026 is the reference print. Use the same cover throughout each ISO week.
    index = (published - date(2026, 11, 30)).days // 7
    palettes = (
        ("#f3bd86", "#b0c8a4", "#223f41"),  # apricot, sage, petrol
        ("#c1cceb", "#eead99", "#383653"),  # periwinkle, coral, indigo
        ("#e5cc89", "#a9cbd1", "#28464f"),  # ochre, ice, slate
        ("#dabed8", "#efca98", "#54374c"),  # lilac, sand, plum
        ("#bacdb3", "#e7b3bd", "#374c42"),  # lichen, rose, evergreen
        ("#f2b5a9", "#bbc5ec", "#503a43"),  # salmon, sky, aubergine
        ("#aed0ce", "#dedba5", "#26484b"),  # sea glass, straw, ink
    )
    ground, tint, ink = palettes[index % len(palettes)]
    if index > 0:
        image = automatic_art(index, ink, tint, ground)
        return image_theme(week, "svg+xml", image, ink, ground)
    motif = ("circle", "fold", "orbit", "steps")[index % 4]
    return {
        "EDITION_COVER_THEME": f":root{{--orange:{ground};--plate-tint:{tint};--teal:{ink};"
                               f"--plate-left:{13 + (index * 3) % 11}%;--plate-angle:{-12 + index % 15}deg}}",
        "EDITION_COVER_MOTIF": motif,
        "EDITION_WEEK": f"WEEK {published.isocalendar()[1]:02d}",
    }
