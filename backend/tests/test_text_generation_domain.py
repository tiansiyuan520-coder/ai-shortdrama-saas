from app.application.text_generation import _diff, _payload_lines, _render_script_payload


def test_payload_lines_ignore_control_fields() -> None:
    payload = {
        "title": "第一集",
        "base_revision": 3,
        "make_current": True,
        "expected_current_version_id": "00000000-0000-0000-0000-000000000000",
        "characters": [{"character_asset_id": "x", "ordinal": 0}],
        "sources": [{"source_version_id": "y", "ordinal": 0}],
    }
    lines = _payload_lines("EPISODE_OUTLINE", payload)
    assert lines == ["title: 第一集"]


def test_diff_reports_real_field_changes_only() -> None:
    previous = _payload_lines("EPISODE_OUTLINE", {"title": "第一集", "hook": "旧钩子"})
    current = _payload_lines("EPISODE_OUTLINE", {"title": "第一集", "hook": "新钩子"})
    diff = _diff(previous, current)
    assert "-hook: 旧钩子" in diff
    assert "+hook: 新钩子" in diff
    assert "base_revision" not in diff


def test_render_script_payload_decodes_escaped_line_breaks() -> None:
    rendered = _render_script_payload(
        {
            "title": "第一集",
            "summary": "",
            "content": "场景一 档案馆 夜 内\\n\\n苏晚：这份卷宗不对。\\n江临：所以呢？",
        }
    )
    content = str(rendered["content"])
    assert "\\n" not in content
    assert "场景一 档案馆 夜 内\n\n苏晚：这份卷宗不对。" in content
