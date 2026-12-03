# 4. Activity diagrams

Three activities that cover the main behaviour of the platform: running a project from brief to submission, the
code–test–revise loop, and handling one model call. The swim-lane owner of each step is shown in brackets.

## 4.1 Run a project from brief to submission

```mermaid
flowchart TD
  start((Start)) --> A[Sign in · User]
  A --> B{Goal or documents?}
  B -- typed goal --> C[Create project · API]
  B -- upload --> V{Files valid?<br/>type, size, content}
  V -- no --> X[Show reason, nothing starts] --> stop1((End))
  V -- yes --> C
  C --> D[Extract requirements · Document intelligence]
  D --> E[Build task graph + coverage matrix · Planning]
  E --> F{Auto-approve on?}
  F -- yes --> H
  F -- no --> G{User approves plan?}
  G -- reject with comment --> E
  G -- approve --> H[Mark ready tasks, assign to agents · Manager]
  H --> P1[Research → Verification]
  H --> P2[Coding ⇄ Testing loop]
  P1 --> J[Generate documents · Docgen]
  P2 --> J
  J --> K[Final review per requirement · Review]
  K --> L{Verdict}
  L -- PASS --> M[Project COMPLETED]
  L -- REVISE and rounds left --> N[Redo the responsible tasks · Recovery] --> H
  L -- ESCALATE --> O{Reviewer accepts?}
  O -- accept --> M
  O -- override / change request --> N
  M --> Q[Download submission zip · User] --> stop2((End))
```

At any point after creation the user can press **Stop** (all running tasks are cancelled, project `CANCELLED`) or
send a **change request** (the plan is revised and finished tasks are kept).

## 4.2 Code → test → revise loop

```mermaid
flowchart TD
  s((Start)) --> A[Receive code.implement task<br/>with acceptance criteria · Coding]
  A --> B{Empty workspace?}
  B -- yes --> C[Pick and copy a starter template]
  B -- no --> D[Build repo map, locate relevant files]
  C --> D
  D --> E[Plan the change · LLM coder]
  E --> F[Apply SEARCH/REPLACE edits]
  F --> G[Run quick checks in the jailed runner]
  G --> H{Checks pass?}
  H -- no, budget left --> I[Debug: read failure, hypothesis, fix] --> F
  H -- no, budget used --> R[Return partial result]
  H -- yes --> K[Self-review · Refiner]
  K --> L[Save new workspace head, send CodeChangeSet]
  L --> M[Run full test pipeline in Docker sandbox · Testing<br/>ruff, mypy, compile, pytest, bandit]
  M --> N{All stages pass?}
  N -- yes --> O[TestReport passed] --> e((End))
  N -- no --> P[Analyse failures, write actionable feedback]
  P --> Q{Revision rounds left?}
  Q -- yes --> S[code.revise task with feedback · Manager] --> D
  Q -- no --> T[TestReport failed → final review sees it] --> e
  R --> T
```

## 4.3 One model call (routing, keys and fallback)

```mermaid
flowchart TD
  s((Start)) --> A[Agent calls gateway with a role<br/>reasoner · coder · judge · fast]
  A --> B{Mode}
  B -- fake / replay --> C[Return scripted or recorded answer] --> e((End))
  B -- live --> D{Project allows cloud?}
  D -- no --> L
  D -- yes --> E[Router orders cloud routes:<br/>skip saturated or too-small routes]
  E --> F{Next route available?}
  F -- no --> L{Local models on?}
  F -- yes --> G[Take next usable key from the pool]
  G --> H{Key available?}
  H -- no --> F
  H -- yes --> I[Call provider]
  I --> J{Outcome}
  J -- ok --> K[Record usage + route decision] --> e
  J -- 429 --> M[Cool the key down for retry-after] --> G
  J -- 401/403 --> N[Disable the key] --> G
  J -- other 4xx --> F
  J -- 5xx / timeout --> O{Retry once more?}
  O -- yes --> G
  O -- no --> F
  L -- yes --> P[Call local model] --> K
  L -- no --> Q[Raise 'cloud busy, retry later'] --> e
```
