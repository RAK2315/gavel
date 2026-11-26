"""The sentence shown next to each decision. Fixed templates filled with the decision's own numbers; no model."""


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x * 100:.1f}%"


def explain(decision: dict) -> str:
    ev = {e["field"]: e["value"] for e in decision["evidence"]}
    verdict, rec, winner = decision["verdict"], decision["recommendation"], decision.get("winner_key")
    chances = {k.split(".", 1)[1]: v for k, v in ev.items() if k.startswith("chance_to_win.")}
    best = max(chances, key=lambda k: chances[k] or 0) if chances else None

    if verdict == "invalid":
        reading = chances.get(best) if best else None
        extra = f" It reads {_pct(reading)} chance to beat control for {best}, but" if reading else ""
        return f"Refusing to act.{extra} {decision['refusal_reason']}"
    if verdict == "insufficient_data":
        return f"Waiting. {decision['refusal_reason']}"
    if rec == "ship":
        lift = ev.get(f"lift.{winner}")
        interval = f", lift {lift[0] * 100:+.1f}% (95% interval {lift[1] * 100:+.1f}% to {lift[2] * 100:+.1f}%)" if lift else ""
        return (f"{winner} has a {_pct(chances.get(winner))} chance to beat control{interval}. "
                f"Rule fired: {decision['fired_rule']['compiled']}. Proposing to roll {winner} "
                "to 100%, complete the experiment, and open a cleanup PR.")
    if rec == "rollback" and decision["fired_rule"]["id"] == "guardrail":
        return "A guardrail metric is very likely getting worse. Proposing to roll back to control and remove the variants."
    if rec == "rollback":
        return "Every variant is very likely worse than control. Proposing to roll back to control and remove the variants."
    if rec == "stop_inconclusive":
        return ("Still inconclusive after the policy's maximum duration. Proposing to stop, keep control, and remove "
                "the variants rather than run forever.")
    return f"Inconclusive so far: best is {best} at {_pct(chances.get(best))} chance to beat control. Watching."
