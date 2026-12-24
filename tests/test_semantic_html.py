"""Parse the output contract independently of visual layout and whitespace."""

from html.parser import HTMLParser

from partlet.site.build import build_project
from partlet.site.models import SiteIdentity
from partlet.site.render import render_project, render_site_index
from partlet.site.tree import SIZE_CAP, FileEntry


class Document(HTMLParser):
    def __init__(self, data):
        super().__init__()
        self.elements = []
        self.feed(data.decode())

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))

    def find(self, tag):
        return [attrs for name, attrs in self.elements if name == tag]


def test_every_page_exposes_public_values_and_accessible_structure():
    stamp = "2026-11-05T09:07:03-07:00"
    revision = "exported-opaque-" + "ab" * 32
    project = build_project("foo", '<script>"&', revision, "https://example.com", stamp)
    unusual = "docs/" + "long-" * 20 + 'é <"&?#.py'
    entries = [
        FileEntry(
            "README.md", b"# Documentation\n\n[Source](code.py)\n<script>bad</script>"
        ),
        FileEntry("code.py", b"print('hello')\nprint('again')\n"),
        FileEntry("docs/README", b"Plain <script>content</script>"),
        FileEntry(unusual, b"x\n"),
        FileEntry("link", b'../<private>&"', True),
        FileEntry("binary", b"\0\xff"),
        FileEntry("oversized", b"x" * (SIZE_CAP + 1)),
        FileEntry("empty", b""),
    ]
    pages = render_project(project, entries)
    pages["site-index"] = render_site_index(
        "https://example.com",
        [
            {
                "name": project.name,
                "description": project.description,
                "tip": revision,
                "updated": stamp,
            }
        ],
        identity=SiteIdentity('Site <& "name">', '<Tag & "line">'),
    )
    for key, html in pages.items():
        if key.startswith("raw/") or key == "social-preview.png":
            continue
        doc = Document(html)
        kind = (
            "index"
            if key == "site-index"
            else "blob"
            if key.startswith("blob/")
            else "tree"
        )
        assert doc.find("html")[0]["data-partlet-page"] == kind
        assert doc.find("html")[0]["data-partlet-output-version"] == "1"
        assert len(doc.find("main")) == 1
        assert doc.find("h1")
        assert not doc.find("script")
        assert any(a.get("data-partlet-project") == "foo" for _, a in doc.elements)
        assert any(a.get("data-partlet-revision") == revision for a in doc.find("code"))
        assert doc.find("time")[0]["datetime"] == stamp
        for table in doc.find("table"):
            assert table.get("aria-label")
            assert all(a.get("scope") == "col" for a in doc.find("th"))
            assert doc.find("th")
        if kind != "index":
            assert doc.find("nav")[0]["aria-label"] == "Breadcrumb"
        if kind == "blob":
            entry = next(e for e in entries if e.path == key[5:])
            attrs = next(a for _, a in doc.elements if "data-partlet-path" in a)
            assert attrs["data-partlet-path"] == entry.path
            assert attrs["data-partlet-entry-kind"] == (
                "symlink" if entry.is_symlink else "file"
            )
            assert doc.find("data")[0]["value"] == str(len(entry.data))
            assert any("/raw/" in a.get("href", "") for a in doc.find("a"))
    root = Document(pages["index.html"])
    assert not any(a.get("class") == "brand-mark" for _, a in root.elements)
    assert not any(a.get("class") == "home-link" for _, a in root.elements)
    assert b"Site &lt;&amp; &#34;name&#34;&gt;" in pages["site-index"]
    assert b"&lt;Tag &amp; &#34;line&#34;&gt;" in pages["site-index"]
    assert b'href="https://github.com/vhata/partlet"' in pages["site-index"]
    assert b"Public repositories" not in pages["site-index"]
    assert b"Browse the code" not in pages["site-index"]
    assert any(
        a.get("data-partlet-entry-kind") == "directory"
        and a["data-partlet-path"] == "docs"
        for a in root.find("tr")
    )
    source = Document(pages["blob/code.py"])
    assert any(a.get("id") == "L-2" for a in source.find("a"))
    assert b'href="/foo/blob/code.py"' in pages["index.html"]
    assert (
        b"Plain &lt;script&gt;content&lt;/script&gt;" in pages["tree/docs/index.html"]
    )
    assert pages["raw/link"] == b'../<private>&"'


