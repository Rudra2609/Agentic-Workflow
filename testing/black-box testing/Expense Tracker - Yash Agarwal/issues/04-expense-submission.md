# Issue 04 - Adding a valid expense returns HTTP 500

Tested on commit dfbba86 in Windows with a fresh copy of the source archive.

## Steps to reproduce
1. Open the home page and locate Add Expense.
2. Enter Food as the category, 120.50 as the amount, and Campus lunch as the description.
3. Submit the form and reopen the home page.

## Expected result
The expense saves and appears in the expense list.

## Actual result
The form submission returned HTTP 500. The home page still showed No expenses recorded.
