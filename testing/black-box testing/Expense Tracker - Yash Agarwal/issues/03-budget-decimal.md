# Issue 03 - A valid two-decimal budget is silently discarded

Tested on commit 213b636 in Windows.

## Steps to reproduce
1. Set the November 2026 Food budget to Rs. 500.00.
2. Update the same budget to Rs. 0.29.

## Expected result
The saved budget changes to Rs. 0.29.

## Actual result
The home page returned HTTP 200, but the saved budget still displayed 500.00 without a validation message.
