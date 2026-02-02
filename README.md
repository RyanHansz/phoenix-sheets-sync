# Phoenix Sheets Sync

Sync Phoenix LLM observability logs to Google Sheets for review and analysis.

## Overview

This tool:
1. **Fetches logs** from Phoenix (LLM observability platform) via API
2. **Processes and formats** the data (extracts queries, outputs, locations)
3. **Syncs to Google Sheets** with automatic deduplication
4. **Supports quality reviews** via structured review rubrics

## Quick Start

```bash
# 1. Clone the repo
git clone https://github.com/yourusername/phoenix-sheets-sync.git
cd phoenix-sheets-sync

# 2. Install dependencies
pip install -r requirements.txt

# 3. Set up credentials (see Setup Guide below)

# 4. Run a dry-run to test
python sync_to_sheets.py --dry-run

# 5. Run actual sync
python sync_to_sheets.py
```

## Google Sheet Structure

### Tabs
| Tab | Contents |
|-----|----------|
| `All Logs` | Filtered to pilot participants only |
| `All Logs (Unfiltered)` | All usage regardless of user |

### Columns
| Column | Description |
|--------|-------------|
| sync_timestamp | When the row was synced |
| timestamp | When the query was made |
| prompt_type | Type (referraltx, actionplan, email_result, etc.) |
| email | User's email |
| natural_language_query | The user's input query |
| location | Extracted location from query |
| full_output | The AI's response |
| phoenix_link | Direct link to trace in Phoenix |
| trace_id | Unique identifier for deduplication |
| review | Manual review notes |

---

## Setup Guide

### Prerequisites

- Python 3.9+
- Google Cloud account
- Access to Phoenix API

### Step 1: Google Cloud Setup

1. Go to [console.cloud.google.com](https://console.cloud.google.com)
2. Create a new project (e.g., `phoenix-logs-sync`)
3. Enable these APIs:
   - Google Sheets API
   - Google Drive API

### Step 2: Create Service Account

1. Go to **IAM & Admin** → **Service Accounts**
2. Click **Create Service Account**
3. Name: `phoenix-sheets-sync`
4. Click **Create and Continue** → **Done**
5. Click on the service account → **Keys** tab
6. **Add Key** → **Create new key** → **JSON**
7. Save as `config/google_service_account.json`

### Step 3: Create & Share Google Sheet

1. Create a Google Sheet named `Phoenix Logs - Production`
2. Open your `google_service_account.json` and find `client_email`
3. Share the sheet with that email (Editor access)

### Step 4: Configure Environment

```bash
# Copy example config
cp config/sync_config.example.py config/sync_config.py

# Edit with your settings
# - Update PHOENIX_URL if different
# - Update SPREADSHEET_NAME if different
```

Set your Phoenix API key:
```bash
export PHOENIX_API_KEY="your-api-key-here"
```

### Step 5: Install & Run

```bash
pip install -r requirements.txt

# Test first
python sync_to_sheets.py --dry-run

# Run sync
python sync_to_sheets.py
```

---

## Usage

### Commands

```bash
# Preview sync (no writes)
python sync_to_sheets.py --dry-run

# Sync last 2 days (default)
python sync_to_sheets.py

# Sync last 7 days
python sync_to_sheets.py --days 7
```

### Automated Daily Sync (Cron)

```bash
crontab -e
```

Add:
```
0 6 * * * cd /path/to/phoenix-sheets-sync && python sync_to_sheets.py --days 2 >> logs/cron.log 2>&1
```

---

## Reviewing Outputs

See the review rubrics in `/docs`:

- [Action Plan Review Rubric](docs/ACTION_PLAN_REVIEW_RUBRIC.md)
- [Referral Review Rubric](docs/REFERRAL_REVIEW_RUBRIC.md)

### Review Process

1. Open the Google Sheet
2. Filter by `prompt_type` (column C)
3. Read query (column E) and output (column G)
4. **Web search to verify** all facts, addresses, phones, URLs
5. Write review in column J using rubric format
6. Rate: **PASS**, **NEEDS REVISION**, or **FAIL**

---

## Configuration

### Environment Variables

| Variable | Description | Required |
|----------|-------------|----------|
| `PHOENIX_API_KEY` | API key for Phoenix | Yes |

### Config File (`config/sync_config.py`)

```python
SPREADSHEET_NAME = "Phoenix Logs - Production"
PHOENIX_URL = "https://your-phoenix-instance.com:6006"
PROJECT_NAME = "pilot-prod"
DEFAULT_DAYS_BACK = 2
```

### Pilot Participants

Edit `config/pilot_participants.py` to manage the email whitelist for the filtered tab.

---

## Project Structure

```
phoenix-sheets-sync/
├── sync_to_sheets.py          # Main sync script
├── requirements.txt           # Python dependencies
├── config/
│   ├── sync_config.py         # Configuration (create from example)
│   ├── sync_config.example.py # Example configuration
│   ├── pilot_participants.py  # Email whitelist
│   └── google_service_account.json  # Credentials (DO NOT COMMIT)
├── lib/
│   └── sheets_client.py       # Google Sheets API wrapper
├── logs/                      # Sync logs
└── docs/
    ├── ACTION_PLAN_REVIEW_RUBRIC.md
    └── REFERRAL_REVIEW_RUBRIC.md
```

---

## Troubleshooting

### "Spreadsheet not found"
- Verify sheet name matches `SPREADSHEET_NAME` in config exactly

### "Permission denied"
- Share sheet with service account email as Editor

### "No module named 'gspread'"
```bash
pip install -r requirements.txt
```

### SSL Warnings
Normal for self-signed Phoenix certificates - can be ignored.

---

## License

MIT
