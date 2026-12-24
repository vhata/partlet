"""Draw one repository card per snapshot without system fonts or network I/O."""

import hashlib
import unicodedata
from io import BytesIO
from urllib.parse import urlsplit

from PIL import Image, ImageDraw, ImageFont

from partlet.site.models import Project, SiteIdentity

CARD_SIZE = (1280, 640)
CARD_NAME = "social-preview.png"
_ACCENTS = ("#7ae5c6", "#ffb486", "#8cd3ff", "#cab5ff", "#d5eb85")


def _label(text: str) -> str:
    """Approximate common punctuation and accents for the bundled Latin font."""
    text = " ".join(text.split()).translate(str.maketrans("‘’“”–—", "''\"\"--"))
    text = "".join(
        c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)
    )
    return text if text.isascii() else ""


def _fit(text: str, font: ImageFont.FreeTypeFont, width: int) -> str:
    if font.getlength(text) <= width:
        return text
    while text and font.getlength(text + "...") > width:
        text = text[:-1]
    return text.rstrip() + "..."


def _draw_mark(draw: ImageDraw.ImageDraw, seed: bytes, accent: str) -> None:
    """A mirrored tile pattern seeded by the stable public project name."""
    for col in range(7):
        for row in range(7):
            x, y = 797 + 59 * col, 114 + 59 * row
            value = seed[7 * min(col, 6 - col) + row]
            if value < 84:
                draw.ellipse((x + 21, y + 21, x + 27, y + 27), "#50616c")
            else:
                fill = accent if value >= 165 else "#263843"
                draw.rounded_rectangle((x, y, x + 48, y + 48), 11, fill)


def render_card(project: Project, identity: SiteIdentity | None) -> bytes:
    seed = hashlib.sha256(project.name.encode()).digest()
    accent = _ACCENTS[seed[-1] % len(_ACCENTS)]
    canvas = Image.new("RGB", CARD_SIZE, "#101820")
    draw = ImageDraw.Draw(canvas)
    _draw_mark(draw, seed, accent)

    # Pillow's bundled Aileron has limited character coverage. Keep arbitrary
    # Unicode in HTML and use a short ASCII label if it cannot be drawn.
    host = urlsplit(project.clone_url).hostname or ""
    site = identity.name if identity else host
    label = _label(site) or _label(host) or "Git repository"
    small = ImageFont.load_default(30)
    draw.text(
        (80, 74),
        _fit(label[:100], small, 660),
        font=small,
        fill=accent,
    )

    name = project.name[:80]
    for size in (104, 86, 68, 52):
        font = ImageFont.load_default(size)
        if font.getlength(name) <= 660:
            break
    draw.text(
        (78, 290),
        _fit(name, font, 660),
        font=font,
        anchor="ls",
        stroke_width=2,
        fill="#f4fafb",
    )

    summary = _label(project.description[:200])
    if summary:
        body = ImageFont.load_default(36)
        first = _fit(summary, body, 660)
        if first != summary:
            first = first[:-3].rsplit(" ", 1)[0]
        draw.text((80, 331), first, font=body, fill="#c1cdd6")
        rest = _fit(summary[len(first) :].strip(), body, 660)
        draw.text((80, 383), rest, font=body, fill="#c1cdd6")

    # Branch icon, public branch name and abbreviated exported revision.
    draw.line((91, 523, 91, 556), fill=accent, width=4)
    draw.line((91, 548, 114, 532, 114, 523), fill=accent, width=4)
    for x, y in ((91, 523), (91, 556), (114, 523)):
        draw.ellipse(
            (x - 7, y - 7, x + 7, y + 7), fill="#101820", outline=accent, width=4
        )
    draw.text((138, 519), "main", font=small, fill="#e4edf2")
    draw.text((247, 519), project.revision[:12], font=small, fill="#96aab8")

    out = BytesIO()
    canvas.save(out, format="PNG")
    return out.getvalue()
