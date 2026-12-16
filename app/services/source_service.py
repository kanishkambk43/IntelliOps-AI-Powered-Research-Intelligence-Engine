
from urllib.parse import urlparse, parse_qs, unquote


def clean_source_url(url: str) -> str:
    """
    Return a usable HTTP(S) source URL.

    Reject unresolved redirect paths and unsupported schemes.
    """

    if not isinstance(url, str):
        return ""

    url = url.strip()

    if not url:
        return ""

    # Reject unresolved search-provider redirects.
    if url.startswith("/go/"):
        return ""

    parsed = urlparse(url)

    if parsed.scheme not in ("http", "https"):
        return ""

    if not parsed.hostname:
        return ""

    # Some redirect links contain an original URL
    # inside a query parameter.
    query_params = parse_qs(parsed.query)

    if parsed.path.startswith("/go/"):
        for key in ("url", "target", "redirect", "u"):
            values = query_params.get(key, [])

            if values:
                original = unquote(values[0])

                if original != url:
                    return clean_source_url(original)

        return ""

    return url


def normalize_search_results(results: list) -> list:
    """
    Normalize MCP search results and clean URLs.
    """

    normalized = []

    for item in results:
        if not isinstance(item, dict):
            continue

        raw_url = item.get("url") or item.get("href") or ""

        normalized.append({
            "title": item.get("title", ""),
            "url": clean_source_url(raw_url),
            "snippet": item.get("snippet") or item.get("body") or "",
        })

    return normalized
