import pytest

from app.domain.story_content import (
    build_paragraph_anchors,
    codepoint_index_to_utf16,
    codepoint_slice,
    normalize_source_text,
    source_anchor_is_valid,
    source_content_digest,
    utf16_index_to_codepoint,
)


def test_source_normalization_and_digest_are_line_ending_independent() -> None:
    crlf = "第一段\r\n\r\n第二段\r\n"
    lf = "第一段\n\n第二段\n"
    assert normalize_source_text(crlf) == lf
    assert source_content_digest(crlf) == source_content_digest(lf)
    assert normalize_source_text(" \n正文\n ") == " \n正文\n "


def test_source_normalization_uses_nfc() -> None:
    decomposed = "e\u0301"
    composed = "é"
    assert normalize_source_text(decomposed) == composed
    assert source_content_digest(decomposed) == source_content_digest(composed)


def test_paragraph_anchors_use_half_open_codepoint_ranges() -> None:
    text = "第一段\n\n第二段\n\nemoji😀结尾"
    anchors = build_paragraph_anchors(text)
    assert [anchor.paragraph_index for anchor in anchors] == [0, 1, 2]
    assert [anchor.paragraph_path for anchor in anchors] == ["p1", "p2", "p3"]
    for anchor in anchors:
        assert codepoint_slice(text, anchor.start_codepoint, anchor.end_codepoint)
        assert source_anchor_is_valid(
            text,
            start_codepoint=anchor.start_codepoint,
            end_codepoint=anchor.end_codepoint,
            snippet=anchor.snippet,
            anchor_digest=anchor.anchor_digest,
            prefix_hash=anchor.prefix_hash,
            suffix_hash=anchor.suffix_hash,
        )
    assert anchors[2].end_codepoint == len(text)


def test_anchor_validation_does_not_relocate_tampered_ranges() -> None:
    text = "第一段\n\n第二段"
    anchor = build_paragraph_anchors(text)[1]
    assert not source_anchor_is_valid(
        text,
        start_codepoint=anchor.start_codepoint - 1,
        end_codepoint=anchor.end_codepoint,
        snippet=anchor.snippet,
        anchor_digest=anchor.anchor_digest,
        prefix_hash=anchor.prefix_hash,
        suffix_hash=anchor.suffix_hash,
    )


def test_utf16_and_codepoint_conversion_handles_emoji() -> None:
    text = "A😀B"
    assert codepoint_index_to_utf16(text, 2) == 3
    assert utf16_index_to_codepoint(text, 3) == 2
    with pytest.raises(UnicodeDecodeError):
        utf16_index_to_codepoint(text, 2)
