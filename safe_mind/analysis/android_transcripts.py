import json
from dataclasses import dataclass, field
from datetime import datetime
from uuid import NAMESPACE_URL, uuid5

from safe_mind.privacy.redactor import redact_text

SPEAKERS = {"user": "Child", "assistant": "Assistant"}


@dataclass(frozen=True)
class CapturedTurn:
    occurred_at: datetime
    source: str | None
    sender: str | None
    text: str = field(repr=False)

    @classmethod
    def from_message(
        cls, occurred_at: datetime, source: str | None, sender: str | None, text: str,
    ) -> "CapturedTurn":
        # Redact the entire turn before it is split, so a cut cannot expose part of a match.
        return cls(occurred_at, source, sender, redact_text(text).redacted_text)

    def line(self, start: int, end: int) -> str:
        speaker = SPEAKERS.get(self.sender, "Unknown")
        return f"{speaker}: {json.dumps(self.text[start:end], ensure_ascii=False)}\n"


@dataclass(frozen=True)
class AnalysisUnit:
    occurred_at: datetime
    members: list[dict]
    transcript: str = field(repr=False)

    @property
    def event_id(self) -> str:
        return _unit_id(self.members, self.transcript)


def _unit_id(members: list[dict], transcript: str) -> str:
    # A replay must reproduce the original redacted input as well as its member IDs.
    name = "safe-mind:android-unit:" + json.dumps(members, sort_keys=True) + transcript
    return str(uuid5(NAMESPACE_URL, name))


def _byte_length(value: str) -> int:
    # One token per UTF-8 byte is a conservative estimate for byte-based tokenization.
    return len(value.encode("utf-8"))


def _fitting_end(turn: CapturedTurn, start: int, budget: int) -> int:
    low, high = start + 1, len(turn.text)
    while low <= high:
        mid = (low + high) // 2
        if _byte_length(turn.line(start, mid)) <= budget:
            low = mid + 1
        else:
            high = mid - 1
    return high


def group_turns(turns: dict[str, CapturedTurn], budget: int) -> list[AnalysisUnit]:
    groups: dict[tuple, list[tuple[str, CapturedTurn]]] = {}
    order = {key: index for index, key in enumerate(turns)}
    for key, turn in sorted(turns.items(), key=lambda item: item[1].occurred_at):
        groups.setdefault((turn.source, turn.occurred_at.date()), []).append((key, turn))
    units = []
    for group in groups.values():
        members, lines, used = [], [], 0
        for key, turn in group:
            size = len(turn.text)
            start = 0
            while True:
                line = turn.line(start, size)
                line_size = _byte_length(line)
                if members and used + line_size > budget:
                    units.append(AnalysisUnit(turns[members[0]["id"]].occurred_at, members, "".join(lines)))
                    members, lines, used = [], [], 0
                if line_size > budget:
                    end = _fitting_end(turn, start, budget)
                    if end <= start:
                        raise ValueError("Transcript budget cannot fit one character.")
                    line = turn.line(start, end)
                    line_size = _byte_length(line)
                else:
                    end = size
                members.append({"id": key, "start": start, "end": end, "size": size})
                lines.append(line)
                used += line_size
                if end == size:
                    break
                start = end
        if members:
            units.append(AnalysisUnit(turns[members[0]["id"]].occurred_at, members, "".join(lines)))
    return sorted(units, key=lambda unit: (unit.occurred_at, order[unit.members[0]["id"]]))


def rebuild_unit(
    event_id: str, members: list[dict], turns: dict[str, CapturedTurn], budget: int,
) -> str | None:
    lines = []
    for member in members:
        turn = turns.get(member["id"])
        if turn is None or len(turn.text) != member["size"]:
            return None
        lines.append(turn.line(member["start"], member["end"]))
    transcript = "".join(lines)
    if _byte_length(transcript) > budget or _unit_id(members, transcript) != event_id:
        return None
    return transcript
