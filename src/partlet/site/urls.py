"""Root-relative URLs for project pages, served by the Worker."""

from urllib.parse import quote


def tree_url(project: str, directory: str) -> str:
    return f"/{project}" if not directory else f"/{project}/tree/{quote(directory)}"


def blob_url(project: str, path: str) -> str:
    return f"/{project}/blob/{quote(path)}"


def raw_url(project: str, path: str) -> str:
    return f"/{project}/raw/{quote(path)}"


def archive_url(project: str, fmt: str) -> str:
    return f"/{project}/archive/{project}.{fmt}"


def public_base_url(base_url: str) -> str:
    """Validate the public prefix used for clone and link preview URLs."""
    from urllib.parse import urlsplit

    try:
        parsed = urlsplit(base_url)
        # urlsplit defers port validation until this property is read.
        port = parsed.port
    except ValueError:
        raise ValueError("invalid base_url host or port") from None
    if (
        parsed.scheme not in ("http", "https")
        or not parsed.hostname
        or port == 0
        or parsed.username is not None
        or parsed.password is not None
        or "?" in base_url
        or "#" in base_url
        or any(c.isspace() or ord(c) < 32 or c == "\\" for c in base_url)
    ):
        raise ValueError(
            "base_url must be a public HTTP(S) URL without credentials, query or fragment"
        )
    return base_url.rstrip("/")


def clone_url(base_url: str, project: str) -> str:
    return public_base_url(base_url) + tree_url(project, "")
