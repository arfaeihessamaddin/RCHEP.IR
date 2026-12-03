#!/usr/bin/env python3
"""Command-line entry point for the RCHEP newsletter."""

import os
import sys

from mail_delivery import _load_send_guard, send_smtp_email
from newsletter_notices import broadcast_notice, broadcast_seminar, send_queued_notices
from newsletter_subscriptions import add_confirmed_contacts, process_mailbox
from newsletter_welcome import send_one_time_welcome

if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else "process"
    if action == "process":
        process_mailbox()
    elif action in ("send-notices", "notices"):
        send_queued_notices()
    elif action == "dry-run-notices":
        os.environ["RCHEP_DRY_RUN"] = "1"
        send_queued_notices()
    elif action in ("welcome-once", "welcome"):
        send_one_time_welcome()
    elif action == "broadcast":
        # test / sample broadcast call
        pass
