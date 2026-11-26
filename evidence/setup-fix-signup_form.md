# The setup check's fix, run once on signup_form

`signup_form` is seeded "the usual way": the seed does not write the default variant weights back after creating the experiment, so Flagsmith leaves them at 0 (finding 1 in docs/SPIKE.md).

| When (UTC) | What | Source |
|---|---|---|
| 2026-11-26 16:10:20 | Results (`as_of`) computed with every arm above the floors; `srm_p_value: null`. GAVEL refused (rule `srm_unavailable`); the setup check showed the fix below. | `evidence/replay/before.json` (`/experiments`, `signup_form`) |
| 2026-11-26 16:14 | The suggested command was run by hand, as the setup check says (GAVEL does not run it): `flagsmith flag update signup_form --project 1 --environment PiQaCnbpT2zToM5jJPTqxg --weight three_fields=50 --yes`. The CLI then listed `three_fields` at 50%. | CLI output at the time (not saved) |
| 2026-11-26 16:15:25 | Next results (300 more simulated identities): `srm_p_value` 0.8003. The setup warning cleared, and GAVEL raised proposal #7 to ship `three_fields`. | gavel-api `/api/experiments`, `as_of` 2026-11-26T16:15:25.962040Z |

GAVEL did not run the command. Changing weights is outside what an approval can do; the setup check only shows it.
