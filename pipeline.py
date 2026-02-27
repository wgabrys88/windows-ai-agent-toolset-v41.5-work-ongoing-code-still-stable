from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from typing import Any


@dataclass
class PipelineResult:
    ghosts: list[dict[str, Any]] = field(default_factory=list)
    actions: list[dict[str, Any]] = field(default_factory=list)
    heat: list[dict[str, Any]] = field(default_factory=list)
    next_turn: str = ""
    raw_display: dict[str, Any] = field(default_factory=dict)

_OBS_M: str = "OBSERVATION:"
_REG_M: str = "REGIONS_JSON:"
_ACT_M: str = "ACTIONS_JSON:"


def _strip_outer_code_fence(text: str) -> str:
    t: str = text.strip()
    if not t.startswith("```"):
        return t
    nl: int = t.find("\n")
    end: int = t.rfind("```")
    if nl == -1 or end == -1 or end <= nl:
        return t
    return t[nl + 1:end].strip()


def _section_bounds(text: str) -> tuple[int, int, int] | None:
    u: str = text.upper()
    i1: int = u.find(_OBS_M)
    i2: int = u.find(_REG_M)
    i3: int = u.find(_ACT_M)
    if i1 == -1 or i2 == -1 or i3 == -1:
        return None
    if not (i1 < i2 < i3):
        return None
    return i1, i2, i3


def _extract_json_array(block: str) -> list[Any]:
    s: str = block.strip()
    b: int = s.find("[")
    e: int = s.rfind("]")
    if b == -1 or e == -1 or e < b:
        return []
    try:
        obj: Any = json.loads(s[b:e + 1])
    except Exception:
        return []
    return obj if isinstance(obj, list) else []


def _clamp(v: Any) -> int:
    try:
        n: int = int(float(v))
    except (ValueError, TypeError):
        return 0
    return max(0, min(1000, n))


def _parse_regions(raw: list[Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for r in raw:
        if not isinstance(r, dict):
            continue
        coords: Any = r.get("bbox_2d")
        if not isinstance(coords, list) or len(coords) != 4:
            continue
        x1: int = _clamp(coords[0])
        y1: int = _clamp(coords[1])
        x2: int = _clamp(coords[2])
        y2: int = _clamp(coords[3])
        if x2 <= x1:
            x2 = min(1000, x1 + 1)
        if y2 <= y1:
            y2 = min(1000, y1 + 1)
        out.append({
            "bbox_2d": [x1, y1, x2, y2],
            "label": str(r.get("label", "")),
        })
    return out

def _parse_actions(raw: list[Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for a in raw:
        if not isinstance(a, dict):
            continue
        coords: Any = a.get("bbox_2d")
        if not isinstance(coords, list) or len(coords) != 4:
            continue
        action_type: str = str(a.get("type", "")).strip().lower()
        if not action_type:
            continue
        x1: int = _clamp(coords[0])
        y1: int = _clamp(coords[1])
        x2: int = _clamp(coords[2])
        y2: int = _clamp(coords[3])
        if x2 <= x1:
            x2 = min(1000, x1 + 1)
        if y2 <= y1:
            y2 = min(1000, y1 + 1)
        out.append({
            "type": action_type,
            "bbox_2d": [x1, y1, x2, y2],
            "params": str(a.get("params", "")),
        })
    return out

def _build_heat(actions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    heat: list[dict[str, Any]] = []
    drag_start: list[int] | None = None
    for a in actions:
        entry: dict[str, Any] = {"type": a["type"], "bbox_2d": list(a["bbox_2d"])}
        if a["type"] == "drag_start":
            c: list[int] = a["bbox_2d"]
            drag_start = [(c[0] + c[2]) // 2, (c[1] + c[3]) // 2]
        elif a["type"] == "drag_end" and drag_start is not None:
            entry["drag_start"] = drag_start
            drag_start = None
        heat.append(entry)
    return heat


def _build_display(obs: str, regions: list[dict[str, Any]], actions: list[dict[str, Any]]) -> dict[str, Any]:
    return {"observation": obs, "regions": regions, "actions": actions}


def process(raw: str) -> PipelineResult:
    raw = _strip_outer_code_fence(raw)
    raw = raw.strip()
    if not raw:
        return PipelineResult(next_turn="")

    bounds = _section_bounds(raw)
    if not bounds:
        # Strict mode: if the model didn't follow the 3-section contract,
        # treat the entire text as observation and execute nothing.
        return PipelineResult(next_turn=raw, raw_display=_build_display(raw, [], []))

    i1, i2, i3 = bounds
    obs: str = raw[i1 + len(_OBS_M):i2].strip()
    regions_block: str = raw[i2 + len(_REG_M):i3]
    actions_block: str = raw[i3 + len(_ACT_M):]

    regions_raw: list[Any] = _extract_json_array(regions_block)
    actions_raw: list[Any] = _extract_json_array(actions_block)

    regions: list[dict[str, Any]] = _parse_regions(regions_raw)
    actions: list[dict[str, Any]] = _parse_actions(actions_raw)
    heat: list[dict[str, Any]] = _build_heat(actions)
    return PipelineResult(ghosts=regions, actions=actions, heat=heat, next_turn=obs, raw_display=_build_display(obs, regions, actions))


def to_json(result: PipelineResult) -> str:
    return json.dumps({
        "ghosts": result.ghosts,
        "actions": result.actions,
        "heat": result.heat,
        "next_turn": result.next_turn,
        "raw_display": result.raw_display,
    }, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    input_text: str = open(sys.argv[1], encoding="utf-8").read() if len(sys.argv) > 1 else sys.stdin.read()
    print(to_json(process(input_text)))
