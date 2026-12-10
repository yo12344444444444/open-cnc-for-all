"""Rule-based feedback engine: thresholds in YAML, each finding cites its metric."""
from __future__ import annotations

import operator
import re
from dataclasses import asdict, dataclass
from typing import Any

SECTIONS = ["Driving", "Programming/Autonomous", "Robot design/mechanism", "Strategy"]
OPS = {"<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge, "==": operator.eq, "!=": operator.ne}
_PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_.]*)(?::([^}]*))?\}")


@dataclass
class Finding:
    rule_id: str
    section: str
    priority: int
    message: str
    advice: str
    metric: str
    value: Any
    threshold: Any
    op: str

    def cite(self) -> str:
        v = f"{self.value:.3g}" if isinstance(self.value, float) else str(self.value)
        t = f"{self.threshold:.3g}" if isinstance(self.threshold, float) else str(self.threshold)
        return f"`{self.metric}` = {v} {self.op} {t}"


def render(template: str, metrics: dict[str, Any]) -> str:
    def sub(m: re.Match[str]) -> str:
        key, spec = m.group(1), m.group(2)
        if key not in metrics or metrics[key] is None:
            return "n/a"
        v = metrics[key]
        try:
            return format(v, spec) if spec else (f"{v:.3g}" if isinstance(v, float) else str(v))
        except (ValueError, TypeError):
            return str(v)

    return _PLACEHOLDER.sub(sub, template.strip())


def evaluate(rules: list[dict[str, Any]], metrics: dict[str, Any]) -> list[Finding]:
    out: list[Finding] = []
    for r in rules:
        key = r["metric"]
        val = metrics.get(key)
        if val is None or isinstance(val, str):
            continue
        if "ref" in r:
            ref = metrics.get(r["ref"])
            if ref is None or isinstance(ref, str):
                continue
            thr = float(ref) * float(r.get("factor", 1.0))
        else:
            thr = r["value"]
        op = r.get("op", "<")
        try:
            fired = OPS[op](val, thr)
        except TypeError:
            continue
        if not fired:
            continue
        out.append(
            Finding(
                rule_id=r["id"], section=r.get("section", "Strategy"), priority=int(r.get("priority", 3)),
                message=render(r.get("message", ""), metrics), advice=render(r.get("advice", ""), metrics),
                metric=key, value=val, threshold=thr, op=op,
            )
        )
    out.sort(key=lambda f: (SECTIONS.index(f.section) if f.section in SECTIONS else 9, f.priority))
    return out


def findings_markdown(findings: list[Finding], heading_level: int = 3) -> str:
    h = "#" * heading_level
    lines: list[str] = []
    for sec in SECTIONS:
        fs = sorted([f for f in findings if f.section == sec], key=lambda f: f.priority)
        lines.append(f"{h} {sec}")
        if not fs:
            lines.append("_No rule fired for this section with the data available._\n")
            continue
        for f in fs:
            lines.append(f"- **P{f.priority}**: {f.message}")
            if f.advice:
                lines.append(f"  - What to do: {f.advice}")
            lines.append(f"  - Why this fired: {f.cite()} (rule `{f.rule_id}`)")
        lines.append("")
    return "\n".join(lines)


def findings_json(findings: list[Finding]) -> list[dict[str, Any]]:
    return [asdict(f) for f in findings]
