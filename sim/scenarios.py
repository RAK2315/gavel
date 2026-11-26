"""The six demo experiments. Every number here is an input to simulated traffic, never a displayed statistic.

Conversion rates are applied as exact proportions per arm (not coin flips), so a reset gives the same
outcome every time even though Flagsmith re-buckets identities when the flags are recreated.
"""

SCENARIOS = {
    "checkout_cta": {
        "title": "Checkout button copy",
        "hypothesis": "Bolder checkout copy raises completed checkouts.",
        "variants": ["bold", "subtle"],
        "event": "checkout_completed",
        "rates": {"control": 0.10, "bold": 0.15, "subtle": 0.105},
        "seed_identities": 900,
        "drop_control_exposures": 0.0,
        "story": "Healthy. Bold converts better; fast-forward pushes it past the ship threshold.",
    },
    "pricing_banner": {
        "title": "Annual plan first on pricing",
        "hypothesis": "Showing the annual plan first raises plan purchases.",
        "variants": ["annual_first"],
        "event": "plan_purchased",
        "rates": {"control": 0.10, "annual_first": 0.18},
        "seed_identities": 700,
        # Simulated logging bug: 35% of control identities never send their exposure event.
        "drop_control_exposures": 0.35,
        "story": "Broken split. Reads above 95% but Flagsmith's SRM check says the data is unreliable.",
    },
    "onboarding_tooltip": {
        "title": "Onboarding video tooltip",
        "hypothesis": "A short video tooltip raises onboarding completion.",
        "variants": ["video"],
        "event": "onboarding_finished",
        "rates": {"control": 0.30, "video": 0.40},
        "seed_identities": 44,
        "drop_control_exposures": 0.0,
        "story": "Underpowered. Too few identities for Flagsmith's documented floors.",
    },
    "search_ranking": {
        "title": "Semantic search ranking",
        "hypothesis": "Semantic ranking raises search result clicks.",
        "variants": ["semantic"],
        "event": "search_result_clicked",
        "rates": {"control": 0.12, "semantic": 0.12},
        "seed_identities": 600,
        "drop_control_exposures": 0.0,
        "story": "No real effect. Stays inconclusive until the policy's maximum duration says stop.",
    },
    "exit_popup": {
        "title": "Exit-intent discount popup",
        "hypothesis": "A discount popup on exit intent raises completed checkouts.",
        "variants": ["popup"],
        "event": "exit_checkout_completed",
        "rates": {"control": 0.12, "popup": 0.06},
        "seed_identities": 700,
        "drop_control_exposures": 0.0,
        "story": "Losing. The simulated popup converts at half control's rate; GAVEL proposes rolling back to control.",
    },
    "signup_form": {
        "title": "Three-field signup form",
        "hypothesis": "A three-field signup form raises completed signups.",
        "variants": ["three_fields"],
        "event": "signup_completed",
        "rates": {"control": 0.10, "three_fields": 0.16},
        "seed_identities": 700,
        "drop_control_exposures": 0.0,
        # Set up the usual way: the seed leaves the default weights at the 0 that creating the experiment wrote.
        "restore_default_weights": False,
        "story": "Set up the usual way. Reads high, but Flagsmith's SRM check returns no value, so GAVEL refuses "
                 "and shows the fix.",
    },
}
