
from urllib.parse import (
    urlparse,
    parse_qs,
    unquote,
    parse_qsl,
    urlencode,
    urlunparse,
)


# Phase 3.1: Clean source URLs
def clean_source_url(url: str) -> str:
    """
    Return a usable HTTP(S) source URL.
    Reject unresolved redirects and unsupported schemes.
    """

    if not isinstance(url, str):
        return ""

    url = url.strip()

    if not url:
        return ""

    if url.startswith("/go/"):
        return ""

    parsed = urlparse(url)

    if parsed.scheme not in ("http", "https"):
        return ""

    if not parsed.hostname:
        return ""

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


# Phase 3.1: Normalize search results
def normalize_search_results(results: list) -> list:
    """
    Convert search results into a standard format.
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


# Phase 3.2: Generate a comparison key
def canonicalize_url(url: str) -> str:
    """
    Standardize a URL for duplicate detection.
    """

    cleaned_url = clean_source_url(url)

    if not cleaned_url:
        return ""

    parsed = urlparse(cleaned_url)

    tracking_parameters = {
        "utm_source",
        "utm_medium",
        "utm_campaign",
        "utm_term",
        "utm_content",
        "utm_id",
        "gclid",
        "fbclid",
    }

    query_parameters = [
        (key, value)
        for key, value in parse_qsl(
            parsed.query,
            keep_blank_values=True
        )
        if key.lower() not in tracking_parameters
    ]

    query_parameters.sort()

    canonical_url = urlunparse((
        parsed.scheme.lower(),
        parsed.netloc.lower(),
        parsed.path or "/",
        parsed.params,
        urlencode(query_parameters),
        "",
    ))

    return canonical_url


# Phase 3.2: Remove duplicate sources
def deduplicate_sources(results: list[dict]) -> list[dict]:
    """
    Keep the first result for each unique URL.
    Preserve original result order.
    """

    seen = set()
    unique_results = []

    for result in results:
        if not isinstance(result, dict):
            continue

        url = result.get("url", "")
        canonical_url = canonicalize_url(url)

        # No usable URL: preserve the result.
        if not canonical_url:
            unique_results.append(result)
            continue

        # Skip sources we've already encountered.
        if canonical_url in seen:
            continue

        seen.add(canonical_url)
        unique_results.append(result)

    return unique_results
