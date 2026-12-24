# =============================================================================
# Job Alert Bot Settings
# =============================================================================

# Job portals to scan
SITES = ["linkedin", "naukri", "indeed", "glassdoor"]

# Job titles to search (keep concise to avoid LinkedIn 429 throttling)
SEARCH_TERMS = [
    "Cybersecurity Project Manager",
    "Security Project Manager",
    "Information Security Project Manager",
    "Cloud Security Project Manager",
    "Cybersecurity Program Manager",
]

# Target cities ("India" catches pan-India Remote openings)
LOCATIONS = [
    "Thane",
    "Navi Mumbai",
    "Pune",
    "Mohali",
    "India",
]

# Freshness settings
FIRST_RUN_HOURS_OLD = 24   # First run checks last 24 hrs so you see alerts immediately
HOURS_OLD = 2              # Every 30-min check after that grabs only brand-new postings
RESULTS_WANTED = 10        # 10 matches LinkedIn's page size to avoid extra page requests
FETCH_DESCRIPTION = False  # Keep False for speed and rate-limit safety

# Work mode & shift filtering
# Many recruiters forget to tick "Remote" or write "Night Shift" in short previews.
# False = send all matching Cybersecurity PM jobs and highlight [REMOTE] / [NIGHT SHIFT]
# True  = ONLY send jobs that explicitly mention Remote or Night Shift
STRICT_REMOTE_ONLY = False
STRICT_NIGHT_SHIFT_ONLY = False

# Filtering keywords
TITLE_ROLE_KEYWORDS = [
    "project manager",
    "program manager",
    "delivery manager",
    "engagement manager",
    "pmo",
    "scrum master",
    "security manager",
]

SECURITY_KEYWORDS = [
    "cyber",
    "security",
    "infosec",
    "devsecops",
    "cloud security",
    "soc",
    "siem",
    "iam",
    "pam",
    "grc",
    "cspm",
    "cnapp",
    "vulnerability",
    "zero trust",
    "iso 27001",
    "nist",
]

EXCLUDE_TITLE_KEYWORDS = [
    "intern",
    "fresher",
    "trainee",
    "sales",
    "business development",
    "recruiter",
]

REMOTE_KEYWORDS = [
    "remote",
    "work from home",
    "wfh",
    "anywhere",
    "telecommute",
    "home based",
    "virtual",
]

NIGHT_SHIFT_KEYWORDS = [
    "night shift",
    "us shift",
    "usa shift",
    "est",
    "pst",
    "cst",
    "mst",
    "americas shift",
    "evening shift",
    "uk shift",
    "rotational shift",
    "24x7",
    "24/7",
    "graveyard",
]

# History & timing
SEEN_FILE = "seen_jobs.json"
MAX_SEEN_HISTORY = 3000
QUERY_DELAY_SECONDS = 8
TELEGRAM_DELAY_SECONDS = 1
CHECK_INTERVAL_MINUTES = 30
SEND_HEARTBEAT_WHEN_EMPTY = True  # Send a short Telegram ping even if 0 new jobs matched
