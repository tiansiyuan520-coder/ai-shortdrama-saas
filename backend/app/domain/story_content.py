from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from hashlib import sha256

SOURCE_TEXT_MAX_BYTES = 10 * 1024 * 1024
SOURCE_NORMALIZER_VERSION = "source-nfc-lf-v1"
SOURCE_PARSER_VERSION = "paragraphs-v1"
SOURCE_KINDS = frozenset({"IDEA", "PLAIN_TEXT", "MARKDOWN"})
ANCHOR_CONTEXT_CODEPOINTS = 64
ANCHOR_SNIPPET_CODEPOINTS = 320
_PARAGRAPH_SEPARATOR = re.compile(r"\n[ \t]*\n+")


def normalize_source_text(text: str) -> str:
    """Normalize line endings and Unicode without trimming source whitespace."""

    lf_text = text.replace("\r\n", "\n").replace("\r", "\n")
    return unicodedata.normalize("NFC", lf_text)


def source_content_digest(text: str) -> str:
    normalized = normalize_source_text(text)
    return sha256(normalized.encode("utf-8")).hexdigest()


def codepoint_slice(text: str, start_codepoint: int, end_codepoint: int) -> str:
    """Slice a Python/Unicode code point half-open range [start, end)."""

    if start_codepoint < 0 or end_codepoint <= start_codepoint:
        raise ValueError("invalid code point range")
    # Python string indexes count Unicode code points rather than UTF-16 code units.
    return text[start_codepoint:end_codepoint]


def utf16_index_to_codepoint(text: str, utf16_index: int) -> int:
    """Convert a JavaScript UTF-16 index to a backend Unicode code point index."""

    if utf16_index < 0 or utf16_index > len(text.encode("utf-16-le")) // 2:
        raise ValueError("UTF-16 index out of range")
    return len(text.encode("utf-16-le")[: utf16_index * 2].decode("utf-16-le"))


def codepoint_index_to_utf16(text: str, codepoint_index: int) -> int:
    """Convert a backend Unicode code point index to a JavaScript UTF-16 index."""

    if codepoint_index < 0 or codepoint_index > len(text):
        raise ValueError("code point index out of range")
    return len(text[:codepoint_index].encode("utf-16-le")) // 2


def _digest(value: str) -> str:
    return sha256(value.encode("utf-8")).hexdigest()


def _anchor_context(text: str, start: int, end: int) -> tuple[str, str, str]:
    paragraph = text[start:end]
    snippet = paragraph
    if len(snippet) > ANCHOR_SNIPPET_CODEPOINTS:
        snippet = snippet[: ANCHOR_SNIPPET_CODEPOINTS - 1] + "…"
    prefix = text[max(0, start - ANCHOR_CONTEXT_CODEPOINTS) : start]
    suffix = text[end : min(len(text), end + ANCHOR_CONTEXT_CODEPOINTS)]
    return snippet, _digest(prefix), _digest(suffix)


@dataclass(frozen=True, slots=True)
class ParagraphAnchor:
    paragraph_index: int
    paragraph_path: str
    start_codepoint: int
    end_codepoint: int
    snippet: str
    anchor_digest: str
    prefix_hash: str
    suffix_hash: str


def build_paragraph_anchors(text: str) -> list[ParagraphAnchor]:
    """Build immutable paragraph anchors from already normalized source text."""

    ranges: list[tuple[int, int]] = []
    cursor = 0
    for separator in _PARAGRAPH_SEPARATOR.finditer(text):
        ranges.append((cursor, separator.start()))
        cursor = separator.end()
    ranges.append((cursor, len(text)))

    anchors: list[ParagraphAnchor] = []
    for start, end in ranges:
        if start >= end or not text[start:end].strip():
            continue
        snippet, prefix_hash, suffix_hash = _anchor_context(text, start, end)
        paragraph_index = len(anchors)
        anchors.append(
            ParagraphAnchor(
                paragraph_index=paragraph_index,
                paragraph_path=f"p{paragraph_index + 1}",
                start_codepoint=start,
                end_codepoint=end,
                snippet=snippet,
                anchor_digest=_digest(text[start:end]),
                prefix_hash=prefix_hash,
                suffix_hash=suffix_hash,
            )
        )
    return anchors


def source_anchor_is_valid(
    text: str,
    *,
    start_codepoint: int,
    end_codepoint: int,
    snippet: str,
    anchor_digest: str,
    prefix_hash: str,
    suffix_hash: str,
) -> bool:
    try:
        expected_snippet, expected_prefix, expected_suffix = _anchor_context(
            text,
            start_codepoint,
            end_codepoint,
        )
        expected_digest = _digest(codepoint_slice(text, start_codepoint, end_codepoint))
    except (IndexError, ValueError):
        return False
    return (
        snippet == expected_snippet
        and anchor_digest == expected_digest
        and prefix_hash == expected_prefix
        and suffix_hash == expected_suffix
    )
