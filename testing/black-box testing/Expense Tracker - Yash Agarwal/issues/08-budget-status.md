# Issue 08 - The budget view shows the limit only

Tested on commit 17b4663 in Windows.

## Steps to reproduce
1. Set a November 2026 Food budget of Rs. 500.00 and add Food expenses of Rs. 120.50 and Rs. 79.50.
2. Edit the first expense to Rs. 420.50, then to Rs. 500.50.

## Expected result
The budget view shows Rs. 300.00 remaining, then that the limit was reached, then that Food is Rs. 80.00 over budget.

## Actual result
Food spending updated from Rs. 200.00 to Rs. 500.00 and then Rs. 580.00. The budget view continued to show only the Rs. 500.00 limit.
