"""Stage 4: Structured bibliographic metadata extraction from OCR lines."""

from dataclasses import dataclass
import re
from typing import List, Optional

from ml.ocr import OcrLine

KNOWN_PUBLISHERS = [
    "MIT Press",
    "The MIT Press",
    "Springer",
    "Springer Nature",
    "Pearson",
    "Pearson Education",
    "Addison-Wesley",
    "Pearson Addison-Wesley",
    "McGraw-Hill",
    "McGraw-Hill Education",
    "Cambridge University Press",
    "Oxford University Press",
    "Wiley",
    "John Wiley & Sons",
    "Cengage Learning",
    "Cengage",
    "Elsevier",
    "CRC Press",
    "O'Reilly",
    "Morgan Kaufmann",
    "Prentice Hall",
    "W. H. Freeman",
    "Princeton University Press",
    "PHI Learning",
    "Academic Press",
    "Packt",
    "S. Chand",
]

NOISE_LINE_PATTERNS = [
    re.compile(r"^\d+(st|nd|rd|th)?\s+edition$", re.IGNORECASE),
    re.compile(r"^(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)\s+edition$", re.IGNORECASE),
    re.compile(r"^(international|revised|global|indian|student|academic)\s+edition$", re.IGNORECASE),
    re.compile(r"^isbn", re.IGNORECASE),
    re.compile(r"^www\.", re.IGNORECASE),
    re.compile(r"^\$?\d+(\.\d{2})?$"),
]

PUBLISHER_HINT_RE = re.compile(
    r"\b(press|publishing|publications|publishers|education|academic|books)\b",
    re.IGNORECASE,
)

ISBN_CONTEXT_RE = re.compile(
    r"(?:ISBN(?:-1[03])?\s*[:#]?\s*)?((?:97[89][-\s]?)?(?:\d[-\s]?){9,12}[\dXx])",
    re.IGNORECASE,
)


@dataclass
class ExtractedMetadata:
    title: str
    author: str
    publisher: str
    isbn: Optional[str]
    edition: Optional[str]
    confidence: dict[str, float]


def is_valid_isbn10(digits: str) -> bool:
    if len(digits) != 10:
        return False
    total = 0
    for idx, ch in enumerate(digits[:9]):
        if not ch.isdigit():
            return False
        total += (10 - idx) * int(ch)
    last = digits[9].upper()
    if last == "X":
        total += 10
    elif last.isdigit():
        total += int(last)
    else:
        return False
    return total % 11 == 0


def is_valid_isbn13(digits: str) -> bool:
    if len(digits) != 13 or not digits.isdigit():
        return False
    if not (digits.startswith("978") or digits.startswith("979")):
        return False
    total = 0
    for idx, ch in enumerate(digits[:12]):
        weight = 1 if idx % 2 == 0 else 3
        total += weight * int(ch)
    check = (10 - (total % 10)) % 10
    return check == int(digits[12])


def normalize_isbn_candidate(raw: str) -> Optional[str]:
    cleaned = re.sub(r"[^0-9Xx]", "", raw).upper()
    if len(cleaned) == 13 and is_valid_isbn13(cleaned):
        return cleaned
    if len(cleaned) == 10 and is_valid_isbn10(cleaned):
        return cleaned
    return None


def extract_all_isbns(lines: List[OcrLine]) -> List[str]:
    """Extract all unique checksum-valid ISBN-13/ISBN-10 identifiers across OCR lines."""
    found: List[str] = []
    seen = set()

    for line in lines:
        text_to_scan = line.text
        if "isbn" in text_to_scan.lower():
            text_to_scan = (
                text_to_scan.replace("O", "0")
                .replace("o", "0")
                .replace("I", "1")
                .replace("l", "1")
            )
        for match in ISBN_CONTEXT_RE.finditer(text_to_scan):
            valid = normalize_isbn_candidate(match.group(1))
            if valid and valid not in seen:
                seen.add(valid)
                found.append(valid)

    joined = " \n ".join(line.text for line in lines)
    for match in ISBN_CONTEXT_RE.finditer(joined):
        valid = normalize_isbn_candidate(match.group(1))
        if valid and valid not in seen:
            seen.add(valid)
            found.append(valid)

    return found


def extract_isbn(lines: List[OcrLine]) -> Optional[str]:
    """Extract primary checksum-validated ISBN-13 or ISBN-10 from OCR lines."""
    isbns = extract_all_isbns(lines)
    return isbns[0] if isbns else None


