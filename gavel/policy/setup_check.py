"""Setup check: platform traps that leave Flagsmith's own numbers incomplete, spotted from the experiment and the
flag's environment-default weights, before or while data arrives. Pure: no I/O, no statistics.

Each item names the finding in docs/SPIKE.md it comes from and, where one exists, the exact command a person can run
to fix it. GAVEL never runs a fix itself: changing weights is outside what an approval can do.
"""

PRIMARY_DIRECTIONS = ("increase", "decrease")


def rollout_split(experiment: dict) -> dict[str, float]:
    """The split the experiment runs with, by variant key, from its rollout override."""
    keys = {o["id"]: o["key"] for o in experiment["feature"]["multivariate_options"]}
    values = (experiment.get("experiment_rollout") or {}).get("multivariate_feature_state_values", [])
    return {keys[v["multivariate_feature_option"]]: v["percentage_allocation"] for v in values
            if v["multivariate_feature_option"] in keys}


def weights_by_key(experiment: dict, weights_by_option: dict[int, float] | None) -> dict[str, float] | None:
    if weights_by_option is None:
        return None
    return {o["key"]: weights_by_option.get(o["id"], 0.0) for o in experiment["feature"]["multivariate_options"]}


def weight_command(flag: str, split: dict[str, float], project_id: str, env_key: str) -> str:
    weights = " ".join(f"--weight {k}={v:g}" for k, v in split.items())
    return f"flagsmith flag update {flag} --project {project_id or '<project id>'} --environment {env_key} {weights} --yes"


def _item(check: str, level: str, title: str, detail: str, fix: str | None, finding: str) -> dict:
    return {"check": check, "level": level, "title": title, "detail": detail, "fix": fix, "finding": finding,
            "fix_run_by_gavel": False}


def check_setup(experiment: dict, default_weights: dict[str, float] | None, project_id: str, env_key: str) -> list[dict]:
    """default_weights: the flag's environment-default weight per variant key, or None if they could not be read."""
    items = []
    flag = experiment["feature"]["name"]
    status = experiment.get("status")

    if not any(m.get("expected_direction") in PRIMARY_DIRECTIONS for m in experiment.get("metrics", [])):
        items.append(_item("no_primary_metric", "warn", "No primary metric",
                           "No metric on this experiment has an expected direction of increase or decrease, so GAVEL "
                           "decides on the first metric Flagsmith lists.", None, "none"))

    rollout = experiment.get("experiment_rollout")
    split = rollout_split(experiment)
    if status == "running" and rollout and default_weights is not None and any(split.values()) \
            and not any(default_weights.values()):
        pct = rollout.get("rollout_percentage") or 0
        if pct >= 100:
            items.append(_item(
                "zeroed_defaults", "warn", "Flagsmith's split check will return no value",
                "The flag's default variant weights in this environment are all 0 (creating an experiment sets them "
                "to 0). Flagsmith's sample ratio check reads those weights, so srm_p_value comes back null, and GAVEL "
                "refuses to ship without it. Setting the defaults back to the experiment's split brings the check back.",
                weight_command(flag, split, project_id, env_key), "1"))
        else:
            items.append(_item(
                "zeroed_defaults_partial", "warn", "Flagsmith's split check will return no value",
                f"The flag's default variant weights are all 0 and only {pct:g}% of identities are in the experiment. "
                "Setting the defaults back would also change what every identity outside the experiment is served, "
                "so GAVEL does not suggest it. Without srm_p_value, GAVEL refuses to ship.", None, "1, 5"))

    if status == "completed":
        items.append(_item(
            "final_srm", "info", "Final results will not include a split check",
            "Completing wrote the rollout decision into the flag's default weights, and Flagsmith's final results read "
            "srm_p_value null after that. A decision GAVEL made was taken on the running results, before completion.",
            None, "3"))
    return items
