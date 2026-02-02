# Claude Project Instructions

## Project Overview

This project syncs Phoenix LLM observability logs to Google Sheets for review and analysis.

**Key files:**
- `sync_to_sheets.py` - Main sync script
- `config/sync_config.py` - Configuration (API keys, sheet names)
- `config/pilot_participants.py` - Email whitelist for filtered tab
- `docs/` - Review rubrics

**Google Sheet:** "Phoenix Logs - Production"
- Tab: `All Logs` - Filtered to pilot participants
- Tab: `All Logs (Unfiltered)` - All usage
- Tab: `Analysis` - Dashboard with QUERY formulas

---

## Handling Google Docs Links

When the user shares a Google Doc link, **convert it to the export format** to read the content:

### Standard link (won't work directly):
```
https://docs.google.com/document/d/[DOC_ID]/edit?usp=sharing
```

### Export format (use this):
```
https://docs.google.com/document/d/[DOC_ID]/export?format=txt
```

### Process:
1. Extract the `DOC_ID` from the shared link
2. Use WebFetch with the export URL
3. If redirected, follow the redirect URL
4. Parse and use the content

### Example:
```
User shares: https://docs.google.com/document/d/1WwgCw4nf8AAXec2_czMXLui_CiPKwU3HgvgM_8xbW8A/edit
Convert to:  https://docs.google.com/document/d/1WwgCw4nf8AAXec2_czMXLui_CiPKwU3HgvgM_8xbW8A/export?format=txt
```

---

## Review Rubrics

### Referral Reviews
Use for reviewing referral card outputs (prompt_type: `referraltx`, `referralkeystone`)

**Check:**
- Relevance to client's ZIP/city and need
- Specific program names (not generic orgs)
- Access info: phone, address, direct URL, hours
- Eligibility rules stated
- Working links, current info
- No duplicates, mix of providers

**Allowed sources:** Organization websites, findhelp.org, 211 services, government sites
**Prohibited:** Aggregator sites (shelterlistings.org, needhelppayingbills.com), review platforms (Yelp, MapQuest)

### Action Plan Reviews
Use for reviewing action plan outputs (prompt_type: `actionplan`)

**Check:**
- Actionability (can client act today?)
- Accuracy (verified via web search?)
- Clarity (8th grade reading level?)
- Completeness (all critical info present?)
- Template fit (appropriate for resource type?)

---

## Common Commands

```bash
# Sync latest logs (last 2 days)
python3 sync_to_sheets.py

# Dry run (preview only)
python3 sync_to_sheets.py --dry-run

# Sync more days
python3 sync_to_sheets.py --days 7
```

---

## Review Workflow

1. User asks to review outputs
2. Fetch recent data from Google Sheet
3. Select outputs to review (by prompt_type or random)
4. For each output:
   - Display human-readable format of input/output
   - Web search to verify ALL facts (addresses, phones, URLs, programs)
   - Check for missing resources that SHOULD have been included
   - Write review using rubric format
   - Add review to column J in sheet
5. Report findings to user

---

## Google Sheets Access

**Credentials:** `config/google_service_account.json`
**Sheet name:** `Phoenix Logs - Production`

To read/write, use the gspread library pattern in existing scripts.
