# Product Backlog and Sprint Plan

Copy each story into the **GitHub Projects** board (columns: Backlog → To Do → In Progress → Review → Done). Assign each one to its owner and link the pull request that closes it. Story points use the Fibonacci scale (1, 2, 3, 5, 8).

**Roles:** SL = Scrum Leader (Webex), DEV = NETCONF developer, REC = Recorder (rollback engine), QA = QA/DevOps (tests and Jenkins)

## Sprint 0: Setup
| ID | User story | Owner | Pts | Done when |
|---|---|---|---|---|
| S0-1 | As a team, we need a shared GitHub repo with branch protection so all code is reviewed | SL | 1 | Repo public, `main` protected, all 4 members added |
| S0-2 | As a developer, I need access to an IOS XE device with NETCONF | DEV | 2 | `python main.py --check` connects to the DevNet sandbox |
| S0-3 | As a team, we need a Webex room and bot for alerts | SL | 1 | `python main.py --test-webex` posts to the room |
| S0-4 | As a team, we need a Kanban board and meeting log | REC | 1 | Board created, first meeting notes in `docs/meetings/` |

## Sprint 1: Backup and changes
| ID | User story | Owner | Pts | Done when |
|---|---|---|---|---|
| S1-1 | As an L1 engineer, I want the running-config backed up before any change so I can always recover | DEV | 3 | Timestamped XML in `backups/` |
| S1-2 | As an L1 engineer, I want three standard changes (loopback, banner, static route) applied over NETCONF | DEV | 5 | `--scenario success` shows changes in `show run` |
| S1-3 | As a developer, I want each change checked against the running-config after it is applied | DEV | 3 | Mismatch raises `ChangeVerificationError` |

## Sprint 2: Rollback
| ID | User story | Owner | Pts | Done when |
|---|---|---|---|---|
| S2-1 | As an L1 engineer, I want failed changes undone automatically so the network returns to its original state | REC | 8 | `--scenario invalid-mask` gives `ROLLED_BACK` |
| S2-2 | As an L1 engineer, I want proof that the rollback worked | REC | 3 | Sections compared with snapshot; result shown |
| S2-3 | As an engineer on a shared lab, I want to restore only our sections from a backup | REC | 3 | `--restore latest` works and leaves others' config alone |

## Sprint 3: Notifications and CI/CD
| ID | User story | Owner | Pts | Done when |
|---|---|---|---|---|
| S3-1 | As an L1 engineer, I want incidents posted to Webex with full details | SL | 3 | Webex shows failed change, error, rollback steps |
| S3-2 | As a QA engineer, I want unit tests that run without a lab | QA | 5 | `pytest` passes using the fake device |
| S3-3 | As a team, we want every push tested automatically by Jenkins | QA | 5 | Push → Jenkins build → JUnit report |
| S3-4 | As a team, we want build results posted to Webex | SL | 2 | ✅/❌ message per build |

## Sprint 4: Polish and delivery
| ID | User story | Owner | Pts | Done when |
|---|---|---|---|---|
| S4-1 | README with setup, usage and architecture | All | 2 | Reviewed by 2 members |
| S4-2 | Formal documentation (PDF) | REC + All | 8 | Submitted |
| S4-3 | Video pitch and live demo | SL + All | 8 | Uploaded |

## Future backlog (not in scope, for "Recommendations")
- Use the candidate datastore and `confirmed-commit` for atomic changes
- Change sets defined in YAML files instead of Python
- Multiple devices in parallel; inventory file
- Webex chatbot to approve or trigger changes
- IPv6 and other vendors (OpenConfig models)
- Secrets in a vault instead of `.env`; SSH host-key verification
