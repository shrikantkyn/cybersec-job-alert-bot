import argparse
import html
import json
import logging
import os
import re
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit

import pandas as pd
import requests
from dotenv import load_dotenv
from jobspy import scrape_jobs

import config

ENV_FILE = ".env"


def load_credentials() -> tuple[str, str]:
    load_dotenv(ENV_FILE, override=True)
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    return token, chat_id


def save_chat_id_to_env(chat_id: str) -> None:
    if not os.path.exists(ENV_FILE):
        return
    try:
        with open(ENV_FILE, "r", encoding="utf-8") as f:
            content = f.read()
        if re.search(r"^TELEGRAM_CHAT_ID=.*$", content, flags=re.MULTILINE):
            content = re.sub(
                r"^TELEGRAM_CHAT_ID=.*$",
                f"TELEGRAM_CHAT_ID={chat_id}",
                content,
                flags=re.MULTILINE,
            )
        else:
            content = content.rstrip() + f"\nTELEGRAM_CHAT_ID={chat_id}\n"
        with open(ENV_FILE, "w", encoding="utf-8") as f:
            f.write(content)
    except Exception as exc:
        print(f"[WARN] Could not save TELEGRAM_CHAT_ID to .env: {exc}")


def redact_secrets(text, token: str = "") -> str:
    cleaned = re.sub(r"/bot[^/\s]+/", "/bot<REDACTED>/", str(text))
    if token:
        cleaned = cleaned.replace(token, "<REDACTED>")
    return cleaned


def auto_detect_chat_id(token: str, wait_for_user: bool = True) -> str:
    """Automatically grabs your Telegram Chat ID once you message the bot."""
    url = f"https://api.telegram.org/bot{token}/getUpdates"
    prompted = False

    while True:
        try:
            resp = requests.get(url, timeout=15)
            if resp.status_code == 200:
                data = resp.json()
                results = data.get("result", [])
                for update in reversed(results):
                    msg = (
                        update.get("message")
                        or update.get("edited_message")
                        or update.get("channel_post")
                        or {}
                    )
                    chat = msg.get("chat", {})
                    if chat.get("id"):
                        detected_id = str(chat["id"])
                        print(f"[OK] Auto-detected your Telegram Chat ID: {detected_id}")
                        save_chat_id_to_env(detected_id)
                        return detected_id
        except Exception as exc:
            print(f"[WARN] Waiting for Telegram connection: {redact_secrets(exc, token)}")

        if not wait_for_user:
            return ""

        if not prompted:
            print("\n" + "=" * 60)
            print("ONE-TIME STEP: Open Telegram, open @sabretech1809bot,")
            print("and send 'hi' (or tap Start). Waiting automatically...")
            print("=" * 60 + "\n")
            prompted = True

        time.sleep(5)


def load_seen_jobs() -> list:
    if not os.path.exists(config.SEEN_FILE):
        return []
    try:
        with open(config.SEEN_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception as exc:
        print(f"[WARN] Could not read {config.SEEN_FILE}: {exc}")
        return []


def save_seen_jobs(seen_list: list) -> None:
    trimmed = seen_list[-config.MAX_SEEN_HISTORY :]
    with open(config.SEEN_FILE, "w", encoding="utf-8") as f:
        json.dump(trimmed, f, indent=2)


def clean_str(value) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    text = str(value).strip()
    return "" if text.lower() in {"nan", "none", "null"} else text


def is_remote_job(job: dict) -> bool:
    flag = job.get("is_remote")
    if isinstance(flag, bool) and flag:
        return True
    if str(flag).strip().lower() == "true":
        return True

    combined = " ".join(
        [
            clean_str(job.get("title")),
            clean_str(job.get("location")),
            clean_str(job.get("description")),
        ]
    ).lower()
    return any(kw in combined for kw in config.REMOTE_KEYWORDS)


def is_night_shift_job(job: dict) -> bool:
    combined = " ".join(
        [
            clean_str(job.get("title")),
            clean_str(job.get("description")),
        ]
    ).lower()
    return any(kw in combined for kw in config.NIGHT_SHIFT_KEYWORDS)


def passes_filters(job: dict, remote_match: bool, night_shift_match: bool) -> bool:
    title = clean_str(job.get("title")).lower()
    description = clean_str(job.get("description")).lower()
    combined = f"{title} {description}"

    if not title:
        return False

    if any(bad in title for bad in config.EXCLUDE_TITLE_KEYWORDS):
        return False

    if config.TITLE_ROLE_KEYWORDS and not any(
        role_kw in title for role_kw in config.TITLE_ROLE_KEYWORDS
    ):
        return False

    if config.SECURITY_KEYWORDS and not any(
        sec_kw in combined for sec_kw in config.SECURITY_KEYWORDS
    ):
        return False

    if config.STRICT_REMOTE_ONLY and not remote_match:
        return False

    if config.STRICT_NIGHT_SHIFT_ONLY and not night_shift_match:
        return False

    return True


def send_telegram_message(token: str, chat_id: str, text: str) -> bool:
    if not token or not chat_id:
        print("[ERROR] Missing Telegram token or chat ID.")
        return False

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }

    try:
        resp = requests.post(url, json=payload, timeout=15)
        if resp.status_code == 200:
            return True
        print(f"[ERROR] Telegram API ({resp.status_code}): {resp.text}")
        return False
    except Exception as exc:
        print(f"[ERROR] Failed to send Telegram message: {redact_secrets(exc, token)}")
        return False


