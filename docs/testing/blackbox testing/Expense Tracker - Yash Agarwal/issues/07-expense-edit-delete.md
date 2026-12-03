# Issue 07 - Saved expenses cannot be edited or deleted

Tested on commit e8cb946 in Windows with a fresh copy of the source archive.

## Steps to reproduce
1. Add a Food expense of Rs. 120.50 dated November 5, 2026, with the note Campus lunch.
2. Open the November expense list and inspect the saved row.

## Expected result
The user can edit the expense and can delete it after confirming. Cancelling leaves it in the list.

## Actual result
The expense saved and appeared as a plain text row. The page offered no way to edit or delete it.
