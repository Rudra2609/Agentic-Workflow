# Issue 05 - Expense form lacks a date field and category choices

Tested on commit 6c7ff24 in Windows.

## Steps to reproduce
Open the home page and inspect the Add Expense form.

## Expected result
The form has a date field defaulted to today and offers Food, Transport, Shopping, Bills, and Other as category choices.

## Actual result
The page returned HTTP 200, but the form had no date field and accepted category as free text.
