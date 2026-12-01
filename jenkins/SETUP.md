# Jenkins setup (native Windows, no Docker)

Goal: every `git push` to GitHub automatically runs the unit tests in Jenkins and posts ✅ or ❌ to the Webex room.

```
git push ──► GitHub ──webhook──► ngrok ──► Jenkins (localhost:8080) ──► pytest ──► Webex
```

## What's already installed (D:\Jenkins)

| Item | Location |
|---|---|
| Java 21 runtime (Eclipse Temurin, portable) | `D:\Jenkins\jre21` |
| Jenkins LTS 2.580.3 | `D:\Jenkins\jenkins.war` |
| Jenkins data (jobs, plugins, credentials) | `D:\Jenkins\home` |
| Start script | `D:\Jenkins\start-jenkins.ps1` (copy of `jenkins/start-jenkins.ps1`) |
| ngrok | `D:\ngrok\ngrok.exe` (on PATH) |

## 1. Start Jenkins

```powershell
powershell -ExecutionPolicy Bypass -File D:\Jenkins\start-jenkins.ps1
```

Leave that window open while you work; Ctrl+C stops Jenkins. Jenkins runs as **you**, so it uses your normal Python.

## 2. First-time setup wizard (once)

1. Open <http://localhost:8080>.
2. Get the unlock password:
   ```powershell
   Get-Content D:\Jenkins\home\secrets\initialAdminPassword
   ```
3. Choose **Install suggested plugins**.
4. Create your admin user.
5. Go to **Manage Jenkins → Plugins → Available**, install **GitHub** and **JUnit** (skip any that are already installed), then restart Jenkins.

## 3. Add the Webex secrets

Go to **Manage Jenkins → Credentials → System → Global → Add Credentials** and add two of kind **Secret text**:

| ID (must match exactly) | Secret |
|---|---|
| `webex-token` | the bot token (same as in `.env`) |
| `webex-room-id` | the room ID (same as in `.env`) |

## 4. Create the pipeline job

1. **New Item** → name it `network-rollback-tool` → **Pipeline** → OK.
2. Under **Triggers**, tick **GitHub hook trigger for GITScm polling**.
3. Under **Pipeline**:
   - Definition: **Pipeline script from SCM**
   - SCM: **Git**
   - Repository URL: your public GitHub repo URL
   - Branch: `*/main`
   - Script Path: `Jenkinsfile`
4. Save, then click **Build Now** once. The first build registers the trigger.

## 5. Expose Jenkins to GitHub (ngrok)

In a second terminal:

```powershell
ngrok http 8080
```

Copy the `https://….ngrok-free.app` URL. In the GitHub repo, go to **Settings → Webhooks → Add webhook** and fill in:

- Payload URL: `https://….ngrok-free.app/github-webhook/` (keep the trailing slash)
- Content type: `application/json`
- Events: **Just the push event**

The free ngrok URL changes every time ngrok restarts, so update the webhook before recording the demo.

## 6. Test it

Push a small commit. Within a few seconds you should see:

1. A new build in Jenkins (Checkout → Install dependencies → Syntax check → Unit tests)
2. A test report under **Test Result**
3. `✅ Jenkins build SUCCESS` in the Webex room

For the video, push a commit that breaks a test, show ❌ in Jenkins and Webex, then fix it and push again to show ✅.

---

### Alternative: Jenkins in Docker

`Dockerfile`, `docker-compose.yml` and `plugins.txt` in this folder run the same pipeline on Linux. They need Docker Desktop, which needs virtualization enabled in the BIOS. The Jenkinsfile works on both.