def format_job_alert(job: dict, remote_match: bool, night_shift_match: bool) -> str:
    title = html.escape(clean_str(job.get("title")) or "Untitled Role")
    company = html.escape(clean_str(job.get("company")) or "Unknown Company")
    location = html.escape(clean_str(job.get("location")) or "Not specified")
    site = html.escape((clean_str(job.get("site")) or "Portal").capitalize())
    date_posted = html.escape(clean_str(job.get("date_posted")) or "Just posted")
    job_url = clean_str(job.get("job_url_direct")) or clean_str(job.get("job_url"))

    badges = []
    if remote_match:
        badges.append("REMOTE")
    if night_shift_match:
        badges.append("NIGHT / US SHIFT")
    badge_line = f"<b>[{' | '.join(badges)}]</b>\n" if badges else ""

    lines = [
        badge_line + f"<b>{title}</b>",
        f"Company: {company}",
        f"Location: {location}",
        f"Posted: {date_posted}",
        f"Source: {site}",
    ]
    if job_url:
        lines.append(f'<a href="{html.escape(job_url, quote=True)}">Apply Now</a>')

    return "\n".join(lines)


ID_QUERY_PARAMS = ("jk", "vjk", "jl", "joblistingid", "jobid", "id")
GENERIC_JOB_PATHS = {"", "/viewjob", "/job-listing/j"}
BOT_REPLY_TRIGGERS = {"hi", "hello", "hey", "ping", "/start", "/status", "/help"}


class RateLimitCounter(logging.Handler):
    """Counts HTTP 429 rate-limit log lines emitted by jobspy scrapers."""

    def __init__(self):
        super().__init__(level=logging.WARNING)
        self._lock = threading.Lock()
        self.count = 0

    def reset(self) -> None:
        with self._lock:
            self.count = 0

    def get(self) -> int:
        with self._lock:
            return self.count

    def emit(self, record: logging.LogRecord) -> None:
        msg = record.getMessage().lower()
        if "429" in msg or "rate limit" in msg:
            with self._lock:
                self.count += 1


def build_job_key(job: dict) -> str:
    url = clean_str(job.get("job_url"))
    if url:
        parts = urlsplit(url)
        query_items = parse_qs(parts.query)
        id_params = []
        for param_key in ID_QUERY_PARAMS:
            for k, vals in query_items.items():
                if k.lower() == param_key and vals and vals[0].strip():
                    id_params.append((param_key, vals[0].strip()))
                    break
        if id_params:
            return urlunsplit(
                (parts.scheme, parts.netloc, parts.path, urlencode(id_params), "")
            )
        # Generic endpoints without an ID query param (e.g. /viewjob) collapse
        # distinct listings together, so fall back to job metadata.
        path_lower = parts.path.rstrip("/").lower()
        if path_lower not in GENERIC_JOB_PATHS:
            return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
    title = clean_str(job.get("title")).lower()
    company = clean_str(job.get("company")).lower()
    location = clean_str(job.get("location")).lower()
    return f"{title}|{company}|{location}"


def get_initial_update_offset(token: str) -> int:
    """Returns next update_id so pre-existing messages don't trigger stale replies."""
    url = f"https://api.telegram.org/bot{token}/getUpdates"
    try:
        resp = requests.get(url, params={"offset": -1, "limit": 1, "timeout": 0}, timeout=15)
        if resp.status_code == 200:
            results = resp.json().get("result", [])
            if results:
                return int(results[-1]["update_id"]) + 1
    except Exception as exc:
        print(f"[WARN] Could not initialize Telegram update offset: {redact_secrets(exc, token)}")
    return 0


