from __future__ import annotations

from dataclasses import dataclass, field

ASSIST_LEVELS = ("adaptive", "beginner", "intermediate", "advanced")
ASSIST_STYLES = ("auto", "friendly", "playful", "polite", "brief")


@dataclass(frozen=True, slots=True)
class AssistPreferences:
    interests: str = field(default="", repr=False)
    level: str = "adaptive"
    style: str = "auto"
    quiet_followup: bool = True

    def __post_init__(self) -> None:
        if self.level not in ASSIST_LEVELS or self.style not in ASSIST_STYLES:
            raise ValueError("Invalid reply level or style")
        if not isinstance(self.interests, str) or len(self.interests) > 200:
            raise ValueError("Reply interests must be at most 200 characters")
        if not isinstance(self.quiet_followup, bool):
            raise ValueError("Expected a boolean for quiet follow-ups")
