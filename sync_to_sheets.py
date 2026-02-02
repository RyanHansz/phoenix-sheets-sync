#!/usr/bin/env python3
"""
Sync Phoenix logs to Google Sheets.

This script:
1. Exports recent spans from Phoenix
2. Determines prompt_type from root span name in each trace
3. Deduplicates against existing sheet data
4. Appends only new rows to Google Sheets

Usage:
    python sync_to_sheets.py [--days N] [--dry-run]
"""
import sys
import argparse
import logging
from pathlib import Path
from datetime import datetime, timedelta, timezone
import json
import ast
from collections import defaultdict

# Add current directory to path for imports
sys.path.insert(0, str(Path(__file__).parent))

import pandas as pd
import httpx

from config.sync_config import (
    GOOGLE_CREDENTIALS_PATH,
    SPREADSHEET_NAME,
    TAB_ALL_LOGS,
    TAB_ALL_LOGS_UNFILTERED,
    PHOENIX_URL,
    PHOENIX_API_KEY,
    PROJECT_NAME,
    LOG_FILE,
    DEFAULT_DAYS_BACK,
    MAX_PAGES,
)
from config.pilot_participants import is_pilot_participant

# Ensure logs directory exists
LOG_FILE.parent.mkdir(parents=True, exist_ok=True)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# Column definitions
ALL_LOGS_HEADERS = [
    'sync_timestamp', 'timestamp', 'prompt_type', 'email', 'natural_language_query',
    'location', 'full_output', 'phoenix_link', 'trace_id'
]
ALL_LOGS_TRACE_ID_COL = 9  # 1-indexed position of trace_id

# Prompt type mapping from root span names
PROMPT_TYPE_MAP = {
    'generate_referrals_rag--centraltx': 'referraltx',
    'generate_referrals_rag--keystone': 'referralkeystone',
    'generate_referrals_rag': 'referral',
    'generate_action_plan': 'actionplan',
    'email_result': 'email_result',
    'EmailResult.run': 'email_result',
    'email_full_result': 'email_full_result',
    'EmailFullResult.run': 'email_full_result',
}


def get_prompt_type(span_name: str) -> str:
    """Map span name to prompt type."""
    return PROMPT_TYPE_MAP.get(span_name, span_name)


def parse_input_data(input_str):
    """Parse input JSON and extract query and user_email."""
    if not input_str or pd.isna(input_str):
        return "", ""

    try:
        data = json.loads(input_str) if isinstance(input_str, str) else input_str

        if isinstance(data, dict) and 'messages_list' in data:
            messages = data['messages_list']
            if messages and len(messages) > 0 and len(messages[0]) > 0:
                msg = messages[0][0]
                if isinstance(msg, dict):
                    query = msg.get('query', '')
                    user_email = msg.get('user_email', '')
                    return query, user_email

        return str(data)[:200], ""
    except:
        return str(input_str)[:200], ""


def format_output_full(output_str):
    """Convert output JSON to full detailed text."""
    if not output_str or pd.isna(output_str) or len(str(output_str)) == 0:
        return ""

    try:
        data = json.loads(output_str) if isinstance(output_str, str) else output_str

        if not isinstance(data, dict) or 'logs' not in data:
            return str(data)[:10000]

        logs = data['logs']
        if not isinstance(logs, list) or len(logs) == 0:
            return ""

        output_parts = []
        for log_entry in logs:
            if not isinstance(log_entry, dict):
                continue

            # Handle resources (referral results)
            if 'resources' in log_entry:
                resources = log_entry['resources']
                output_parts.append(f"Resources Found: {len(resources)}")
                output_parts.append("")

                for j, resource in enumerate(resources):
                    if not isinstance(resource, dict):
                        continue

                    output_parts.append(f"Resource {j+1}:")

                    if 'name' in resource:
                        output_parts.append(f"  Name: {resource['name']}")

                    if 'addresses' in resource and resource['addresses']:
                        addr = resource['addresses'][0] if isinstance(resource['addresses'], list) else resource['addresses']
                        output_parts.append(f"  Address: {addr}")

                    if 'phones' in resource and resource['phones']:
                        phone = resource['phones'][0] if isinstance(resource['phones'], list) else resource['phones']
                        output_parts.append(f"  Phone: {phone}")

                    if 'email' in resource and resource['email']:
                        output_parts.append(f"  Email: {resource['email']}")

                    if 'website' in resource and resource['website']:
                        output_parts.append(f"  Website: {resource['website']}")

                    if 'description' in resource and resource['description']:
                        output_parts.append(f"  Description: {resource['description']}")

                    output_parts.append("")

            # Handle action plans
            if 'title' in log_entry or 'summary' in log_entry or 'content' in log_entry:
                if log_entry.get('title'):
                    output_parts.append(f"Title: {log_entry['title']}")
                if log_entry.get('summary'):
                    output_parts.append(f"Summary: {log_entry['summary']}")
                if log_entry.get('content'):
                    output_parts.append(f"Content: {log_entry['content'][:5000]}")
                output_parts.append("")

        return '\n'.join(output_parts).strip()
    except Exception:
        return str(output_str)[:10000]


