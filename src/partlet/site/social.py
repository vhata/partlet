"""Link previews derived only from public page fields and exported PNGs."""

import hashlib
import struct
import zlib
from dataclasses import dataclass
from importlib import resources

from partlet.site.card import CARD_NAME, CARD_SIZE, render_card
from partlet.site.models import BlobPage, IndexPage, Project, SiteIdentity, TreePage
from partlet.site.tree import FileEntry

# Serve the shared fallback through the Worker's immutable raster route.
# It has its own digest so it cannot collide with a custom theme asset.
LOGO = resources.files("partlet.site").joinpath("partlet.png").read_bytes()
LOGO_DIGEST = hashlib.sha256(LOGO).hexdigest()
LOGO_PATH = f"themes/{LOGO_DIGEST}/assets/partlet.png"


@dataclass(frozen=True)
class Image:
    path: str
    alt: str
    width: int
    height: int


DEFAULT_IMAGE = Image(f"/_partlet/{LOGO_PATH}", "Partlet logo", 256, 256)


def _png_size(data: bytes) -> tuple[int, int] | None:
    """Check bounded PNG framing and CRCs without inflating exported data."""
    if len(data) > 5 * 1024 * 1024 or not data.startswith(
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
    ):
        return None
    offset = 8
    pixels = False
    while offset + 12 <= len(data):
        length, kind = struct.unpack_from(">I4s", data, offset)
        end = offset + 8 + length
        if (
            end + 4 > len(data)
            or zlib.crc32(data[offset + 4 : end])
            != struct.unpack_from(">I", data, end)[0]
        ):
            return None
        offset = end + 4
        if kind == b"IDAT" and length:
            pixels = True
        if kind == b"IEND":
            width, height = struct.unpack_from(">II", data, 16)
            if (
                pixels
                and not length
                and offset == len(data)
                and 0 < width <= 4096
                and 0 < height <= 4096
            ):
                return width, height
            return None
    return None


def project_image(
    project: Project, entries: list[FileEntry], identity: SiteIdentity | None
) -> tuple[Image, bytes]:
    """Use a committed preview when supplied. Never follow links or decode user artwork."""
    candidates = (CARD_NAME, f"assets/{CARD_NAME}")
    files = {e.path: e for e in entries if e.path in candidates and not e.is_symlink}
    path = f"{project.url}/{CARD_NAME}"
    alt = f"{project.name} repository"
    for candidate in candidates:
        entry = files.get(candidate)
        if entry and (size := _png_size(entry.data)):
            return Image(path, alt, *size), entry.data
    return Image(path, alt, *CARD_SIZE), render_card(project, identity)


@dataclass(frozen=True)
class LinkPreview:
    title: str
    description: str
    url: str
    image_url: str


def link_preview(page: IndexPage | TreePage | BlobPage, image: Image) -> LinkPreview:
    if isinstance(page, IndexPage):
        description = (
            page.identity.tagline.strip()
            or "Browse and clone the published Git repositories."
        )
        url = page.url or "/"
        return LinkPreview(
            page.identity.name, description, url, url.rstrip("/") + image.path
        )

    project = page.project
    base = project.clone_url.removesuffix(project.url)
    if isinstance(page, BlobPage):
        path, url = page.entry.path, page.entry.url
        fallback = f"View or download this file from {project.name}."
    else:
        path, url = page.path, page.breadcrumbs[-1].url
        fallback = (
            f"Browse this directory in {project.name}."
            if path
            else f"Browse, clone or download the {project.name} Git repository."
        )
    title = f"{project.name}/{path}" if path else project.name
    return LinkPreview(
        title, project.description.strip() or fallback, base + url, base + image.path
    )
