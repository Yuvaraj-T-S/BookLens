"""Stage 5: Book identification via Google Books API and Open Library API."""

from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any, Dict, List, Optional
import urllib.parse

import httpx


@dataclass
class IdentifiedBookResult:
    matched: bool
    certainty: str  # "exact_isbn" | "high_title_match" | "uncertain" | "unmatched"
    source: str     # "google_books" | "open_library" | "ocr_only"
    title: str
    author: str
    publisher: str
    isbn: Optional[str]
    description: str
    subject_hints: List[str] = field(default_factory=list)
    cover_image_url: str = ""
    match_score: float = 0.0
    requires_manual_verification: bool = True
    warnings: List[str] = field(default_factory=list)


def _text_similarity(a: str, b: str) -> float:
    a_clean = " ".join(a.lower().split())
    b_clean = " ".join(b.lower().split())
    if not a_clean or not b_clean:
        return 0.0
    return SequenceMatcher(None, a_clean, b_clean).ratio()


def _query_google_books(
    client: httpx.Client, *, isbn: Optional[str], title: str, author: str
) -> tuple[Optional[Dict[str, Any]], Optional[str]]:
    if isbn:
        query = f"isbn:{isbn}"
    elif title:
        parts = [f"intitle:{title}"]
        if author:
            parts.append(f"inauthor:{author}")
        query = "+".join(parts)
    else:
        return None, None

    url = f"https://www.googleapis.com/books/v1/volumes?q={urllib.parse.quote(query)}&maxResults=3"
    try:
        resp = client.get(url)
        resp.raise_for_status()
        data = resp.json()
        items = data.get("items") or []
        if not items:
            return None, None

        # Pick best matching volume
        best_item = items[0]
        if not isbn and title:
            best_item = max(
                items,
                key=lambda item: _text_similarity(
                    title, item.get("volumeInfo", {}).get("title", "")
                ),
            )
        vol = best_item.get("volumeInfo", {})
        identifiers = vol.get("industryIdentifiers") or []
        found_isbn = isbn
        for ident in identifiers:
            if ident.get("type") == "ISBN_13":
                found_isbn = ident.get("identifier")
                break
        if not found_isbn and identifiers:
            found_isbn = identifiers[0].get("identifier")

        image_links = vol.get("imageLinks") or {}
        cover = image_links.get("thumbnail") or image_links.get("smallThumbnail") or ""
        return {
            "source": "google_books",
            "title": vol.get("title", ""),
            "author": ", ".join(vol.get("authors") or []),
            "publisher": vol.get("publisher", ""),
            "isbn": found_isbn,
            "description": vol.get("description", ""),
            "subject_hints": vol.get("categories") or [],
            "cover_image_url": cover,
        }, None
    except Exception as exc:
        return None, f"Google Books API lookup failed: {exc}"


def _query_open_library(
    client: httpx.Client, *, isbn: Optional[str], title: str, author: str
) -> tuple[Optional[Dict[str, Any]], Optional[str]]:
    try:
        if isbn:
            url = (
                f"https://openlibrary.org/api/books?bibkeys=ISBN:{urllib.parse.quote(isbn)}"
                "&format=json&jscmd=data"
            )
            resp = client.get(url)
            resp.raise_for_status()
            payload = resp.json()
            entry = payload.get(f"ISBN:{isbn}")
            if entry:
                authors = [a.get("name", "") for a in entry.get("authors") or [] if a.get("name")]
                publishers = [
                    p.get("name", "") for p in entry.get("publishers") or [] if p.get("name")
                ]
                subjects = [
                    s.get("name", "") for s in (entry.get("subjects") or [])[:5] if s.get("name")
                ]
                cover = (entry.get("cover") or {}).get("medium") or ""
                return {
                    "source": "open_library",
                    "title": entry.get("title", ""),
                    "author": ", ".join(authors),
                    "publisher": publishers[0] if publishers else "",
                    "isbn": isbn,
                    "description": "",
                    "subject_hints": subjects,
                    "cover_image_url": cover,
                }, None

        if title:
            params = {"title": title, "limit": 3}
            if author:
                params["author"] = author
            resp = client.get("https://openlibrary.org/search.json", params=params)
            resp.raise_for_status()
            docs = resp.json().get("docs") or []
            if docs:
                best = max(
                    docs,
                    key=lambda d: _text_similarity(title, d.get("title", "")),
                )
                isbns = best.get("isbn") or []
                return {
                    "source": "open_library",
                    "title": best.get("title", ""),
                    "author": ", ".join((best.get("author_name") or [])[:3]),
                    "publisher": (best.get("publisher") or [""])[0],
                    "isbn": isbns[0] if isbns else isbn,
                    "description": "",
                    "subject_hints": (best.get("subject") or [])[:5],
                    "cover_image_url": "",
                }, None

        return None, None
    except Exception as exc:
        return None, f"Open Library API lookup failed: {exc}"