def extract_location(query_str):
    """Extract location from query text."""
    if not query_str:
        return ""

    import re
    # Look for "Focus on resources close to the following location: X"
    match = re.search(r'Focus on resources close to the following location:\s*(.+?)(?:\n|$)', query_str, re.IGNORECASE)
    if match:
        return match.group(1).strip()

    # Look for "location: X" pattern
    match = re.search(r'location:\s*(.+?)(?:\n|$)', query_str, re.IGNORECASE)
    if match:
        return match.group(1).strip()

    return ""


def fetch_phoenix_spans(days_back: int = DEFAULT_DAYS_BACK) -> pd.DataFrame:
    """Fetch recent spans from Phoenix API."""
    logger.info(f"Fetching Phoenix spans from last {days_back} days...")

    end_date = datetime.now(timezone.utc)
    start_date = end_date - timedelta(days=days_back)

    headers = {"Authorization": f"Bearer {PHOENIX_API_KEY}"}
    all_spans = []
    cursor = None
    page = 1
    reached_old_data = False

    while page <= MAX_PAGES and not reached_old_data:
        url = f"{PHOENIX_URL}/v1/projects/{PROJECT_NAME}/spans"
        if cursor:
            url += f"?cursor={cursor}"

        try:
            response = httpx.get(url, headers=headers, verify=False, timeout=60.0)

            if response.status_code != 200:
                logger.error(f"Phoenix API error: HTTP {response.status_code}")
                break

            data = response.json()
            spans = data.get('data', [])
            oldest_date_this_page = None

            for span in spans:
                try:
                    start_time_str = span.get('start_time')
                    if start_time_str:
                        span_date = pd.to_datetime(start_time_str)
                        if span_date.tzinfo is None:
                            span_date = span_date.replace(tzinfo=timezone.utc)

                        if oldest_date_this_page is None or span_date < oldest_date_this_page:
                            oldest_date_this_page = span_date

                        if span_date >= start_date and span_date <= end_date:
                            all_spans.append(span)
                except:
                    continue

            logger.info(f"Page {page}: fetched {len(spans)} spans, total collected: {len(all_spans)}")

            if oldest_date_this_page and oldest_date_this_page < start_date:
                logger.info(f"Reached spans older than {days_back} days. Stopping.")
                reached_old_data = True
                break

            cursor = data.get('next_cursor')
            if not cursor or len(spans) == 0:
                break

            page += 1

        except Exception as e:
            logger.error(f"Error on page {page}: {e}")
            break

    logger.info(f"Total spans fetched: {len(all_spans)}")
    return pd.DataFrame(all_spans)


def process_all_logs(spans_df: pd.DataFrame) -> pd.DataFrame:
    """Process all spans into a single unified logs format with prompt_type."""
    if spans_df.empty:
        return pd.DataFrame()

    # Group spans by trace_id
    traces = defaultdict(list)
    for _, row in spans_df.iterrows():
        context = row.get('context', {})
        if isinstance(context, str):
            try:
                context = ast.literal_eval(context)
            except:
                context = {}
        trace_id = context.get('trace_id', '')
        if trace_id:
            traces[trace_id].append(row)

    logger.info(f"Found {len(traces)} unique traces")

    # Build prompt_type mapping from root spans
    trace_prompt_types = {}
    for trace_id, trace_spans in traces.items():
        for row in trace_spans:
            name = row.get('name', '')
            if name in PROMPT_TYPE_MAP:
                trace_prompt_types[trace_id] = get_prompt_type(name)
                break

    logger.info(f"Identified prompt types for {len(trace_prompt_types)} traces")

    # Process ReadableLogger spans
    logs = []
    for _, row in spans_df.iterrows():
        name = row.get('name', '')
        if 'ReadableLogger' not in str(name):
            continue

        context = row.get('context', {})
        if isinstance(context, str):
            try:
                context = ast.literal_eval(context)
            except:
                context = {}

        trace_id = context.get('trace_id', '')
        prompt_type = trace_prompt_types.get(trace_id, 'unknown')

        try:
            start_time = pd.to_datetime(row['start_time'])
            timestamp = start_time.strftime('%Y-%m-%d %H:%M:%S')
        except:
            timestamp = str(row.get('start_time', ''))

        attributes = row.get('attributes', {})
        if isinstance(attributes, str):
            try:
                attributes = ast.literal_eval(attributes)
            except:
                attributes = {}

        output_raw = attributes.get('output.value', '')
        input_raw = attributes.get('input.value', '')

        # Get query and email from input data
        natural_language_query, email = parse_input_data(input_raw)
        # Extract location from query
        location = extract_location(natural_language_query)
        # Get full detailed output
        full_output = format_output_full(output_raw)

        span_node_id = row.get('id', '')

        phoenix_link = ""
        if trace_id and span_node_id:
            project_id = "UHJvamVjdDoxOQ=="  # pilot-prod
            phoenix_link = f"https://phoenix.referral-pilot-dev.navateam.com:6006/projects/{project_id}/spans/{trace_id}?selectedSpanNodeId={span_node_id}"

        logs.append({
            'timestamp': timestamp,
            'prompt_type': prompt_type,
            'email': email,
            'natural_language_query': natural_language_query,
            'location': location,
            'full_output': full_output,
            'phoenix_link': phoenix_link,
            'trace_id': trace_id
        })

    logger.info(f"Processed {len(logs)} ReadableLogger entries")
    df = pd.DataFrame(logs)
    # Ensure column order matches headers (minus sync_timestamp which is added later)
    if not df.empty:
        df = df[['timestamp', 'prompt_type', 'email', 'natural_language_query',
                 'location', 'full_output', 'phoenix_link', 'trace_id']]
    return df


