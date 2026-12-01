# Video Pitch and Demo Script (target: 8–9 minutes)

Each segment maps to a rubric item. Record with OBS or the Webex recorder at 1080p, with a terminal font size of at least 16, and use a headset mic.

| Time | Segment | Who | What to show |
|---|---|---|---|
| 0:00–0:45 | **Intro** | SL | Project name and the problem ("a bad change at 2 AM takes the network down; our tool backs up first and undoes it automatically"). Each member introduces themselves and their role. |
| 0:45–2:00 | **Agile journey** | REC | Board with stories in Done, sprint plan (`docs/BACKLOG.md`), meeting notes, how often you met, Webex room for communication |
| 2:00–2:45 | **Collaboration proof** | QA | GitHub: commit history from all 4 members, a merged PR with review comments, the branch list |
| 2:45–5:00 | **Individual contributions + code glimpse** | Each (~35 s) | DEV: `changes.py` loopback XML and `netconf_client.get_running`. REC: `engine.py` rollback loop (reverse order, replace vs remove). SL: `webex_notifier.send_markdown`. QA: `fake_device.py` and a test. |
| 5:00–5:30 | **Obstacle overcome** | any | A real bug you hit. Example: rollback verification failed because the device and the backup used different XML namespace prefixes; fixed by comparing by namespace and not by prefix. |
| 5:30–8:30 | **Live demo** | DEV + REC | See below |
| 8:30–9:00 | **Wrap-up** | SL | What you'd build next (future backlog), GitHub link |

## Live demo sequence

Use a split screen: terminal on the left; the Webex room and an SSH session to the router on the right.

1. **Before state**, shown on the device itself:
   ```
   ssh <user>@devnetsandboxiosxec8k.cisco.com
   show run | section Loopback8
   show run | include banner|ip route 192.168
   ```
2. **Happy path:** run `python main.py --scenario success`. Show the 3 changes applied and `SUCCESS`, the ✅ message in Webex, and `show run` with Loopback810, the banner and the route present.
3. **Reset:** run `python main.py --restore latest`, then `show run` to show everything is back.
4. **Failure → automatic rollback (main proof):** run `python main.py --scenario invalid-mask`. Changes 1–2 apply, change 3 is rejected by the router, the rollback runs in reverse order, and verification shows "matches backup". Show the ⚠️ incident message in Webex, then `show run` to prove nothing from the run is left.
5. **Backup file:** open `backups/<host>_<run-id>.xml` and `logs/incidents.jsonl` briefly.
6. **CI/CD:** edit a line, then `git commit` and `git push`. Jenkins starts a build by itself; show the stage view and test results, then the ✅ build message in Webex.

## Before recording

- [ ] Run the whole demo once, the same day (the shared sandbox can be reset or busy)
- [ ] Webex bot token valid; ngrok running and the GitHub webhook URL updated
- [ ] Close other apps and turn off notifications
- [ ] Have a backup plan: if the always-on sandbox is down, reserve the "IOS XE on Cat8kv" sandbox