def identify_book_from_metadata(
    *,
    title: str,
    author: str,
    publisher: str,
    isbn: Optional[str],
    timeout_seconds: float = 6.0,
) -> IdentifiedBookResult:
    """
    Verify and enrich extracted cover metadata using Google Books API and Open Library API.
    ISBN is preferred; falls back to Title + Author matching.
    Uncertain matches are flagged for manual operator verification rather than trusted blindly.
    """
    warnings: List[str] = []

    if not isbn and not title:
        return IdentifiedBookResult(
            matched=False,
            certainty="unmatched",
            source="ocr_only",
            title="",
            author=author,
            publisher=publisher,
            isbn=None,
            description="",
            match_score=0.0,
            requires_manual_verification=True,
            warnings=["Insufficient OCR text (neither ISBN nor title detected) for external book identification."],
        )

    gb_result: Optional[Dict[str, Any]] = None
    ol_result: Optional[Dict[str, Any]] = None

    with httpx.Client(timeout=timeout_seconds, follow_redirects=True) as client:
        gb_result, gb_err = _query_google_books(
            client, isbn=isbn, title=title, author=author
        )
        if gb_err:
            warnings.append(gb_err)

        # Query Open Library if ISBN lookup on Google Books missed, or to enrich description/subjects
        if gb_result is None or not gb_result.get("subject_hints"):
            ol_result, ol_err = _query_open_library(
                client, isbn=isbn, title=title, author=author
            )
            if ol_err:
                warnings.append(ol_err)

    chosen = gb_result or ol_result
    if chosen is None:
        return IdentifiedBookResult(
            matched=False,
            certainty="unmatched",
            source="ocr_only",
            title=title,
            author=author,
            publisher=publisher,
            isbn=isbn,
            description="",
            match_score=0.0,
            requires_manual_verification=True,
            warnings=warnings + ["No matching record returned by Google Books or Open Library; using OCR-extracted fields."],
        )

    # Evaluate match certainty honestly
    api_title = chosen.get("title") or ""
    similarity = _text_similarity(title, api_title) if title and api_title else (0.95 if isbn else 0.0)

    if isbn:
        certainty = "exact_isbn"
        match_score = round(max(0.92, similarity), 4)
        requires_manual = False
    elif similarity >= 0.72:
        certainty = "high_title_match"
        match_score = round(similarity, 4)
        requires_manual = True  # Title/author match without ISBN should still be verified by operator
    else:
        certainty = "uncertain"
        match_score = round(similarity, 4)
        requires_manual = True
        warnings.append(
            f"External API match '{api_title}' has low similarity ({similarity:.2f}) to OCR title '{title}'. Verify manually."
        )

    # If uncertain without ISBN, do NOT overwrite OCR title blindly—prefer OCR title and warn operator
    final_title = api_title if certainty in ("exact_isbn", "high_title_match") and api_title else (title or api_title)
    final_author = chosen.get("author") or author if certainty != "uncertain" else (author or chosen.get("author") or "")
    final_publisher = chosen.get("publisher") or publisher if certainty != "uncertain" else (publisher or chosen.get("publisher") or "")

    return IdentifiedBookResult(
        matched=certainty != "uncertain",
        certainty=certainty,
        source=str(chosen.get("source", "google_books")),
        title=final_title,
        author=final_author,
        publisher=final_publisher,
        isbn=chosen.get("isbn") or isbn,
        description=chosen.get("description") or "",
        subject_hints=list(chosen.get("subject_hints") or []),
        cover_image_url=str(chosen.get("cover_image_url") or ""),
        match_score=match_score,
        requires_manual_verification=requires_manual,
        warnings=warnings,
    )