def sync_to_sheets(days_back: int = DEFAULT_DAYS_BACK, dry_run: bool = False):
    """Main sync function."""
    logger.info("=" * 60)
    logger.info(f"Starting Phoenix to Sheets sync at {datetime.now()}")
    logger.info(f"Days back: {days_back}, Dry run: {dry_run}")
    logger.info("=" * 60)

    # Fetch spans from Phoenix
    spans_df = fetch_phoenix_spans(days_back)

    if spans_df.empty:
        logger.info("No spans to process")
        return

    # Process all logs into unified format
    all_logs_df = process_all_logs(spans_df)
    logger.info(f"Total logs processed: {len(all_logs_df)}")

    # Log prompt type distribution
    if not all_logs_df.empty:
        type_counts = all_logs_df['prompt_type'].value_counts()
        logger.info("Prompt type distribution:")
        for ptype, count in type_counts.items():
            logger.info(f"  {ptype}: {count}")

    # Create filtered version (pilot participants only)
    filtered_df = all_logs_df[all_logs_df['email'].apply(is_pilot_participant)].copy() if not all_logs_df.empty else pd.DataFrame()
    logger.info(f"Filtered to pilot participants: {len(filtered_df)} of {len(all_logs_df)} logs")

    if dry_run:
        logger.info("[DRY RUN] Would sync:")
        logger.info(f"  - {len(filtered_df)} logs (pilot only)")
        logger.info(f"  - {len(all_logs_df)} logs (unfiltered)")

        if not filtered_df.empty:
            logger.info("\nSample log:")
            logger.info(filtered_df.iloc[0].to_dict())

        return

    # Import sheets client only when needed
    from lib.sheets_client import PhoenixSheetsClient

    # Initialize Sheets client
    client = PhoenixSheetsClient(
        str(GOOGLE_CREDENTIALS_PATH),
        SPREADSHEET_NAME
    )

    # Sync filtered logs (pilot participants only)
    filtered_count = 0
    if not filtered_df.empty:
        ws = client.get_or_create_worksheet(TAB_ALL_LOGS, ALL_LOGS_HEADERS)
        existing_ids = client.get_existing_trace_ids(ws, ALL_LOGS_TRACE_ID_COL)
        new_logs = filtered_df[~filtered_df['trace_id'].isin(existing_ids)]
        logger.info(f"All Logs (pilot): {len(new_logs)} new")
        filtered_count = client.append_dataframe(ws, new_logs)

    # Sync unfiltered logs
    unfiltered_count = 0
    if not all_logs_df.empty:
        ws = client.get_or_create_worksheet(TAB_ALL_LOGS_UNFILTERED, ALL_LOGS_HEADERS)
        existing_ids = client.get_existing_trace_ids(ws, ALL_LOGS_TRACE_ID_COL)
        new_logs = all_logs_df[~all_logs_df['trace_id'].isin(existing_ids)]
        logger.info(f"All Logs (unfiltered): {len(new_logs)} new")
        unfiltered_count = client.append_dataframe(ws, new_logs)

    logger.info("=" * 60)
    logger.info("Sync complete!")
    logger.info(f"  All Logs (pilot):      {filtered_count}")
    logger.info(f"  All Logs (unfiltered): {unfiltered_count}")
    logger.info("=" * 60)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Sync Phoenix logs to Google Sheets')
    parser.add_argument('--days', type=int, default=DEFAULT_DAYS_BACK,
                        help=f'Days to look back (default: {DEFAULT_DAYS_BACK})')
    parser.add_argument('--dry-run', action='store_true',
                        help='Preview without writing to sheets')
    args = parser.parse_args()

    try:
        sync_to_sheets(days_back=args.days, dry_run=args.dry_run)
    except Exception as e:
        logger.exception(f"Sync failed: {e}")
        sys.exit(1)
