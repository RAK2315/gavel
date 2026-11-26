# Product

## Register

product

## Users
Engineers and product people who run several Flagsmith experiments at once and are on call for them. They open the console to answer one question: does anything need a decision right now? They are fluent in Linear, Grafana and Vercel's observability views, and they distrust anything that looks like it is guessing.

## Product Purpose
GAVEL watches every running Flagsmith experiment, applies a plain-English stopping policy to the numbers Flagsmith produces, and proposes an exact, approvable set of API calls when an experiment should end. It refuses, visibly and with reasons, when the data is broken or too thin. Success is a human approving a ship in one click with full evidence on screen, and never being offered an action on an untrustworthy experiment.

## Brand Personality
Calm, exact, accountable. An on-call console at 2am: quiet until something needs a decision, then unambiguous. Every number names its source. The interface never sells; it reports.

## Anti-references
Purple-to-blue gradients, glass cards, an untouched component kit, a centered hero with a blurred blob, emoji as icons, big rounded KPI tiles, Inter everywhere, color used for decoration. Experiment dashboards that show a giant "winner" badge with no evidence.

## Design Principles
- Evidence before action: the numbers and the rule that fired sit next to every button that changes production.
- Refusal is a first-class state: an invalid or underpowered experiment looks deliberate, not broken.
- Color means state: verdict colors are the only saturated color, and simulated traffic has its own reserved marker.
- Show the source: every statistic carries the Flagsmith call it came from and its as_of time.
- Honest failure: when Flagsmith is unreachable, hide numbers rather than show stale ones.

## Accessibility & Inclusion
WCAG 2.1 AA. Text contrast at least 4.5:1 on panels. Verdict chips carry text and a glyph, never color alone. Every action is keyboard reachable; the approval card traps focus, Enter approves only when a name is filled, Esc closes. Motion respects prefers-reduced-motion.
