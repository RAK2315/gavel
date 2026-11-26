"""The compiled policy: plain thresholds plus the sentence each one came from, so every decision can quote its rule."""

import hashlib
import json
from pathlib import Path

from pydantic import BaseModel, Field

from gavel.config import ROOT

POLICY_MD = ROOT / "policy" / "policy.md"
POLICY_COMPILED = ROOT / "policy" / "policy.compiled.json"

RULE_IDS = ("srm", "quarantine", "floors", "srm_unavailable", "guardrail", "ship", "rollback", "max_duration")


class Policy(BaseModel):
    version: int = 1
    srm_alpha: float = Field(gt=0, lt=1, description="Invalid if srm_p_value is below this")
    max_excluded_identities: int = Field(ge=0, description="Invalid if excluded_identities is above this")
    min_identities_per_arm: int = Field(ge=1)
    min_conversions_per_arm: int = Field(ge=0)
    guardrail_max_chance_to_win: float = Field(ge=0, le=1, description="A guardrail at or below this is regressing")
    ship_threshold: float = Field(gt=0.5, le=1)
    rollback_threshold: float = Field(ge=0, lt=0.5)
    max_duration_hours: float = Field(gt=0)
    rules: dict[str, str] = Field(description="Rule id to the sentence it was compiled from, quoted verbatim")

    def compiled_form(self, rule_id: str) -> str:
        return {
            "srm": f"srm_p_value < {self.srm_alpha}",
            "quarantine": f"excluded_identities > {self.max_excluded_identities}",
            "floors": f"any arm n < {self.min_identities_per_arm} or conversions < {self.min_conversions_per_arm},"
                      " or inference is null",
            "srm_unavailable": "floors met and srm_p_value is null",
            "guardrail": f"guardrail chance_to_win <= {self.guardrail_max_chance_to_win}",
            "ship": f"best chance_to_win >= {self.ship_threshold}",
            "rollback": f"every chance_to_win <= {self.rollback_threshold}",
            "max_duration": f"inconclusive and running > {_duration(self.max_duration_hours)}",
            "inconclusive": f"{self.rollback_threshold} < chance_to_win < {self.ship_threshold}",
        }[rule_id]

    def rule(self, rule_id: str) -> dict:
        text = self.rules.get(rule_id, "No stopping rule applies yet, so GAVEL keeps watching.")
        return {"id": rule_id, "text": text, "compiled": self.compiled_form(rule_id)}

    def digest(self) -> str:
        return hashlib.sha256(json.dumps(self.model_dump(), sort_keys=True).encode()).hexdigest()[:12]


def _duration(hours: float) -> str:
    return f"{hours * 60:.0f} min" if hours < 1 else f"{hours:g} h"


def load_compiled(path: Path = POLICY_COMPILED) -> Policy:
    return Policy.model_validate_json(path.read_text(encoding="utf-8"))
