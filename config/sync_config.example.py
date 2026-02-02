"""
Configuration for Phoenix to Google Sheets sync.

SETUP:
1. Copy this file to sync_config.py
2. Update the values below for your environment
3. Set PHOENIX_API_KEY environment variable

    cp config/sync_config.example.py config/sync_config.py
    export PHOENIX_API_KEY="your-api-key-here"
"""
import os
from pathlib import Path

# =============================================================================
# PATHS (usually don't need to change)
# =============================================================================
BASE_DIR = Path(__file__).parent.parent
CONFIG_DIR = BASE_DIR / "config"
LOGS_DIR = BASE_DIR / "logs"

# =============================================================================
# GOOGLE SHEETS CONFIGURATION
# =============================================================================
# Path to your Google service account credentials JSON
GOOGLE_CREDENTIALS_PATH = CONFIG_DIR / "google_service_account.json"

# Name of the Google Sheet (must match exactly)
SPREADSHEET_NAME = "Phoenix Logs - Production"

# Tab names in the spreadsheet
TAB_ALL_LOGS = "All Logs"
TAB_ALL_LOGS_UNFILTERED = "All Logs (Unfiltered)"

# =============================================================================
# PHOENIX API CONFIGURATION
# =============================================================================
# Phoenix instance URL
PHOENIX_URL = "https://phoenix.your-domain.com:6006"

# API key - loaded from environment variable
# Set with: export PHOENIX_API_KEY="your-key-here"
PHOENIX_API_KEY = os.environ.get("PHOENIX_API_KEY", "")

if not PHOENIX_API_KEY:
    raise ValueError(
        "PHOENIX_API_KEY environment variable is required. "
        "Set it with: export PHOENIX_API_KEY='your-api-key'"
    )

# Phoenix project name
PROJECT_NAME = "pilot-prod"

# =============================================================================
# SYNC SETTINGS
# =============================================================================
# Default number of days to look back when syncing
DEFAULT_DAYS_BACK = 2

# Maximum pages to fetch (prevents infinite loops)
MAX_PAGES = 50

# =============================================================================
# LOGGING
# =============================================================================
LOG_FILE = LOGS_DIR / "sync_history.log"
