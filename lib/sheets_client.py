"""
Google Sheets client wrapper for Phoenix log sync.
"""
import gspread
from gspread.utils import rowcol_to_a1
from google.oauth2.service_account import Credentials
import pandas as pd
from datetime import datetime
import logging
import time

logger = logging.getLogger(__name__)

SCOPES = [
    'https://www.googleapis.com/auth/spreadsheets',
    'https://www.googleapis.com/auth/drive'
]

# Default column widths (in pixels)
COLUMN_WIDTHS = {
    'sync_timestamp': 140,
    'timestamp': 140,
    'prompt_type': 100,
    'email': 200,
    'natural_language_query': 400,
    'location': 150,
    'full_output': 500,
    'phoenix_link': 200,
    'trace_id': 200,
}


class PhoenixSheetsClient:
    """Client for syncing Phoenix logs to Google Sheets."""

    def __init__(self, credentials_path: str, spreadsheet_name: str):
        """
        Initialize the Sheets client.

        Args:
            credentials_path: Path to service account JSON
            spreadsheet_name: Name of target spreadsheet
        """
        self.credentials = Credentials.from_service_account_file(
            credentials_path,
            scopes=SCOPES
        )
        self.gc = gspread.authorize(self.credentials)
        self.spreadsheet = self.gc.open(spreadsheet_name)
        logger.info(f"Connected to spreadsheet: {spreadsheet_name}")

    def get_or_create_worksheet(self, tab_name: str, headers: list) -> gspread.Worksheet:
        """
        Get existing worksheet or create with headers and formatting.

        Args:
            tab_name: Name of the worksheet tab
            headers: List of column headers

        Returns:
            gspread.Worksheet object
        """
        try:
            worksheet = self.spreadsheet.worksheet(tab_name)
            logger.info(f"Found existing worksheet: {tab_name}")
        except gspread.WorksheetNotFound:
            worksheet = self.spreadsheet.add_worksheet(
                title=tab_name,
                rows=1000,
                cols=len(headers)
            )
            worksheet.append_row(headers)
            self._apply_default_formatting(worksheet, headers)
            logger.info(f"Created new worksheet: {tab_name}")
        return worksheet

    def _apply_default_formatting(self, worksheet: gspread.Worksheet, headers: list):
        """Apply default formatting to a new worksheet."""
        try:
            sheet_id = worksheet.id

            requests = []

            # Freeze header row
            requests.append({
                'updateSheetProperties': {
                    'properties': {
                        'sheetId': sheet_id,
                        'gridProperties': {'frozenRowCount': 1}
                    },
                    'fields': 'gridProperties.frozenRowCount'
                }
            })

            # Set font to Inter, vertical align top, clip text for all cells
            requests.append({
                'repeatCell': {
                    'range': {
                        'sheetId': sheet_id,
                        'startRowIndex': 0,
                        'endRowIndex': 1000
                    },
                    'cell': {
                        'userEnteredFormat': {
                            'textFormat': {'fontFamily': 'Inter'},
                            'verticalAlignment': 'TOP',
                            'wrapStrategy': 'CLIP'
                        }
                    },
                    'fields': 'userEnteredFormat(textFormat.fontFamily,verticalAlignment,wrapStrategy)'
                }
            })

            # Bold header row with gray background
            requests.append({
                'repeatCell': {
                    'range': {
                        'sheetId': sheet_id,
                        'startRowIndex': 0,
                        'endRowIndex': 1
                    },
                    'cell': {
                        'userEnteredFormat': {
                            'textFormat': {'bold': True, 'fontFamily': 'Inter'},
                            'backgroundColor': {'red': 0.9, 'green': 0.9, 'blue': 0.9}
                        }
                    },
                    'fields': 'userEnteredFormat(textFormat,backgroundColor)'
                }
            })

            # Set column widths
            for i, header in enumerate(headers):
                width = COLUMN_WIDTHS.get(header, 150)
                requests.append({
                    'updateDimensionProperties': {
                        'range': {
                            'sheetId': sheet_id,
                            'dimension': 'COLUMNS',
                            'startIndex': i,
                            'endIndex': i + 1
                        },
                        'properties': {'pixelSize': width},
                        'fields': 'pixelSize'
                    }
                })

            # Set text wrapping to WRAP for input (natural_language_query) and output (full_output) columns
            wrap_columns = ['natural_language_query', 'full_output']
            for col_name in wrap_columns:
                if col_name in headers:
                    col_index = headers.index(col_name)
                    requests.append({
                        'repeatCell': {
                            'range': {
                                'sheetId': sheet_id,
                                'startColumnIndex': col_index,
                                'endColumnIndex': col_index + 1,
                                'startRowIndex': 1,
                                'endRowIndex': 1000
                            },
                            'cell': {
                                'userEnteredFormat': {
                                    'wrapStrategy': 'WRAP'
                                }
                            },
                            'fields': 'userEnteredFormat.wrapStrategy'
                        }
                    })

            # Execute all formatting requests
            self.spreadsheet.batch_update({'requests': requests})
            logger.info(f"Applied default formatting to worksheet")

        except Exception as e:
            logger.warning(f"Could not apply formatting: {e}")

    def get_existing_trace_ids(self, worksheet: gspread.Worksheet,
                               trace_id_col: int) -> set:
        """
        Get set of existing trace_ids from worksheet.

        Args:
            worksheet: Target worksheet
            trace_id_col: 1-indexed column number for trace_id

        Returns:
            Set of existing trace_id strings
        """
        try:
            trace_ids = worksheet.col_values(trace_id_col)
            # Skip header row
            return set(trace_ids[1:]) if len(trace_ids) > 1 else set()
        except Exception as e:
            logger.error(f"Error fetching trace_ids: {e}")
            return set()

    def append_dataframe(self, worksheet: gspread.Worksheet,
                         df: pd.DataFrame) -> int:
        """
        Append DataFrame rows to worksheet.

        Args:
            worksheet: Target worksheet
            df: DataFrame to append (without headers)

        Returns:
            Number of rows appended
        """
        if df.empty:
            logger.info("No new rows to append")
            return 0

        # Add sync timestamp as first column
        df = df.copy()
        df.insert(0, 'sync_timestamp', datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S'))

        # Convert all values to strings to avoid serialization issues
        df = df.fillna('')
        for col in df.columns:
            df[col] = df[col].astype(str)

        # Convert to list of lists for append
        rows = df.values.tolist()

        # Batch append with retry logic
        batch_size = 100
        total_appended = 0

        for i in range(0, len(rows), batch_size):
            batch = rows[i:i + batch_size]
            retries = 3

            for attempt in range(retries):
                try:
                    worksheet.append_rows(batch, value_input_option='USER_ENTERED')
                    total_appended += len(batch)
                    logger.info(f"Appended batch {i // batch_size + 1}: {len(batch)} rows")
                    break
                except Exception as e:
                    if attempt < retries - 1:
                        wait_time = 2 ** attempt
                        logger.warning(f"Retry {attempt + 1}/{retries} after {wait_time}s: {e}")
                        time.sleep(wait_time)
                    else:
                        logger.error(f"Failed to append batch after {retries} attempts: {e}")
                        raise

            # Rate limiting: wait between batches
            if i + batch_size < len(rows):
                time.sleep(1)

        logger.info(f"Total rows appended: {total_appended}")
        return total_appended
