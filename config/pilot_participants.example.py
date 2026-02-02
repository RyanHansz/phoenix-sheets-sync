"""
Pilot participant email whitelist.

Only logs from these users will be synced to the "All Logs" (filtered) tab.
The unfiltered tab receives all logs regardless of this list.

SETUP:
1. Copy this file to pilot_participants.py
2. Add your pilot participant emails

    cp config/pilot_participants.example.py config/pilot_participants.py
"""

PILOT_EMAILS = {
    # Add pilot participant emails here
    # Example:
    # "user1@organization.org",
    # "user2@organization.org",
    # "user3@otherdomain.com",
}

# Create lowercase version for case-insensitive matching
PILOT_EMAILS_LOWER = {email.lower() for email in PILOT_EMAILS}


def is_pilot_participant(email: str) -> bool:
    """Check if email belongs to a pilot participant."""
    if not email:
        return False
    return email.lower() in PILOT_EMAILS_LOWER
