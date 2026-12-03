"""Paths and JSON persistence for newsletter data."""

import json
import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(REPO_ROOT, "data")
SUBSCRIBERS_FILE = os.path.join(DATA_DIR, "subscribers.json")
SENT_SEMINARS_FILE = os.path.join(DATA_DIR, "sent_seminars.json")
NOTICE_QUEUE_FILE = os.path.join(DATA_DIR, "notice_queue.json")
PROCESSED_EMAILS_FILE = os.path.join(DATA_DIR, "processed_emails.json")
EVENTS_IMG_DIR = os.path.join(REPO_ROOT, "assets", "images", "events")

os.makedirs(DATA_DIR, exist_ok=True)

def load_json(filepath, default):
    if os.path.exists(filepath):
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return default
    return default

def save_json(filepath, data):
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    # Automatically recompile Excel sheet and sync if subscribers changed
    if "subscribers.json" in filepath:
        try:
            import subprocess
            sync_script = os.path.join(os.path.dirname(__file__), "sync_sharif_cloud.py")
            if os.path.exists(sync_script):
                subprocess.run([sys.executable, sync_script], capture_output=True)
        except Exception as e:
            print(f"Auto-sync trigger warning: {e}")
