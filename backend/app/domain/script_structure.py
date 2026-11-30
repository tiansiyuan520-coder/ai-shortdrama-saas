from __future__ import annotations

from enum import StrEnum


class ScriptFormatTier(StrEnum):
    PLAIN_TEXT = "PLAIN_TEXT"
    STRUCTURED = "STRUCTURED"


class ScriptBlockType(StrEnum):
    ACTION = "ACTION"
    DIALOGUE = "DIALOGUE"
    NARRATION = "NARRATION"
    VOICE_OVER = "VOICE_OVER"
    TRANSITION = "TRANSITION"
    SFX = "SFX"
    NOTE = "NOTE"


class ScriptLineType(StrEnum):
    DIALOGUE = "DIALOGUE"
    ACTION = "ACTION"
    NARRATION = "NARRATION"
    VOICE_OVER = "VOICE_OVER"
    OTHER = "OTHER"


class StoryRuleType(StrEnum):
    WORLD = "WORLD"
    NARRATIVE = "NARRATIVE"
    TONE = "TONE"
    CONTINUITY = "CONTINUITY"
    LEGAL = "LEGAL"


class RelationshipDirection(StrEnum):
    DIRECTED = "DIRECTED"
    BIDIRECTIONAL = "BIDIRECTIONAL"


SCRIPT_BLOCK_TYPES = frozenset(item.value for item in ScriptBlockType)
SCRIPT_LINE_TYPES = frozenset(item.value for item in ScriptLineType)
STORY_RULE_TYPES = frozenset(item.value for item in StoryRuleType)
