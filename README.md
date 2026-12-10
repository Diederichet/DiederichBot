# DiederichBot

A discord.py bot for a small private server. It offers tarot, a curated quote quiz, interactive trivia, a searchable server quote archive, and optional trivia progression. Windows Task Scheduler and Linux systemd can launch it at boot and supervise it without VS Code.

## Discord setup

1. In your application’s settings, enable **Message Content Intent** under **Bot** for prefix commands and the existing server rule.
2. Install the application in your server with the `bot` and `applications.commands` scopes. Grant View Channels, Send Messages, Embed Links, and Read Message History where members will use the bot. Manage Messages enables deletion by the existing case-insensitive `GOON` filter. Connect allows the existing voice visit.
3. Copy `.env.example` to `.env` and set `DISCORD_TOKEN` to your bot token. If the old installation used `creds.txt`, transfer the value locally. The two curated JSON collections in `data/` require no migration.

See the [Discord Developer Portal](https://discord.com/developers/applications).

| Setting | Default | Effect |
| --- | --- | --- |
| `DISCORD_TOKEN` | Required | Token for the Discord application. |
| `DISCORD_GUILD_ID` | Empty | Publish slash commands globally. Set a server ID for registration in that server only. |
| `SYNC_SLASH_COMMANDS` | `true` | Publish the current slash command set each time the worker starts. |
| `BOT_ANALYTICS` | `true` | Record aggregate command and process data. Set `false` and restart to stop collection. Existing totals stay in SQLite. |

## Run locally

Use Python 3.11 or newer. The project was tested on Python 3.12 with discord.py 2.7.1. Run the commands from the repository root.

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
.\.venv\Scripts\python.exe bot.py
```

**Linux**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
chmod 600 .env
${EDITOR:-nano} .env
.venv/bin/python bot.py
```

Use Ctrl+C to stop a console run. Close it before starting managed hosting.

## Commands

Use `>help` or `/help` for the category menu, or use `>help tarot question` to look up a command.

| Prefix example | Slash command | Behavior |
| --- | --- | --- |
| `>ping` | `/ping` | Show gateway latency and worker uptime. |
| `>eightball Will we win?` | `/eightball` | Ask a yes/no question. |
| `>fact` | `/fact` | Get a Popcat fact or a built-in fact if the service is unavailable. |
| `>age Ada` | | Send the supplied name to Agify for an age estimate. |
| `>bbquote` or `>bbquote quiz` | | Read a curated quote or guess the author within two minutes. |
| `>tarot random` or `>tarot question What should I focus on?` | | Draw a card and read its upright meaning. |
| `>balls` or `>balls @member` | | Send the original GIF or include a member in the reply. |
| `>join` | | Visit your voice channel for five seconds. |
| `>trivia science hard` | `/trivia` | Choose an answer within 30 seconds. Filter by science, geography, or culture and by easy or hard. |
| `>dice 2d6+3` | `/dice` | Roll dice with an optional signed modifier. |
| `>choose pizza \| burgers` | `/choose` | Choose among up to 20 options separated by a pipe. |
| `>quote` | `/quote random` | Read a random saved quote from this server. |
| `>quote add "Display Name" A memorable line` | `/quote add` | Save a quote and its speaker. |
| `>quote search memorable` | `/quote search` | Find up to five matching quotes. Leave the search blank for recent quotes. |
| `>quote remove 12` | `/quote remove` | Remove your submission. Members with Manage Server can remove any quote in their server. |
| `>profile on`, `>profile`, `>profile off` | `/profile` | Opt in, view your trivia stats, or delete your profile. |
| `>leaderboard` | `/leaderboard` | Show the server’s top ten players by XP. |
| `>progression on` or `>progression off` | `/progression` | Enable or pause progression. Requires Manage Server. |
| `>botstats` in a DM | | Application owner only. Show uptime, gateway latency, SQLite health, extensions, and 30-day activity. |

Progression starts disabled in each server. When enabled, only opt-in members accumulate stats. Correct trivia answers grant 10 XP at most once per minute, with one level per 100 XP. Disabling progression pauses tracking and hides standings. Members can delete their profiles while progression is paused. Trivia is available with either setting.

Analytics store daily counts by command, first-response timings, command errors, answered trivia and quote rounds, and process starts. They contain no user or server identifiers or message text. Command errors are framework-level failures, and start counts include manual starts. Quotes store submitted text, speaker, server, and submitter ID. Progression stores the server ID, player ID, and trivia totals. Members with access to bot commands can search the server’s archive.

## Unattended hosting

The scheduler starts a supervisor that launches the worker. Worker crashes trigger retries after 5, 10, 20, 40, 80, 160, and then 300 seconds until recovery. Five minutes of worker uptime resets the next delay to five seconds. Duplicate workers in the same checkout are blocked by an OS file lock. The operator stop command gives the worker time to close its Discord gateway, voice connections, and HTTP session. discord.py handles broken gateway connections and resumes sessions when Discord permits. Invalid credentials, missing privileged intent, and instance conflicts require operator action.

The worker writes `runtime/logs/bot.log`. The supervisor writes `runtime/logs/supervisor.log` with restart and exit information. Each rotates at about 2 MB and keeps five previous files.

### Windows Task Scheduler

Use a machine-wide Python installation that the built-in **Local Service** account can read and execute. Run the Windows local setup once and stop the console bot. Keep the checkout and virtual environment on a local drive at a stable path. In an elevated PowerShell opened to the repository root, grant Local Service access and register the task.

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
$Operator = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
New-Item -ItemType Directory -Path runtime -Force | Out-Null
icacls . /grant '*S-1-5-19:(OI)(CI)RX'
icacls .env /inheritance:r /grant:r "*S-1-5-19:R" "*S-1-5-18:F" "*S-1-5-32-544:F" "${Operator}:F"
icacls runtime /inheritance:r /grant:r '*S-1-5-19:(OI)(CI)M' '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' "${Operator}:(OI)(CI)F"
.\deploy\windows.ps1 Install
.\deploy\windows.ps1 Start
.\deploy\windows.ps1 Status
.\deploy\windows.ps1 Logs
```

The task starts at boot before interactive sign-in and has no run-time limit. The worker requests Windows system idle sleep inhibition while running and releases it on shutdown or process exit. The display can turn off. Explicit sleep, lid closure, or shutdown can still pause the machine. [Microsoft Windows execution state documentation](https://learn.microsoft.com/en-us/windows/desktop/api/winbase/nf-winbase-setthreadexecutionstate).

Use `.\deploy\windows.ps1 Stop`, `Restart`, `Status`, or `Logs` as needed. `Update` stops the task, upgrades packages allowed by `requirements.txt`, checks them, and starts it. `Uninstall` stops and unregisters the task while retaining runtime data. Use the script’s stop action for a graceful shutdown.

### Linux and Debian with systemd

Use a host with systemd and install Python 3, its venv package, and root access for service installation. Debian provides the Python packages as `python3` and `python3-venv`. From the repository root, install a copy under `/opt/diederichbot`. Run the first three commands once.

```bash
sudo useradd --system --user-group --no-create-home --shell /usr/sbin/nologin diederichbot
sudo install -d -o "$(id -un)" -m 0755 /opt/diederichbot
sudo install -d -o diederichbot -g diederichbot -m 0700 /opt/diederichbot/runtime
cp -r bot.py diederich functions data deploy requirements.txt .env.example /opt/diederichbot/
cd /opt/diederichbot
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
${EDITOR:-nano} .env
sudo chown root:diederichbot .env
sudo chmod 640 .env
sudo install -m 0644 deploy/diederichbot.service /etc/systemd/system/diederichbot.service
sudo systemd-analyze verify /etc/systemd/system/diederichbot.service
sudo systemctl daemon-reload
sudo systemctl enable --now diederichbot
sudo systemctl status diederichbot
```

On a host that can suspend, install the sleep-inhibitor drop-in. It requires a running systemd-logind. If the service account is denied permission to inhibit sleep, install the supplied PolicyKit rule on hosts with polkit. The rule grants the dedicated account permission to take a sleep inhibitor. The inhibitor is released when the service exits. [systemd-inhibit manual](https://www.freedesktop.org/software/systemd/man/latest/systemd-inhibit.html).

```bash
cd /opt/diederichbot
sudo install -D -m 0644 deploy/linux-inhibit.conf /etc/systemd/system/diederichbot.service.d/sleep.conf
# Run only if the dedicated account needs the PolicyKit permission:
# sudo install -m 0644 deploy/49-diederichbot-inhibit.rules /etc/polkit-1/rules.d/49-diederichbot-inhibit.rules
sudo systemctl daemon-reload
sudo systemctl restart diederichbot
systemd-inhibit --list
```

| Action | Command |
| --- | --- |
| Start, stop, restart | `sudo systemctl start diederichbot`, `sudo systemctl stop diederichbot`, `sudo systemctl restart diederichbot` |
| Status | `systemctl status diederichbot` |
| Recent logs | `sudo journalctl -u diederichbot -n 100` or `sudo tail -n 50 /opt/diederichbot/runtime/logs/bot.log` |
| Update dependencies | Stop the service. Run `.venv/bin/python -m pip install --upgrade -r requirements.txt` and `.venv/bin/python -m pip check` from `/opt/diederichbot` as its deploy user. Start after both succeed. |
| Uninstall | Run `sudo systemctl disable --now diederichbot`, remove `/etc/systemd/system/diederichbot.service` and any installed sleep drop-in or PolicyKit rule above, then run `sudo systemctl daemon-reload`. Preserve `runtime/` to keep data. |

systemd restarts a failed supervisor after 30 seconds. Each OS starts at boot unless its task or service is disabled. A process lock applies per checkout. Run a single checkout per bot token.

## Backup and recovery

SQLite lives at `runtime/bot.sqlite3`. Use the built-in online backup command from the repository root with a new destination in a private, existing directory. On Linux the caller needs access to the database and its sidecar files, for example by running as the service user with a writable backup directory.

```powershell
.\.venv\Scripts\python.exe bot.py --backup runtime\backup-2026-12-10.sqlite3
```

```bash
cd /opt/diederichbot
sudo -u diederichbot .venv/bin/python bot.py --backup runtime/backup-2026-12-10.sqlite3
```

Copy backups to protected storage. To restore, stop the service, move the old database and any matching `-wal` and `-shm` files aside together, copy the backup to `runtime/bot.sqlite3`, restore service-account ownership and access, and start the service. Verify with `>botstats` in an owner DM and check a known quote or profile.

## Troubleshooting

- **Worker stops after startup.** Read both log files. Check the token, Message Content Intent, configuration values, and whether a console worker is already running.
- **Windows task starts but produces no logs.** Verify that Local Service can traverse the checkout path, read the base Python installation and `.env`, and write to `runtime/`. Check Task Scheduler’s last result and history.
- **Slash commands are missing.** Check the app installation scopes, `DISCORD_GUILD_ID`, and sync logs. Previously published commands at another scope persist on Discord until cleared at that scope.
- **Deletion or voice fails.** Check the bot’s permissions in the specific channel. Voice also needs the dependencies in `requirements.txt` and network access to Discord’s voice servers.
- **The host sleeps.** On Windows, use `powercfg /requests` while the worker runs. On Linux, use `systemd-inhibit --list` and inspect the unit journal. Verify the behavior on the actual host.

## Development

Add commands in a cog under `functions/` with an asynchronous `setup(bot)`. Register the extension in `diederich/client.py`, place it in the help category map if needed, and add a command example here. Use a hybrid command for features that work through both prefix and slash invocation. Keep business rules and SQLite access in `diederich/` and platform files in `deploy/`. Update the schema version and test migration when changing persistent data.

```text
python -m unittest discover -s tests
python -m pip check
ruff check --isolated --target-version py311 --select E4,E7,E9,F,I,UP bot.py diederich functions deploy tests
ruff format --check --isolated --target-version py311 bot.py diederich functions deploy tests
pip-audit -r requirements.txt
```

## Roadmap

1. Add persistent reminders and birthday reminders with per-user opt-in, configurable time zones, and restart-safe delivery.
2. Expand the trivia bank and add a daily challenge with one scored attempt per server member.
3. Add scheduled local backups with retention and a periodic restore test.
4. Add native Discord polls or random teams based on the server’s activity.