def extract_publisher(lines: List[OcrLine]) -> tuple[str, float]:
    for line in lines:
        lower = line.text.lower()
        for pub in KNOWN_PUBLISHERS:
            if pub.lower() in lower:
                return pub, line.confidence

    for line in reversed(lines):
        if "isbn" in line.text.lower():
            continue
        if PUBLISHER_HINT_RE.search(line.text) and len(line.text.split()) <= 6:
            return line.text.strip(), round(line.confidence * 0.85, 4)

    return "", 0.0


def extract_edition(lines: List[OcrLine]) -> Optional[str]:
    for line in lines:
        if re.search(r"\b(edition|ed\.)\b", line.text, re.IGNORECASE):
            return line.text.strip()
    return None


def _is_noise_or_publisher(text: str, publisher: str) -> bool:
    if len(text) <= 2:
        return True
    if publisher and publisher.lower() in text.lower():
        return True
    if any(pat.match(text.strip()) for pat in NOISE_LINE_PATTERNS):
        return True
    if "isbn" in text.lower():
        return True
    return False


def extract_structured_metadata(lines: List[OcrLine]) -> ExtractedMetadata:
    """
    Organize OCR lines into structured book metadata using layout geometry (text height & y-order)
    and bibliographic heuristics. Leaves fields empty if not honestly detected.
    """
    if not lines:
        return ExtractedMetadata(
            title="",
            author="",
            publisher="",
            isbn=None,
            edition=None,
            confidence={"title": 0.0, "author": 0.0, "publisher": 0.0, "isbn": 0.0},
        )

    isbn = extract_isbn(lines)
    publisher, pub_conf = extract_publisher(lines)
    edition = extract_edition(lines)

    content_lines = [
        line for line in lines if not _is_noise_or_publisher(line.text, publisher)
    ]

    if not content_lines:
        return ExtractedMetadata(
            title="",
            author="",
            publisher=publisher,
            isbn=isbn,
            edition=edition,
            confidence={
                "title": 0.0,
                "author": 0.0,
                "publisher": pub_conf,
                "isbn": 0.99 if isbn else 0.0,
            },
        )

    max_height = max(line.height for line in content_lines) or 1.0

    # Lines with large font height (>= 62% of largest text) near top/upper-middle are title candidates
    title_candidates = [
        line
        for line in content_lines
        if line.height >= max_height * 0.62 and not line.text.lower().startswith("by ")
    ]

    if not title_candidates:
        title_candidates = [max(content_lines, key=lambda l: l.height)]

    # Group contiguous title lines (avoid pulling bottom author lines into title)
    title_candidates.sort(key=lambda l: l.y_center)
    selected_title_lines = [title_candidates[0]]
    for cand in title_candidates[1:]:
        prev = selected_title_lines[-1]
        if cand.y_center - prev.y_center <= max(prev.height * 2.4, 45):
            selected_title_lines.append(cand)
        elif len(selected_title_lines) < 2 and cand.height >= max_height * 0.75:
            selected_title_lines.append(cand)

    title_texts = {id(line) for line in selected_title_lines}
    title = " ".join(line.text for line in selected_title_lines).strip()
    title_conf = round(
        sum(l.confidence for l in selected_title_lines) / len(selected_title_lines), 4
    )

    # Author candidates: lines explicitly prefixed with 'by', or remaining smaller lines below title
    title_bottom_y = max(l.y_center for l in selected_title_lines)
    author_candidates: List[OcrLine] = []
    for line in content_lines:
        if id(line) in title_texts:
            continue
        if line.text.lower().startswith("by "):
            author_candidates.append(line)
        elif line.y_center > title_bottom_y and 2 <= len(line.text.split()) <= 10:
            # Avoid picking subtitle fragments right under huge title unless they look like names
            if "," in line.text or "&" in line.text or "•" in line.text or len(line.text.split()) <= 5:
                author_candidates.append(line)

    author = ""
    author_conf = 0.0
    if author_candidates:
        # Prefer explicit 'by ...' or the most prominent post-title name line
        explicit_by = [l for l in author_candidates if l.text.lower().startswith("by ")]
        chosen_author_lines = explicit_by[:1] if explicit_by else author_candidates[:2]
        author = ", ".join(
            re.sub(r"^by\s+", "", l.text, flags=re.IGNORECASE).strip()
            for l in chosen_author_lines
        )
        author_conf = round(
            sum(l.confidence for l in chosen_author_lines) / len(chosen_author_lines), 4
        )

    return ExtractedMetadata(
        title=title,
        author=author,
        publisher=publisher,
        isbn=isbn,
        edition=edition,
        confidence={
            "title": title_conf,
            "author": author_conf,
            "publisher": pub_conf,
            "isbn": 0.99 if isbn else 0.0,
        },
    )
