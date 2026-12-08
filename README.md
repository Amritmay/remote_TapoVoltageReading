# Room Voltage

A public webpage that plots mains voltage, current and power from a Tapo P110 smart plug
on a campus network.

```
Tapo plug ──(TP-Link login)──> collector.py on an always-on campus PC
                                  │ every 5 min → readings.json (30 days)
                                  ▼ force-push to the `data` branch
                 GitHub repo ──> GitHub Pages (docs/) ── anyone can view
```

GitHub Pages only hosts static files and the plug is on a private campus address, so a
collector on the campus network reads the plug and publishes a JSON file. The page only
reads that file. No credentials are ever published.

**Setting this up on a new machine?** Open the folder in Claude Code and ask it to continue
the setup. [CLAUDE.md](CLAUDE.md) has the full checklist.

## Quick start

```bash
python3 -m venv collector/.venv && collector/.venv/bin/pip install -r collector/requirements.txt
```

Create your credentials file **outside the repo** at `~/.config/tapo-voltage/credentials.env`
(Windows: `%USERPROFILE%\.config\tapo-voltage\credentials.env`), using
`collector/credentials.env.example` as a template. Then:

```bash
collector/.venv/bin/python collector/probe.py                  # check login + what the plug reports
```

```bash
collector/.venv/bin/python collector/collector.py --publish    # run forever, push to GitHub
```

```bash
python3 scripts/serve.py                                       # local preview at http://127.0.0.1:8000
```

On Windows, use `collector\.venv\Scripts\python.exe` instead of `collector/.venv/bin/python`.

If the probe can't log in, enable **Tapo app → Me → Third-Party Services →
Third-Party Compatibility**.

## Voltage alerts (optional)

The collector can email you when voltage leaves the normal band. Add the `SMTP_*` and
`ALERT_TO` lines from `collector/credentials.env.example` to your credentials file, then
restart the collector (settings are read once at startup).

`ALERT_TO` takes one address or several, separated by commas (semicolons also work):

```
ALERT_TO=you@iitk.ac.in, labmate@iitk.ac.in
```

Everyone listed is in the To header, so they can see each other.

Check it works without waiting for a real excursion:

```bash
collector/.venv/bin/python collector/collector.py --test-alert
```

You get one email when the voltage has been outside 216-253 V for two readings in a row,
and one when it returns to normal. Requiring two consecutive readings keeps a single
glitched sample from mailing you. With no `SMTP_*` lines, alerting stays off.

## GitHub Pages

Settings → Pages → Deploy from a branch → `main` / `/docs`. The page finds its data at
`https://raw.githubusercontent.com/<user>/<repo>/data/readings.json` automatically.

## Configuration

`docs/config.js` sets the page title, data URL and voltage thresholds (230 V nominal,
216–253 V normal, per Indian supply tolerance).
