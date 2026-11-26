# 06 Design system

> Planning document, kept as the record of how GAVEL was designed. Numbers in it are targets or estimates made while planning, not measurements, and some describe behaviour that later changed (Flagsmith 2.295, the removed model path). Current behaviour: README.md and docs/. Measurements: docs/MEASUREMENTS.md.

Status: art direction and chart specs are fixed here. Before any UI code in Phase 3, run the `impeccable` skill (tokens, type scale, motion) and the `dataviz` skill (colors, marks, validator) against this file and fold their output back in. The kickoff named `frontend-design`; it is not installed, and `impeccable` covers the same ground.

## Art direction

References and what to take from each:
- **Linear**: density and restraint, quiet chrome, keyboard-first rows.
- **Grafana**: status at a glance in a row, with the time series right next to it.
- **Vercel observability**: panel framing, mono numerics, small labelled source lines.
- **Trading-desk blotters and incident consoles**: one row per item, verdict state as the only loud color, a timestamp on everything.

Mood: an on-call console at 2am. Calm until something needs a decision.

Rejected default look: purple-to-blue gradients, glass cards, an untouched component kit, a centered hero with a blurred blob, emoji as icons, big rounded KPI tiles, Inter everywhere, and color used for decoration.

## Tokens (initial; impeccable pass refines)

- Background `#0B0D10`, panel `#12151A`, raised `#181C22`, hairline `#232830`, text `#D7DCE3`, muted `#8A93A0`, faint `#5A6270`.
- Verdict colors are the only saturated colors in the UI, and they never appear decoratively. Each chip also carries a text label and a glyph shape, so color is never the only signal:
  - `winning` green `#3FB950`
  - `losing` red `#F85149`
  - `inconclusive` neutral grey `#8A93A0`
  - `insufficient_data` blue `#58A6FF` (hollow chip)
  - `invalid` amber `#D29922` (striped chip)
- The simulated-traffic label uses a dedicated magenta outline `#C678DD` that is used nowhere else, so it reads as "not production".
- Type: Atkinson Hyperlegible Next 13/14 px for text, Atkinson Hyperlegible Mono for every number, id and timestamp. Scale 11 / 12 / 13 / 14 / 16 / 20, with 18 for row numbers and 30 for the card's headline number.
- Spacing on a 4 px grid. Radius 4 px on panels, 2 px on chips. No shadows except under the approval card.
- Motion: 160 ms ease-out for state changes. The traffic-split bar animates its widths over 600 ms. The approval card rises over 220 ms. Nothing loops except the refresh countdown text.

## Layout shell

- Top bar, one line: "GAVEL", the environment key, health dots for Flagsmith, MCP and model (on/off/degraded), and the always-visible magenta "Simulated traffic" label.
- Left: an experiment list of 4 rows. Each row shows the flag, status, verdict chip, recommendation, the best chance to win (mono), a "next refresh m:ss" countdown, and a lifecycle strip.
- Right: the selected experiment detail. A chance-to-win chart and a lift interval chart side by side, the exposure bar, the traffic-split bar, and the fired rule.
- The approval card docks as a third column to the right of the detail, so the charts and the serving split stay visible while deciding.
- Bottom drawer: the decision log, newest first, mono.
- Sim panel: collapsible, inside the magenta frame.

## Charts

Every chart carries a one-line source caption, `flagsmith:get_experiment_results · as_of HH:MM:SS`, in faint mono.

1. **Chance to win over time.** One line per treatment, with points at each stored observation. Y runs 0 to 1, with a dashed horizontal line at `policy.ship_threshold` labelled "ship at 95% (policy)" and a second at `1 - threshold`. X is observation time. Plotted only from stored observations; nothing is interpolated. An observation with null inference shows as a gap with a hollow marker labelled "withheld by Flagsmith (below floor)".
2. **Lift with 95% interval.** One horizontal row per treatment: a thin bar from `ci_low` to `ci_high`, a tick at `lift`, and a vertical zero line. The value text sits at the right in mono.
3. **Exposure bar.** One stacked horizontal bar of arm counts `n`, plus a separate hatched segment for `excluded_identities` (quarantined), labelled with its count.
4. **Traffic-split bar.** The current rollout allocation per arm. This is the bar that animates on the flip.

## Component states

- Loading: skeleton rows with no numbers.
- No results yet (`results: null`): "Flagsmith has not computed results yet. Next refresh m:ss."
- Below floor: raw counts shown, inference cells read "withheld below floor".
- Final pending: a "completed, final results pending until HH:MM" banner, with the last snapshot labelled with its `as_of`.
- Final: a "final" badge.
- Flagsmith or MCP unreachable: a full-width error panel naming which one and when it was last reached. Numbers are hidden, not greyed.
- Model degraded: a small "explanations from template" note. Never an error.

## Accessibility

Text contrast at least 4.5:1 on the panel color. Verdict chips carry text plus a glyph. Every action is keyboard-reachable; the approval card traps focus, `Enter` approves only when the name field is filled, and `Esc` closes.

## Screen inventory

1. Console (list plus detail plus log plus sim panel): features 4, 5, 9, 10.
2. Approval card (overlay): features 7, 8, 11.
3. Policy view and editor (drawer): features 6, 13.

## Correct render per screen

- **Console at 1920x1080 (recording width):** 4 rows visible without scrolling, each with a verdict chip, a mono number and a countdown. Both charts are visible for the selected experiment, with source captions. The magenta simulated label is visible in the top bar. The console is clean (no errors or warnings).
- **Approval card:** verdict, lift and interval, exposures including quarantined, the fired rule text, 4 planned calls with literal paths, and an approver field. Approve is disabled until a name is typed.
- **Policy drawer:** the plain-English text and the compiled JSON side by side, plus the compiled hash and time.
- Also check the console at 1440x900, for a judge's laptop.
