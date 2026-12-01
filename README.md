# Automated Network Change Rollback Tool

IT26210 (DEVASC) capstone project, Topic 8.

**Repository:** <https://github.com/tenkaaaaaa/network-change-rollback-tool>

A Python tool that uses **NETCONF** to back up a Cisco IOS XE router's running-config before making any change. It then applies **three proposed configuration changes**. If any change is rejected by the device or fails verification, it **automatically rolls the device back** to its original state, checks that the rollback worked, and **logs the incident to a Webex Teams room**.

## How it works

```mermaid
flowchart LR
    Dev[Team member] -- git push --> GH[GitHub repo]
    GH -- webhook --> J[Jenkins]
    J -- runs unit tests --> J
    J -- build result --> WX[Webex Teams room]

    Op[L1 engineer] -- python main.py --> Tool[Rollback Tool]
    Tool -- 1. get-config backup --> R[(IOS XE router<br/>NETCONF :830)]
    Tool -- 2. edit-config x3 --> R
    Tool -- 3. verify / rollback --> R
    Tool -- 4. incident / success --> WX
    Tool -- backup XML + JSON log --> Disk[(backups/ logs/)]
```

**Run sequence**

1. Open a NETCONF session (`ncclient`, port 830).
2. Save the full running-config to `backups/<host>_<run-id>.xml`.
3. For each of the 3 changes:
   - snapshot the part of the config it touches
   - `edit-config` the change
   - read the config back and verify the change is really there
4. If any step fails, roll back **in reverse order**:
   - element existed before → restore the snapshot (`nc:operation="replace"`)
   - element was new → remove it (`nc:operation="remove"`)
   - re-read each section and compare it with the snapshot (verification)
5. Send the result to Webex and append it to `logs/incidents.jsonl`.

`--rollback-mode full` replaces the whole native config from the backup instead.

## Project structure

```
rollback_tool/
  config.py          settings from .env
  netconf_client.py  NETCONF session (ncclient wrapper)
  changes.py         the 3 changes (IOS XE native YANG) + demo scenarios
  backup.py          timestamped XML backups
  engine.py          backup -> apply -> verify -> rollback workflow
  webex_notifier.py  Webex Teams REST API (HTTPS)
  incident_log.py    local JSON-lines audit log
main.py              command-line interface
ci_notify.py         posts Jenkins build results to Webex
Jenkinsfile          CI pipeline
tests/               unit tests + in-memory fake router
jenkins/             Jenkins start script, SETUP.md (+ optional Docker files)
docs/                backlog, demo script, meeting notes
CONTRIBUTING.md      branching strategy, PR rules, merge conflicts
```

## Setup

### 1. Device: Cisco DevNet Always-On IOS XE sandbox

We use the free **Always-On Catalyst 8000 (IOS XE)** sandbox. No reservation or VPN is needed, and NETCONF is already enabled on port 830.

1. Go to <https://devnetsandbox.cisco.com>, open **Catalyst 8000v Always On** (host `devnetsandboxiosxec8k.cisco.com`).
2. Click **Launch**. When it is Active, your personal username and password show under **Access Details**. They change with every launch, so update `.env` each time.
3. **The sandbox is shared with other users.** Set `LAB_LOOPBACK_BASE`, `LAB_NET_ID` and `LAB_TAG` in `.env` to numbers unique to your team, so your changes don't collide with anyone else's.
4. Test it with `python main.py --check`.

If the always-on sandbox is down, reserve the **IOS XE on Cat8kv** sandbox (it needs Cisco Secure Client VPN) and put its address in `.env`.

> Never use `--rollback-mode full` on a shared sandbox. It replaces the whole config, including other people's work. The default `undo` mode only touches your own sections.

### 2. Python

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env      # then edit .env
```

### 3. Webex

1. Sign in at <https://developer.webex.com>. Go to **My Webex Apps → Create a Bot** and copy the bot token. A personal token also works, but it expires after 12 hours.
2. In the Webex app, create a team room and add the bot (`yourbot@webex.bot`) to it.
3. Put the token in `.env`, then run `python main.py --list-rooms` and copy your room's ID into `WEBEX_ROOM_ID`.
4. Run `python main.py --test-webex`.

## Usage

```powershell
python main.py --list-scenarios          # show the demo scenarios
python main.py --check                   # test NETCONF and show current state
python main.py --scenario success        # 3 valid changes, no rollback
python main.py --scenario invalid-mask   # change 3 fails -> automatic rollback
python main.py --scenario overlap        # change 3 overlaps an IP -> rollback
python main.py --restore latest         # put our sections back as in the newest backup
python main.py --list-rooms              # find the Webex room ID
python main.py --test-webex              # send a test message
```

| Scenario | Change 1 | Change 2 | Change 3 | Expected result |
|---|---|---|---|---|
Shown with the default lab settings (`LAB_LOOPBACK_BASE=810`, `LAB_NET_ID=81`):

| Scenario | Change 1 | Change 2 | Change 3 | Expected result |
|---|---|---|---|---|
| `success` | Loopback810 10.81.0.1/32 | MOTD banner | Static route 192.168.81.0/24 → Null0 | `SUCCESS` |
| `invalid-mask` | same | same | Loopback811 with mask 255.0.255.0 | `ROLLED_BACK` |
| `overlap` | same | same | Loopback812 reusing 10.81.0.1 | `ROLLED_BACK` |

After a `success` run, use `python main.py --restore latest` to put the sandbox back before the next demo. It only restores the sections this tool manages.

## Testing

```powershell
python -m pytest -v
```

The tests use `tests/fake_device.py`, a small in-memory router that understands NETCONF merge, replace and remove operations. It rejects bad masks and overlapping IPs the way IOS XE does, so the full backup → change → rollback flow is tested without a lab.

## CI/CD (Jenkins)

On every push, GitHub calls a webhook and Jenkins runs the pipeline in the `Jenkinsfile`: install dependencies, syntax check, unit tests (JUnit report), then post the result to Webex. Jenkins runs natively on Windows (portable Java 21 + `jenkins.war` in `D:\Jenkins`, no Docker needed). Step-by-step setup: [jenkins/SETUP.md](jenkins/SETUP.md).

## Team

| Member | Scrum role | Technical ownership |
|---|---|---|
| _Ysabella Agbanglo_ | Scrum Leader | Webex integration (`webex_notifier.py`, `ci_notify.py`) |
| _Austin Cabel_ | Developer | NETCONF + changes (`netconf_client.py`, `changes.py`, `backup.py`) |
| _Keeno Dela Pena_ | Recorder | Rollback engine (`engine.py`) |
| _Luigi Alba_ | QA / DevOps | Unit tests + Jenkins (`tests/`, `Jenkinsfile`) |

## Limitations

- Lab use only: host-key checking is disabled and credentials live in a local `.env`.
- Built and tested against the shared DevNet Always-On sandbox, which other users may change or reset at any time.
- Supports Cisco IOS XE (native YANG model) and IPv4 only.
- Targets one device per run.
- Changes are applied to the `running` datastore. The candidate datastore and confirmed-commit are not used.
