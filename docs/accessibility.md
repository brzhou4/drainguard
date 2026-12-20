# Accessibility check

Checked December 20, 2026 against WCAG 2.1 AA, on the dark theme, in the Claude desktop app's built-in browser (Chromium). This was a scripted check plus a look at the pages, not a full audit, and no one tested it with a screen reader.

## What was checked

| Check | How | Result |
| --- | --- | --- |
| Text contrast, 4.5:1 (3:1 for large text) | A script measured every visible text element on all four pages and inside the map frames | Failed on blue buttons and, by calculation, map tooltips. Fixed |
| Map lines and report dots, 3:1 | Calculated against the map's ground color (`tests/test_accessibility.py`) | Failed on the dark map. Fixed |
| Every map has a text version | Read each page | Drain list, closest-drain box and deepest-spots table now say they are the text version. Added a by-neighborhood table for the Nov 18-19 reports |
| Buttons, links and inputs have names | The same script looked for unnamed controls | None found |
| Works at 375 px wide | All four pages at 375 x 812 | Filter pills ran off the screen. Fixed. No page scrolls sideways |

## What was fixed

- Primary buttons: white on blue was 2.7:1. Now dark on blue, 7:1.
- Faded tooltip text was 4.35:1. Now above 4.5:1.
- Neighborhood outlines, walking paths and report dots were navy on a dark map. Now light blue there, still navy on light maps.
- Filter pills and map styles wrap instead of being cut off.
- The Command Center had no headings for screen readers. Its title and drain list now have heading roles, and the progress bar has a name.
- The city's embedded sewer form scrolled the Volunteer page down past the safety warning as it loaded. It now loads only when asked for.
- The selected drain shows its coordinates, and the closest-drain box names the neighborhood.

## Known gaps

- Map frames carry a technical title ("streamlit_folium.st_folium") that the app can't change.
- The page language is always marked as English, even when the Volunteer page shows Spanish or Chinese.
- Wide tables scroll sideways inside their own box on a phone.
- The city's embedded sewer form belongs to the city and was not checked.
- The disabled Find button is 3.4:1. WCAG exempts disabled controls.
- Flood Calculator results were not re-checked after running a storm.
- The satellite and terrain basemaps vary too much to guarantee contrast for every line.

The color checks run with the test suite: `python -m pytest -q tests/test_accessibility.py`.
