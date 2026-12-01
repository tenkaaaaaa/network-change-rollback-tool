# How we work (branching, reviews, commits)

## Branching strategy: GitHub Flow

- `main` is always working and protected. No direct pushes.
- One branch per backlog item: `feature/<id>-<short-name>`, for example `feature/S2-1-rollback`. Use `fix/...` for bugs and `docs/...` for documentation.
- Open a **pull request** into `main` when the item is ready.

```powershell
git checkout main
git pull
git checkout -b feature/S1-2-three-changes
# ...work, then commit
git add .
git commit -m "S1-2: add static route change"
git push -u origin feature/S1-2-three-changes
# then open the pull request on GitHub
```

## Pull request rules

- At least **1 approving review** from another member before merging
- Jenkins build must be ✅
- Link the backlog item in the description (`Closes #12`)
- The reviewer checks: the code works, tests were added or updated, and no secrets (`.env`, passwords, tokens) are in the code

## Merge conflicts

1. Update your branch with the latest `main`:
   ```powershell
   git checkout feature/x
   git pull origin main
   ```
2. Open the conflicted files in VS Code. Choose **Accept Current**, **Accept Incoming** or **Accept Both**, or edit by hand.
3. Run `python -m pytest`, then commit and push.
4. If you're unsure, ask the person who wrote the other change.

Write down every conflict you fix in the meeting notes. It's good material for the documentation and the video.

## Commit messages

`<backlog id>: <what changed, in present tense>`, for example `S3-1: include rollback steps in Webex message`.
