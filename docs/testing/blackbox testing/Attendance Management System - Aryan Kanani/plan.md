# Plan

14 steps, about 35.5 hours of work; with enough agents working in parallel the longest chain (critical path) takes 25 hours over 9 stages.

## Research

- **research** Research the approach (research.run, 2 h, high) **(critical)**
- **verify** Check the research findings (verify.claims, 1 h, high) — after research **(critical)**

## Design

- **design** Design the solution (code.implement, 2 h, high) — after verify **(critical)**

## Build

- *Student Management*
  - **T1** Implement student addition feature (code.implement, 4 h, urgent) [R1, R2, R12] — after design **(critical)**
- *Attendance*
  - **T2** Implement attendance marking feature (code.implement, 5 h, urgent) [R4, R5, R8, R12] — after T1 **(critical)**
  - **T3** Implement display and summary views (code.implement, 6 h, urgent) [R3, R6, R9, R10, R11] — after T2 **(critical)**
  - **T4** Implement attendance edit capability (code.implement, 3 h, high) [R7] — after T2

## Test

- **T5** Test student addition validation (test.run, 2 h, high) [R1, R2] — after T1
- **T6** Test attendance marking rules (test.run, 2 h, high) [R4, R5, R8] — after T2
- **T7** Test attendance calculations and summary (test.run, 2 h, urgent) [R9, R10, R11] — after T3 **(critical)**
- **T8** Test data persistence across restarts (test.run, 1.5 h, high) [R12] — after T3, T4

## Document

- **T9** Prepare README (docs.generate, 2 h, normal) — after T5, T6, T7, T8
- **T10** Prepare Project report (docs.generate, 2 h, high) — after T5, T6, T7, T8 **(critical)**

## Review

- **review** Final review (review.final, 1 h, high) — after T10, T9 **(critical)**

## Critical path

research (Research the approach) -> verify (Check the research findings) -> design (Design the solution) -> T1 (Implement student addition feature) -> T2 (Implement attendance marking feature) -> T3 (Implement display and summary views) -> T7 (Test attendance calculations and summary) -> T10 (Prepare Project report) -> review (Final review)

## Stages (steps in one stage can run at the same time)

1. research
2. verify
3. design
4. T1
5. T2, T5
6. T3, T4, T6
7. T7, T8
8. T10, T9
9. review
