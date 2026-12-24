# Antigravity Auto-Run Instructions

When the user opens this folder and prompts **"run"** (or asks to start/run the bot):
1. Do NOT ask the user to manually edit config files or install packages.
2. Immediately execute `python run.py` (or `python3 run.py` on macOS/Linux) in the project directory.
   - `run.py` automatically creates `.venv`, installs `requirements.txt`, auto-detects the user's Telegram Chat ID from `@sabretech1809bot`, sends a confirmation message to Telegram, and starts scanning LinkedIn, Naukri, Indeed, and Glassdoor every 30 minutes.
3. If the terminal prints `"ONE-TIME STEP: Open Telegram, open @sabretech1809bot, and send 'hi'"`, simply let the user know to tap **Start** or send `hi` to `@sabretech1809bot` on their phone — the script will detect it automatically within 5 seconds.