def format_status_message(state: dict, state_lock: threading.Lock) -> str:
    now_ts = time.time()
    with state_lock:
        scanning = state["scanning"]
        last_scan_at = state["last_scan_at"]
        last_scan_alerts = state["last_scan_alerts"]
        last_scan_429s = state["last_scan_429s"]
        last_scan_errors = state["last_scan_errors"]
        total_session_alerts = state["total_session_alerts"]
        next_scan_ts = state["next_scan_ts"]
        tracked_count = state["tracked_count"]

    if scanning:
        scan_line = "Status: Scanning portals now..."
        next_line = "Next scan: after current scan finishes"
    else:
        scan_line = "Status: Idle (waiting for next scan)"
        if next_scan_ts is not None:
            mins_left = max(0, int(round((next_scan_ts - now_ts) / 60)))
            next_line = f"Next scan: in ~{mins_left} min"
        else:
            next_line = f"Next scan: every {config.CHECK_INTERVAL_MINUTES} min"

    if last_scan_at:
        last_line = (
            f"Last scan: {last_scan_at} "
            f"({last_scan_alerts} sent, {last_scan_429s} rate-limit warnings, "
            f"{last_scan_errors} query errors)"
        )
    else:
        last_line = "Last scan: not completed yet"

    return "\n".join(
        [
            "<b>Cybersecurity PM Job Alert Bot is LIVE</b>",
            scan_line,
            last_line,
            next_line,
            f"Tracked seen jobs: {tracked_count} | Alerts sent this session: {total_session_alerts}",
            "Send <code>/status</code> or <code>hi</code> anytime to check in.",
        ]
    )


def telegram_command_listener(
    token: str, chat_id: str, state: dict, state_lock: threading.Lock
) -> None:
    """Long-polls Telegram updates so the bot responds to hi / /status / /start / ping."""
    url = f"https://api.telegram.org/bot{token}/getUpdates"
    offset = get_initial_update_offset(token)

    while True:
        try:
            resp = requests.get(
                url,
                params={"offset": offset, "timeout": 25},
                timeout=35,
            )
            if resp.status_code == 409:
                print("[WARN] Telegram getUpdates conflict (another instance running?); retrying in 15s.")
                time.sleep(15)
                continue
            if resp.status_code != 200:
                time.sleep(10)
                continue

            results = resp.json().get("result", [])
            for update in results:
                update_id = update.get("update_id")
                if update_id is not None:
                    offset = int(update_id) + 1

                msg = update.get("message") or {}
                sender_chat_id = str(msg.get("chat", {}).get("id", ""))
                if sender_chat_id != str(chat_id):
                    continue

                raw_text = clean_str(msg.get("text")).lower()
                command = raw_text.split()[0].split("@")[0] if raw_text else ""
                if command in BOT_REPLY_TRIGGERS:
                    send_telegram_message(
                        token, chat_id, format_status_message(state, state_lock)
                    )
        except Exception as exc:
            print(f"[WARN] Telegram listener error: {redact_secrets(exc, token)}")
            time.sleep(10)


def run_once(
    token: str,
    chat_id: str,
    is_first_startup: bool = False,
    rate_limit_counter: RateLimitCounter | None = None,
) -> dict:
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    seen_list = load_seen_jobs()
    seen_set = set(seen_list)

    if rate_limit_counter is not None:
        rate_limit_counter.reset()

    hours_window = config.FIRST_RUN_HOURS_OLD if len(seen_list) == 0 else config.HOURS_OLD
    print(f"\n=== Scanning jobs (last {hours_window}h) at {now_str} ===")

    new_alerts = 0
    query_errors = 0
    site_counts = {s: 0 for s in config.SITES}

    for term in config.SEARCH_TERMS:
        for location in config.LOCATIONS:
            print(f"Checking: '{term}' in '{location}'...")
            try:
                jobs_df = scrape_jobs(
                    site_name=config.SITES,
                    search_term=term,
                    location=location,
                    country_indeed="India",
                    results_wanted=config.RESULTS_WANTED,
                    hours_old=hours_window,
                    fetch_description=config.FETCH_DESCRIPTION,
                )
            except Exception as exc:
                query_errors += 1
                print(f"[WARN] Skipped '{term}' in '{location}' due to portal error: {exc}")
                continue

            if jobs_df is None or jobs_df.empty:
                time.sleep(config.QUERY_DELAY_SECONDS)
                continue

            for _, row in jobs_df.iterrows():
                job = row.to_dict()
                site_name = clean_str(job.get("site")).lower()
                if site_name:
                    site_counts[site_name] = site_counts.get(site_name, 0) + 1
                job_key = build_job_key(job)

                if not job_key or job_key in seen_set:
                    continue

                remote_match = is_remote_job(job)
                night_shift_match = is_night_shift_job(job)

                if not passes_filters(job, remote_match, night_shift_match):
                    continue

                seen_set.add(job_key)
                seen_list.append(job_key)

                msg = format_job_alert(job, remote_match, night_shift_match)
                if send_telegram_message(token, chat_id, msg):
                    new_alerts += 1
                    print(f"[SENT] {clean_str(job.get('title'))} @ {clean_str(job.get('company'))}")
                    time.sleep(config.TELEGRAM_DELAY_SECONDS)

            time.sleep(config.QUERY_DELAY_SECONDS)

    if new_alerts > 0:
        save_seen_jobs(seen_list)

    rate_limit_warnings = rate_limit_counter.get() if rate_limit_counter is not None else 0
    ist_str = datetime.now(timezone(timedelta(hours=5, minutes=30))).strftime(
        "%Y-%m-%d %H:%M IST"
    )
    counts_str = ", ".join(f"{s.capitalize()}: {n}" for s, n in site_counts.items())
    print(
        f"=== Scan complete. Sent {new_alerts} new alert(s) | "
        f"Raw results ({counts_str}) | "
        f"{rate_limit_warnings} rate-limit warning(s), {query_errors} query error(s). ==="
    )
    if new_alerts == 0:
        if is_first_startup:
            send_telegram_message(
                token,
                chat_id,
                "First scan finished. No matching roles in the current window yet — "
                f"I will keep checking every {config.CHECK_INTERVAL_MINUTES} minutes and ping you the moment one drops.",
            )
        elif config.SEND_HEARTBEAT_WHEN_EMPTY:
            send_telegram_message(
                token,
                chat_id,
                "<b>30-min check complete</b>\n"
                f"Time: {ist_str}\n"
                f"New matching jobs: 0 (last {hours_window}h)\n"
                f"Raw found: {counts_str}\n"
                f"Rate-limit warnings: {rate_limit_warnings} | Query errors: {query_errors}\n"
                f"Tracked jobs: {len(seen_list)}",
            )
    return {
        "new_alerts": new_alerts,
        "rate_limit_warnings": rate_limit_warnings,
        "query_errors": query_errors,
        "tracked_count": len(seen_list),
        "finished_at": datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %Z"),
    }


