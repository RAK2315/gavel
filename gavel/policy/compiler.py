"""Setup-time only: compile policy/policy.md into policy/policy.compiled.json, show the diff, apply on confirmation.

A plain sentence parser reads each rule's number from a fixed phrase; the rule sentences are quoted verbatim. No model
is involved. A rule rephrased so the parser cannot find its number fails to compile with a message naming the rule.
The watch loop never calls this; it only reads the compiled file.

Usage: uv run python -m gavel.policy.compiler [--yes]
"""

import json
import re
import sys

from gavel.policy.schema import POLICY_COMPILED, POLICY_MD, RULE_IDS, Policy, load_compiled

THRESHOLDS = ["srm_alpha", "max_excluded_identities", "min_identities_per_arm", "min_conversions_per_arm",
              "guardrail_max_chance_to_win", "ship_threshold", "rollback_threshold", "max_duration_hours"]


def sentences(md: str) -> dict[str, str]:
    numbered = [m.group(1).strip() for m in re.finditer(r"^\d+\.\s+(.+)$", md, re.M)]
    if len(numbered) != len(RULE_IDS):
        raise ValueError(f"policy.md must have exactly {len(RULE_IDS)} numbered rules, found {len(numbered)}")
    return dict(zip(RULE_IDS, numbered, strict=True))


def _num(pattern: str, text: str, rule: str) -> float:
    m = re.search(pattern, text, re.I)
    if not m:
        raise ValueError(f"rule {rule}: could not find the threshold in: {text}")
    return float(m.group(1))


def _hours(text: str) -> float:
    m = re.search(r"after\s+([\d.]+)\s+(minute|hour|day|week)s?", text, re.I)
    if not m:
        raise ValueError(f"rule max_duration: say 'after N minutes / hours / days / weeks': {text}")
    return float(m.group(1)) * {"minute": 1 / 60, "hour": 1, "day": 24, "week": 168}[m.group(2).lower()]


def parse_thresholds(rules: dict[str, str]) -> dict:
    """The deterministic reader. Each rule names its number in a fixed phrase."""
    return {
        "srm_alpha": _num(r"below\s+([\d.]+)", rules["srm"], "srm"),
        "max_excluded_identities": int(_num(r"more than\s+(\d+)", rules["quarantine"], "quarantine")),
        "min_identities_per_arm": int(_num(r"at least\s+(\d+)\s+identities", rules["floors"], "floors")),
        "min_conversions_per_arm": int(_num(r"at least\s+(\d+)\s+conversions", rules["floors"], "floors")),
        "guardrail_max_chance_to_win": _num(r"([\d.]+)%\s+or lower", rules["guardrail"], "guardrail") / 100,
        "ship_threshold": _num(r"([\d.]+)%\s+or higher", rules["ship"], "ship") / 100,
        "rollback_threshold": _num(r"([\d.]+)%\s+or lower", rules["rollback"], "rollback") / 100,
        "max_duration_hours": _hours(rules["max_duration"]),
    }


def compile_policy(md: str) -> Policy:
    rules = sentences(md)
    values = parse_thresholds(rules)
    for k in ("max_excluded_identities", "min_identities_per_arm", "min_conversions_per_arm"):
        values[k] = int(values[k])
    return Policy(version=1, rules=rules, **values)


def diff(old: Policy | None, new: Policy) -> list[str]:
    o = old.model_dump() if old else {}
    n = new.model_dump()
    lines = [f"  {k}: {o.get(k)} -> {n[k]}" for k in THRESHOLDS if o.get(k) != n[k]]
    lines += [f"  rule {k}: text changed" for k in RULE_IDS if (o.get("rules") or {}).get(k) != n["rules"][k]]
    return lines


def main() -> None:
    new = compile_policy(POLICY_MD.read_text(encoding="utf-8"))
    old = load_compiled() if POLICY_COMPILED.exists() else None
    changes = diff(old, new)
    print(f"Compiled policy/policy.md. Hash {old.digest() if old else 'none'} -> {new.digest()}")
    if not changes:
        print("No changes.")
        return
    print("Changes:")
    print("\n".join(changes))
    if "--yes" not in sys.argv and input("Apply? [y/N] ").strip().lower() != "y":
        print("Not applied.")
        return
    POLICY_COMPILED.write_text(json.dumps(new.model_dump(), indent=2) + "\n", encoding="utf-8")
    print("Applied. The watch loop picks it up on its next tick.")


if __name__ == "__main__":
    main()
