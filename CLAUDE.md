# Handover: Tapo plug voltage website

You (Claude) are picking this project up on an **always-on PC connected to the institute
Wi-Fi**. It was built and tested on the owner's MacBook (Dec 2026); the owner then moved it
here so the collector can run 24/7. Your job: finish the deployment on this PC, guided by
the checklist below. Ask the owner whenever a step needs their account, password or a
decision.

## What this project is

A public webpage (GitHub Pages) showing live mains voltage, current and power from a
Tapo P110 smart plug in the owner's room on campus.

```
Tapo P110 ──(ESP32 Wi-Fi AP 192.168.4.x)── ESP32 NAT router ── institute network (172.17.x.x)
                                                │ port-forward: <ESP32 institute IP>:<port> → plug:80
collector.py on THIS PC (institute Wi-Fi) ──────┘
   │ every 5 min: log in to plug (TP-Link KLAP v2), read voltage/current/power
   │ writes docs/data/readings.json (rolling 30 days) + collector/history.csv (full, local)
   ▼ publish.py: force-push readings.json as the ONLY commit on branch `data`
GitHub repo ── main branch /docs → GitHub Pages (static site)
                 page fetches https://raw.githubusercontent.com/<user>/<repo>/data/readings.json
```

Why it is built this way (already decided with the owner — don't relitigate):
- GitHub Pages is static and the plug is on a private campus address, so something on
  campus must poll it. GitHub Actions cannot reach it.
- Readings go to a separate `data` branch with a single amended commit, so 288 pushes/day
  neither bloat the repo nor trigger Pages rebuilds (Pages limits ~10 builds/hour).
- The page auto-detects its data URL when served from `<user>.github.io/<repo>/`
  (`dataUrl: "auto"` in `docs/config.js`); locally it reads `docs/data/readings.json`.

## Secrets — hard rule

Credentials live **outside the repo** in `~/.config/tapo-voltage/credentials.env`
(Windows: `%USERPROFILE%\.config\tapo-voltage\credentials.env`). Format: see
`collector/credentials.env.example` (TAPO_HOST, TAPO_PORT, TAPO_USERNAME, TAPO_PASSWORD).

- **Never read, print, cat, grep or edit that file**, and never ask the owner to paste
  credentials into chat. The owner creates and edits it themselves.
  `.claude/settings.json` denies agent access to it; keep those rules.
- Scripts that need credentials (`probe.py`, `collector.py`) should be run **by the owner**
  in their terminal, or as the scheduled task. They never print credentials.
- To check host/port only, the owner can run:
  `grep -E '^TAPO_(HOST|PORT)=' <path to credentials.env>` (Windows: `findstr /B "TAPO_HOST TAPO_PORT" <path>`).

## Verified on the Mac (2026-12-03)

- Plug: **Tapo P110(IN)**, firmware 1.1.3 Build 240523, KLAP v2 login, HTTP port 80.
  Reached through the ESP32 port-forward from the institute network.
  Probe read 236.07 V / 0.266 A / 61.72 W. Voltage comes from the raw `get_emeter_data`
  request (python-kasa 0.7.7 doesn't expose voltage itself) — see `collector/plug.py`.
- The ESP32 Wi-Fi also has 5 more P110(IN) plugs (192.168.4.2–.7) and an H100 hub (.8),
  all KLAP v2. Only one is used for now.
- Collector `--once` and continuous mode worked and the page showed real data.
- Publishing tested against a local bare repo: `data` branch stays at exactly one commit
  containing only `readings.json`. Never tested against real GitHub yet.
- Page checked in light/dark mode and at phone width.

## Setup checklist for this PC

Track these as tasks; confirm each with the owner as you go.

1. **Prerequisites**: Python ≥ 3.9 and git installed (Windows: python.org installer with
   "Add to PATH", and Git for Windows, which includes Git Credential Manager). The PC must be
   on the **institute Wi-Fi**, not the ESP32 Wi-Fi (see gotchas).
2. **Virtualenv**: from the repo root
   - Windows: `python -m venv collector\.venv` then `collector\.venv\Scripts\pip install -r collector\requirements.txt`
   - Linux/macOS: `python3 -m venv collector/.venv && collector/.venv/bin/pip install -r collector/requirements.txt`
   Keep `python-kasa==0.7.7` pinned (the code uses its 0.7 API and raw protocol queries).
3. **Credentials**: the owner copies `collector/credentials.env.example` to the path above
   and fills it in (TAPO_HOST = ESP32's institute IP, TAPO_PORT = forwarded port; the owner
   knows both). You may create the empty folder and copy the example file there for them.
4. **Probe** (owner runs): `<venv python> collector/probe.py` → expect a block with
   `name / model / reading` and `✓ voltage reading works`. Without credentials, you can
   check reachability with a TCP test to TAPO_HOST:TAPO_PORT (ask the owner for the values)
   or a credential-free KLAP `POST http://<host>:<port>/app/handshake1` with 16 random
   bytes → HTTP 200 with 48 bytes means the plug is reachable.
5. **GitHub push auth on this PC**: `git push` must work without prompts (the collector
   pushes from a background task). Use Git Credential Manager (HTTPS; sign in once
   interactively) or an SSH key. The owner does the sign-in themselves.
6. **First real publish** (owner runs, or you run once auth works — it reads no credentials):
   `<venv python> collector/collector.py --once` (owner — needs plug credentials), then
   `<venv python> collector/collector.py --publish-now` → log says
   "Published to GitHub (data branch)". Verify:
   `https://raw.githubusercontent.com/<user>/<repo>/data/readings.json` returns JSON
   (raw is cached ~5 min).
7. **GitHub Pages**: repo Settings → Pages → Source "Deploy from a branch" → `main`,
   folder `/docs`. A free account needs the repo **public** (it contains no secrets — check
   `git ls-files` before making it public). Site: `https://<user>.github.io/<repo>/`.
8. **Run 24/7**: the long-running command is
   `<venv python> collector/collector.py --publish` (samples every 300 s on the clock,
   keeps 30 days, logs one line per sample, survives network errors and retries).
   - Windows (**done on this PC**): Task Scheduler task `TapoVoltageCollector`, triggers
     **At startup** *and* at log on, **"Run whether user is logged on or not"** (LogonType
     Password) as the owner's account, RunLevel Limited, restart 999x at 1-minute intervals, no
     time limit, "Start in" = repo root, action
     `cmd /c "<venv python> collector\collector.py --publish >> collector\collector.log 2>&1"`.
     It must run as the owner's account so it finds `~/.config/tapo-voltage/` and the git
     credentials. Registering it needs an **elevated** PowerShell (see gotchas).
     Power Options are already set so the PC never sleeps.
   - Linux: a systemd service (`User=<owner>`, `WorkingDirectory=<repo>`,
     `Restart=always`, `After=network-online.target`).
9. **Verify end to end**: after ≥ 2 cycles the public page shows "Live", a fresh
   "updated N min ago", and the chart grows. Then tell the owner the URL.

## Gotchas learned the hard way

- **Hairpin NAT**: from the *ESP32 Wi-Fi* (192.168.4.x), the forwarded address is refused.
  Either be on institute Wi-Fi and use `<ESP32 institute IP>:<forwarded port>`, or be on
  the ESP32 Wi-Fi and use the plug's local IP with port 80 (`probe.py --host 192.168.4.x --port 80`).
- If login is rejected: Tapo app → Me → Third-Party Services → **Third-Party Compatibility ON**.
- The ESP32's institute IP is DHCP-assigned; if readings stop with "could not reach", check
  whether it changed (ask the owner to reserve it or update TAPO_HOST).
- `docs/data/readings.json`, `collector/history.csv`, `collector/.publish/` and the venv
  are git-ignored on purpose. Never commit readings to `main`.
- The `data` branch is rewritten every 5 minutes; never build on it or merge it.
- Preview locally with `python scripts/serve.py 8000` (sends no-cache headers);
  `python scripts/make_sample_data.py` creates demo data if there is no real data yet
  (the collector replaces sample data on its first real reading).
- **"At log on" alone is not enough.** The task was first set up at-logon (LogonType
  Interactive) to avoid storing a Windows password. On 2026-12-09 the PC rebooted at 06:32
  for a Windows Update and nobody signed in until 2026-12-11 14:46 — the trigger never
  fired and **56 hours / 676 samples were lost**. It now runs at startup with stored
  credentials. Do not revert this to save a password prompt.
- **`Access is denied.` when registering the task means no elevation**, not a wrong
  password. Storing task credentials requires an elevated PowerShell. When scripting it,
  hard-code the owner's account rather than `$env:USERNAME`, or elevating with a
  different admin account registers the task to run as the wrong user.
- **The collector now runs in Session 0.** An unelevated `Get-CimInstance Win32_Process`
  shows a *blank* `CommandLine` for it, so filtering on `*collector.py*` matches nothing
  and it looks dead when it is fine. Trust `collector/collector.log`, not a process list.
  To restart it: find the PID from an **elevated** shell, `taskkill /PID <pid> /T /F`, then
  `Start-ScheduledTask -TaskName TapoVoltageCollector`. Plain `Stop-ScheduledTask` has
  orphaned the python child before, leaving the OLD code running (the giveaway is a sample
  line with no "Connected to plug" above it). Confirm a restart with a fresh
  "Connected to plug" *and* a "Published to GitHub" line.
- Git Credential Manager **does** reach its GitHub token under the task's batch logon
  (verified 2026-12-11), so no SSH deploy key is needed.

## File map

| Path | Purpose |
|---|---|
| `docs/index.html`, `style.css`, `app.js` | The site. Hand-made SVG charts, no dependencies or build step |
| `docs/config.js` | Title, data URL (`auto`), voltage thresholds (230 V nominal, 216–253 V normal) |
| `collector/plug.py` | Load credentials, connect (tries KLAP v2/v1, AES), `read_values()` |
| `collector/alerts.py` | Voltage-range email alerts; off unless `SMTP_*` is set. `--test-alert` |
| `collector/probe.py` | One-shot diagnostic; `--host a,b,c --port 80` to test several plugs |
| `collector/collector.py` | Sampling loop; `--once`, `--interval`, `--publish`, `--publish-now` |
| `collector/publish.py` | Single-commit force-push of readings.json to `data` |
| `scripts/serve.py`, `scripts/make_sample_data.py` | Local preview server, demo data |
| `.claude/settings.json` | Deny rules protecting the credentials file |

## Ideas the owner mentioned for later

More functionality on the page, e.g. all six plugs (they are all P110s on the ESP32 Wi-Fi;
`probe.py --host` can already reach several), longer history.

Low/high voltage email alerts are **done** (2026-12-08) — see `collector/alerts.py`.
The collector reads SMTP settings once at startup, so restart the task after editing them.
Ask before starting any of these.
