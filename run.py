"""Single-command launcher for Antigravity or local terminal."""
import os
import subprocess
import sys


def main():
    venv_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv")
    if os.name == "nt":
        venv_python = os.path.join(venv_dir, "Scripts", "python.exe")
    else:
        venv_python = os.path.join(venv_dir, "bin", "python")

    if not os.path.exists(venv_python):
        print("[1/2] Setting up Python environment (one-time)...")
        subprocess.check_call([sys.executable, "-m", "venv", venv_dir])
        print("[2/2] Installing job scraper packages (one-time)...")
        subprocess.check_call([venv_python, "-m", "pip", "install", "--upgrade", "pip"])
        subprocess.check_call([venv_python, "-m", "pip", "install", "-r", "requirements.txt"])

    print("Starting Cybersecurity PM Job Alert Bot...", flush=True)
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    args = [venv_python, "-u", "job_alert.py"] + sys.argv[1:]
    subprocess.check_call(args, env=env)


if __name__ == "__main__":
    main()
