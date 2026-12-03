# GUI testing

The dashboard (Next.js) was tested in two ways:

| | Manual | Automated |
|---|---|---|
| **Tool** | Google Chrome, driven step by step through the dashboard | [Playwright](https://playwright.dev) 1.65.1, Chromium |
| **What it shows** | A person can do every task, and every message is clear | The same tasks re-run in ~25 s with one command, on desktop and on a phone screen |
| **Evidence** | Screenshots in [`gui-screenshots/manual/`](gui-screenshots/manual/) | `frontend/e2e/*.spec.ts`, plus screenshots in [`gui-screenshots/automated/`](gui-screenshots/automated/) |
| **Result** | 13 / 13 cases pass | 10 / 10 tests pass (22 s) |

**Date:** 2026-11-27. The automated tests were run again on 2026-11-30, after the shared brief and the combined judge were added: **10 / 10 pass (27.6 s)**. The dashboard code did not change, so the screenshots are still those of 2026-11-27.
**Set-up:** `make demo-replay`. The whole platform runs on the laptop with recorded model answers, so no model, key or network is needed. Tests sign in with the local demo account from `samples/demo/README.md`.

## 1. How to run the automated GUI tests

```bash
make demo-replay                 # start the platform (http://127.0.0.1:3000)
cd frontend && npm run test:e2e  # or: make e2e
npx playwright show-report       # the HTML report with every step and screenshot
```

| File | What it tests |
|---|---|
| `e2e/auth.setup.ts` | Signs in once and saves the session for the other tests |
| `e2e/auth.spec.ts` | GUI-01, GUI-02, GUI-12 (accounts) |
| `e2e/project.spec.ts` | GUI-04 … GUI-11 (projects) |
| `e2e/responsive.spec.ts` | GUI-13 on a desktop (1366 × 860) and a phone (Pixel 7) |

## 2. GUI test cases

| ID | Test case | Steps | Expected result | Manual | Automated |
|---|---|---|---|---|---|
| GUI-01 | Sign in | (a) Press Sign in with empty fields; (b) enter a wrong password; (c) enter the right password | (a) "Enter the email address you signed up with." and "Enter your password." (b) "Email or password is incorrect." (c) Workspace with the greeting | Pass ([a](gui-screenshots/manual/GUI-01b-login-empty-fields.png), [b](gui-screenshots/manual/GUI-01c-login-wrong-password.png)) | Pass |
| GUI-02 | Sign up | (a) Password `short` and a different confirmation; (b) a password containing the email name; (c) a good password | (a) "Use at least 10 characters.", "The passwords don't match." and the "Password requirements" checklist (b) "Don't include your name or email address in the password." (c) An empty workspace: other users' projects are not shown | Pass ([a](gui-screenshots/manual/GUI-02a-register-short-and-mismatch.png), [b](gui-screenshots/manual/GUI-02b-register-password-contains-email.png), [c](gui-screenshots/manual/GUI-02c-register-success-empty-workspace.png)) | Pass |
| GUI-03 | Login page layout | Open `/login` | Title, both fields, "Forgot password?", "Create an account" | Pass ([screenshot](gui-screenshots/manual/GUI-01a-login-page.png)) | — |
| GUI-04 | Start from a typed goal | Pick the TCP-chat example, choose "Review the plan first", Create project | The project opens; requirements and a 7-step plan appear; "Your plan is ready. Review it before work continues." | Pass | Pass ([screenshot](gui-screenshots/automated/GUI-04-plan-waiting-for-approval.png)) |
| GUI-05 | Start from an uploaded PDF | Upload a document → choose `tcp_chat_assignment.pdf` → Create project | The file is listed before creating; the project runs | Pass | Pass |
| GUI-06 | Requirements shown with their source | Open the Requirements tab | 8 requirements (Must/Should/Could), 4 constraints, 3 deliverables, 6 marking criteria = 100 marks; each has Confirm / Source / Edit / Remove | Pass ([screenshot](gui-screenshots/manual/GUI-06-requirements-from-pdf.png)) | Pass ([screenshot](gui-screenshots/automated/GUI-06-requirements.png)) |
| GUI-07 | Plan graph and approval gate | Open the Plan tab while the project waits | The steps are drawn as a graph with arrows (critical path outlined); nothing runs before approval | Pass | Pass ([screenshot](gui-screenshots/automated/GUI-07-plan-graph.png)) |
| GUI-08 | Approve and follow live | Type a note, Approve and start | The steps turn Working → Done live; "Completed · All steps finished successfully." | Pass ([screenshot](gui-screenshots/manual/GUI-08-project-completed.png)) | Pass ([screenshot](gui-screenshots/automated/GUI-08-completed.png)) |
| GUI-09 | Stop a project | Press Stop → "Stop all work on this project?" → Yes, stop now | "Stopped: stopped by user."; Review/Work show Stopped; "Run again" appears | Pass ([confirm](gui-screenshots/manual/GUI-09a-stop-confirmation.png), [stopped](gui-screenshots/manual/GUI-09b-stopped-by-user.png)) | Pass ([screenshot](gui-screenshots/automated/GUI-09-stop-confirm.png)) |
| GUI-10 | Research and test results | Open the Research and Testing tabs | Research: findings with numbered citations, sources with score breakdowns. Testing: sandbox stages (static, build, unit 5/5, security), coverage 75.3 %, every command shown | Pass ([research](gui-screenshots/manual/GUI-10a-research-with-sources.png), [testing](gui-screenshots/manual/GUI-10b-testing-sandbox-results.png)) | Pass ([screenshot](gui-screenshots/automated/GUI-10-testing.png)) |
| GUI-11 | Final review and download | Open the Review tab | Round result, each requirement PASS / PARTIAL / FAIL with the reason, "Accept with notes" and "Request changes"; Download submission is offered | Pass ([screenshot](gui-screenshots/manual/GUI-11-final-review.png)) | Pass ([screenshot](gui-screenshots/automated/GUI-11-review.png)) |
| GUI-12 | Sign out | Account menu → Sign out, then open a project URL | Redirected to the sign-in page | Pass ([menu](gui-screenshots/manual/GUI-12a-account-menu.png)) | Pass |
| GUI-13 | Phone and desktop screens | Open the workspace and a project at 1366 × 860 and on a Pixel 7 | Everything fits: no sideways scrolling, the menu collapses on the phone | — | Pass ([phone](gui-screenshots/automated/GUI-13-workspace-phone.png), [desktop](gui-screenshots/automated/GUI-13-workspace-desktop.png)) |

## 3. What the GUI testing found

| # | Observation | Verdict |
|---|---|---|
| 1 | During the manual run the plan graph sometimes looked **empty** when the page opened straight on the Plan tab: React Flow had placed all 19 steps but kept them hidden. | **Not a defect.** The Chrome tab was in the background (the tester was using another tab), and Chrome pauses the page measurements React Flow waits for. The automated test GUI-07b opens the same URL in a foreground browser and the graph draws every time. |
| 2 | Signing in more than 10 times in 5 minutes with one account is refused ("too many attempts"). The automated tests hit this when each test signed in separately. | **Intended:** the brute-force protection (ST-13). The tests now sign in once (`auth.setup.ts`). |
| 3 | In replay mode, a goal with no recorded model answer gives a coding step that "changed no file". The review then marks the requirement **PARTIAL** and says why ("no model answered, so nothing was implemented"). | **Correct behaviour:** the platform reports the gap honestly instead of claiming success. With a model or cloud keys, the step writes code. |
| 4 | Usability: with a long plan (19 steps), the graph opens zoomed out so that all steps fit, and the step labels become small. | **Minor.** The user can zoom with + / − or pick a step from the Steps list. Noted as a possible improvement. |

## 4. Accessibility checks done along the way

- Every form field has a visible label, and the tests find fields **by their label**. A field without a label would fail the automated tests.
- Error messages appear as text next to the field, not only as a red border.
- The Stop action needs a confirmation step, so one mis-click doesn't cancel a run.
