# Phase 5 evidence reader review

## Agent instructions used for the local verification pass

**Purpose** — Use Codex with the Apple Design skill to verify that an analyst can find a filing on its actual disclosure date and read a long news digest without seeing duplicate text. Both tasks come from the Phase 3 feedback.

**Outputs** — Record reproducible steps, expected and observed behavior, and limitations. Add regression tests for source text and date focus. Identify one design suggestion the team accepted and one it revised.

**Rules** — Use the Streamlit entry point `app.py`. Preserve source text, keep the analyst's research interval when jumping to a filing, and distinguish a date with no filing from an application error. Keep preview and full text mutually exclusive. Use written observations and clearly distinguish local checks from live deployment checks.

**Tools** — Local Streamlit preview, Chrome, Python and unittest. Inspect the app and its cleaned Parquet data directly.

**Sources** — Phase 3 instructor feedback on Selected date and news readability, Phase 5 project instructions, `BUILD_SPEC.md`, `app.py`, `dashboard_evidence.py`, `workbench.css`, and the cleaned news and filings in `artifacts/`. This file records the project-specific instructions used with the Apple Design skill.

## Design decisions

- **Accepted:** Use progressive disclosure for dense content. A single news card starts with a short source preview and opens to the full digest. A section browser offers another way to navigate long digests.
- **Revised:** The original implementation displayed the preview above the full article. After reviewing both together, Zack asked to replace the preview in place on expansion. The expanded card now shows one reading view at a time, using the original text.

## Verification

Run `python -m unittest discover -s tests -p test_dashboard_evidence.py -v` from the repository root. The tests cover whole-word previews, reconstruction of the original digest from sections, and filing navigation within the selected interval.

To repeat the browser check, run `python -m streamlit run app.py`. In the default AAPL view, expand the news digest, switch to section browsing, then return to the full text. Open **Filings** on March 31, 2026. The app should report no filing for that day. Click **Open latest filing** to see the filing for the date on the button. Verify that **Selected date** and **Filings** remain active and that the research period is still January 5 through March 31, 2026.

The local Chrome check confirmed switching between full text and section browsing, opening the latest in-range filing and remaining on the Filings tab. Repeat on the final live deployment before claiming those results for the deployed version.