def main():
    parser = argparse.ArgumentParser(description="Cybersecurity PM Instant Job Alert Bot")
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run a single scan and exit (used by GitHub Actions).",
    )
    args = parser.parse_args()

    token, chat_id = load_credentials()
    if not token:
        print("[ERROR] TELEGRAM_BOT_TOKEN is missing in .env.")
        sys.exit(1)

    if not chat_id:
        chat_id = auto_detect_chat_id(token, wait_for_user=not args.once)
        if not chat_id:
            print("[ERROR] No Chat ID found. Send 'hi' to @sabretech1809bot first.")
            sys.exit(1)

    rate_limit_counter = RateLimitCounter()
    logging.getLogger("jobspy").addHandler(rate_limit_counter)

    if args.once:
        run_once(token, chat_id, rate_limit_counter=rate_limit_counter)
        return

    # Continuous local mode (default when user runs the project in Antigravity)
    state_lock = threading.Lock()
    state = {
        "scanning": False,
        "last_scan_at": None,
        "last_scan_alerts": 0,
        "last_scan_429s": 0,
        "last_scan_errors": 0,
        "total_session_alerts": 0,
        "next_scan_ts": None,
        "tracked_count": len(load_seen_jobs()),
    }

    listener = threading.Thread(
        target=telegram_command_listener,
        args=(token, chat_id, state, state_lock),
        daemon=True,
    )
    listener.start()

    send_telegram_message(
        token,
        chat_id,
        "<b>Cybersecurity PM Job Alert Bot is LIVE</b>\n"
        "Portals: LinkedIn, Naukri, Indeed, Glassdoor\n"
        "Locations: Thane, Navi Mumbai, Pune, Mohali, Remote (India)\n"
        f"Checking every {config.CHECK_INTERVAL_MINUTES} minutes...\n"
        "Send <code>/status</code> or <code>hi</code> anytime to check in.",
    )

    first = True
    while True:
        with state_lock:
            state["scanning"] = True
            state["next_scan_ts"] = None
        summary = run_once(
            token,
            chat_id,
            is_first_startup=first,
            rate_limit_counter=rate_limit_counter,
        )
        first = False
        sleep_seconds = config.CHECK_INTERVAL_MINUTES * 60
        with state_lock:
            state["scanning"] = False
            state["last_scan_at"] = summary["finished_at"]
            state["last_scan_alerts"] = summary["new_alerts"]
            state["last_scan_429s"] = summary["rate_limit_warnings"]
            state["last_scan_errors"] = summary["query_errors"]
            state["total_session_alerts"] += summary["new_alerts"]
            state["tracked_count"] = summary["tracked_count"]
            state["next_scan_ts"] = time.time() + sleep_seconds
        print(f"Sleeping {config.CHECK_INTERVAL_MINUTES} minutes before next scan...")
        time.sleep(sleep_seconds)


if __name__ == "__main__":
    main()
