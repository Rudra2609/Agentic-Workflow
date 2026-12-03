# Issue 02 - Saving a valid budget breaks the home page

Tested on commit 19183be using Windows CMD and a fresh extraction of source_code.zip.

## Steps to reproduce
1. Start the app and open the home page.
2. Set a Food budget of Rs. 500.00 for November 2026.

## Expected result
The home page loads and displays the saved Food budget.

## Actual result
The home page returned HTTP 200 before the save.
The budget form returned HTTP 302, but the redirected home page returned HTTP 500.
The budget reader raised an AttributeError while trying to read a saved number as an object.
