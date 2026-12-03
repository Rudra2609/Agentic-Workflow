# Usability and Responsive Design Testing

## Project
HMAP - Personal Diary App

## Test Environment
- Google Chrome
- Desktop browser
- Chrome DevTools mobile simulation
- Mobile viewport: 400 x 608 px

## Test Results

| Test | Actual Result | Status |
|------|---------------|--------|
| Desktop navigation | Project and Activity pages accessible | PASS |
| Desktop workflow text | Request filename overlaps Understanding text | FAIL |
| Mobile layout | Workflow displayed vertically | PASS |
| Mobile text readability | Visible text readable without overlap | PASS |
| Mobile navigation | Menu button displayed | PASS |
| Mobile action buttons | Stop, Download and More visible | PASS |
| Mobile menu interaction | Not yet verified | PENDING |

## Confirmed Defect: NFT-UI-001

Expected:
Long filenames should remain within their workflow
section without overlapping adjacent content.

Actual:
The input PDF filename overlaps the Understanding
section on desktop.

Suggested severity: Medium

Recommendation:
Review workflow container widths, text wrapping,
overflow handling and responsive layout rules.

## Additional Observations
- Download submission remained disabled after an
  earlier observation of 40/40 completed steps.
- Multiple network requests were marked cancelled.
- Other visible requests returned HTTP 200.
- The causes of these observations are unverified.

## Limitations
Mobile testing used browser simulation, not a
physical mobile device. Button visibility does
not establish successful button functionality.

## Conclusion
The visible mobile layout adapts successfully.
A desktop text-overflow defect was identified
and requires correction.
