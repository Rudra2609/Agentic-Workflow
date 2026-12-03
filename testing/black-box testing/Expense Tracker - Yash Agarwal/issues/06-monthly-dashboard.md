# Issue 06 - The monthly spending dashboard and charts are missing

Tested on commit c82fb0b in Windows with a fresh copy of the source archive.

## Steps to reproduce
1. Add Food expenses of Rs. 120.50 and Rs. 79.50 for November 5, 2026.
2. Add a Transport expense of Rs. 60.00 for November 12, 2026.
3. Open the home page and look for the monthly dashboard.

## Expected result
A month selector lets the user view November 2026. The dashboard shows Rs. 260.00 total and charts grouped by spending category and date.

## Actual result
All three expenses appeared in the list, but the home page had no dashboard month selector, no monthly total, and neither chart.