def preview_tags(html):
    doc = Document(html.split(b"</head>")[0])
    assert not doc.find("script")
    tags = {
        attrs.get("property") or attrs["name"]: attrs["content"]
        for attrs in doc.find("meta")
        if "content" in attrs
    }
    assert tags["og:type"] == "website"
    assert tags["og:description"] == tags["description"] == tags["twitter:description"]
    assert tags["description"].strip()
    assert tags["og:title"] == tags["twitter:title"]
    assert tags["og:image"] == tags["twitter:image"]
    assert tags["og:image:alt"] == tags["twitter:image:alt"]
    assert tags["og:image:type"] == "image/png"
    assert [
        link["href"] for link in doc.find("link") if link["rel"] == "canonical"
    ] == [tags["og:url"]]
    return tags


def test_shared_pages_have_distinct_public_urls_and_escaped_previews():
    site = SiteIdentity('Salt & "Pepper"', "Tools & toys")
    base = "https://code.example:8443/pub/"
    summary = 'Get "results" & stay <safe>"><script>bad()</script>'
    project = build_project("tool", summary, "ab" * 20, base, "2026-11-05T09:07:03Z")
    path = "my docs/é?#%.txt"
    pages = render_project(project, [FileEntry(path, b"file body")], identity=site)
    for key, title, url in (
        ("index.html", "tool", "tool"),
        ("tree/my docs/index.html", "tool/my docs", "tool/tree/my%20docs"),
        ("blob/" + path, "tool/" + path, "tool/blob/my%20docs/%C3%A9%3F%23%25.txt"),
    ):
        tags = preview_tags(pages[key])
        assert tags["og:title"] == title
        assert tags["og:site_name"] == site.name
        assert tags["og:description"] == summary
        assert tags["og:url"] == base + url
        assert tags["og:image"].startswith(base)
        assert "file body" not in str(tags)

    home = preview_tags(render_site_index(base, [], identity=site))
    assert home["og:title"] == home["og:site_name"] == site.name
    assert home["og:description"] == site.tagline
    assert home["og:url"] == base
    assert home["og:image"].startswith(base + "_partlet/themes/")
    assert preview_tags(render_site_index(base, []))["og:title"] == "code.example"


def test_default_card_is_a_wide_project_specific_png():
    from dataclasses import replace
    from io import BytesIO

    from PIL import Image

    project = build_project(
        "sample", "", "a" * 40, "https://code.example", "2026-11-05T09:07:03Z"
    )
    pages = render_project(project, [FileEntry("src/main.py", b"hello")])
    for path in ("index.html", "tree/src/index.html", "blob/src/main.py"):
        tags = preview_tags(pages[path])
        assert tags["og:image"] == "https://code.example/sample/social-preview.png"
        assert tags["twitter:card"] == "summary_large_image"
        assert (tags["og:image:width"], tags["og:image:height"]) == ("1280", "640")
    png = pages["social-preview.png"]
    with Image.open(BytesIO(png)) as card:
        assert card.format == "PNG" and card.size == (1280, 640)
        card.verify()
    assert png == render_project(project, [])["social-preview.png"]
    assert (
        png
        != render_project(replace(project, name="something-else"), [])[
            "social-preview.png"
        ]
    )
    punctuation = replace(project, description="It’s a café — details.")
    assert render_project(punctuation, [])["social-preview.png"] != png
    unicode_project = replace(project, description="日本語 🌲")
    assert (
        preview_tags(render_project(unicode_project, [])["index.html"])["description"]
        == "日本語 🌲"
    )


def test_exported_artwork_precedence_and_fallback():
    from partlet.site.social import LOGO

    project = build_project(
        "foo", "Tools", "a" * 40, "https://code.example", "2026-11-05T09:07:03Z"
    )
    name = "social-preview.png"
    custom = FileEntry("assets/" + name, LOGO)
    original = render_project(project, [custom])
    assert original[name] == original["raw/assets/" + name] == LOGO
    tags = preview_tags(original["index.html"])
    assert tags["twitter:card"] == "summary"
    assert tags["og:image:width"] == tags["og:image:height"] == "256"
    generated = render_project(project, [])[name]
    assert (
        render_project(project, [custom, FileEntry(name, generated)])[name] == generated
    )
    assert (
        render_project(project, [FileEntry(name, LOGO, is_symlink=True)])[name]
        == generated
    )
    for data in (
        b"<svg>",
        LOGO[:32],
        LOGO[:33] + LOGO[-12:],
        LOGO[:-20] + bytes(8) + LOGO[-12:],
        b"",
    ):
        pages = render_project(project, [FileEntry(name, data)])
        assert pages[name] == generated
        assert pages["raw/" + name] == data
