# Security and Privacy Testing

## Project
HMAP - Personal Diary App

## Test Date
03 December 2026

## Objective
Verify authentication-based protection of private
project pages.

## Test Environment
- Google Chrome
- Authenticated browser session
- Unauthenticated Incognito session
- Deployed HMAP application

## Test Results

| Test | Actual Result | Status |
|------|---------------|--------|
| Authenticated access | Project opened successfully | PASS |
| Unauthenticated access | Redirected to sign-in page | PASS |
| Private project visibility | No project details displayed on login page | PASS |
| Redirect destination | Original project URL preserved in next parameter | PASS |
| Cross-account isolation | Not tested | PENDING |
| Backend authorization | Not independently verified | PENDING |

## Testing Procedure
1. Open the project in an authenticated browser.
2. Copy the existing project URL.
3. Open a new Incognito window.
4. Navigate to the same project URL without login.
5. Observe authentication enforcement.

## Actual Observation
The application redirected the unauthenticated
browser to the sign-in page and preserved the
requested project destination.

## Conclusion
Page-level authentication protection worked
during the observed test.

## Limitations
This test does not establish complete backend
security or cross-account isolation.
