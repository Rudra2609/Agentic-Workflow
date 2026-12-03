# Performance Testing

## Project
HMAP - Personal Diary App

## Test Objective
Evaluate the initial loading and execution-related network performance of the deployed HMAP application.

## Test Environment
- Browser: Google Chrome
- DevTools: Network tab
- Cache: Disabled
- Throttling: No throttling
- Test method: Manual observation across three refresh trials

## Trial Results

| Trial | Project Progress | Requests | Transferred | Resources | Finish | DOMContentLoaded |
|------|------------------|----------|-------------|-----------|--------|------------------|
| 1 | 1/40 | 60 | 530 kB | 1.5 MB | 18.33 s | 1.08 s |
| 2 | 7/40 | 71 | 554 kB | 1.7 MB | 7.95 s | Not clearly visible |
| 3 | 12/40 | 49 | 501 kB | 1.4 MB | 2.99 s | 667 ms |

## Calculated Summary
- Average requests: 60
- Average transferred data: 528.3 kB
- Average resource size: 1.53 MB
- Average finish time: 9.76 s
- Average DOMContentLoaded (visible trials only): 0.87 s

## Observations
- All visible requests returned successful HTTP 200 responses.
- The page became usable relatively early compared to the total finish time.
- DOMContentLoaded remained below 1.1 s in the visible trials.
- Finish time varied significantly because the project was actively running in the background and continued making network requests.
- Performance measurements were taken while work execution was in progress, so timings are influenced by runtime activity.

## Conclusion
The initial page usability appears acceptable based on the observed DOMContentLoaded values. However, total network finish time is inconsistent during active project execution and should not be treated as a pure page-load metric. More controlled measurements would be required for strict benchmarking.

## Status
Performance observations recorded successfully.
