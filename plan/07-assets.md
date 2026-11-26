# 07 Assets

> Planning document, kept as the record of how GAVEL was designed. Numbers in it are targets or estimates made while planning, not measurements, and some describe behaviour that later changed (Flagsmith 2.295, the removed model path). Current behaviour: README.md and docs/. Measurements: docs/MEASUREMENTS.md.

GAVEL's visuals are its data: charts, bars and chips, built in code. There is no photography, illustration, generated imagery or 3D. That is a deliberate choice, recorded so nothing gets filled in by default.

| id | screen / component | purpose | source | dims | format | path | prompt or query | license | status |
|---|---|---|---|---|---|---|---|---|---|
| A1 | top bar | wordmark "GAVEL" | typeset in Atkinson Hyperlegible Next with an inline SVG gavel mark | n/a | text | n/a | n/a | OFL | needed |
| A2 | browser tab | favicon: a simple gavel-head glyph, 2 rects | procedural SVG | 32x32 | svg | ui/public/favicon.svg | n/a | own | done |
| A3 | README | architecture diagram | Mermaid in README | n/a | md | README.md | n/a | own | needed |
| A4 | README | one console screenshot at 1920x1080 | captured from the running app | 1920x1080 | png (optimized) | docs/img/console.png | n/a | own | done 18 Nov |
| A5 | video | title and end cards | typeset in the editor with the same tokens | 1920x1080 | n/a | n/a | n/a | own | needed |
| A6 | demo app | storefront page with a CTA component in 3 variants | plain HTML/CSS in the demo-app repo | n/a | code | demo-app/ | n/a | own | done |
| Fonts | all | Atkinson Hyperlegible Next, Atkinson Hyperlegible Mono | @fontsource packages | n/a | woff2 | node_modules | n/a | OFL 1.1 | needed |

Nothing for the user to generate. A4 and A5 are produced during Phase 6.
