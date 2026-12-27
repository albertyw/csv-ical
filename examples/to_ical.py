"""
Example for converting a CSV file into an iCal file
"""

from datetime import datetime

from csv_ical import Config, Convert


convert = Convert()
csv_file_location = 'examples/example.csv'
ical_file_location = 'examples/example.ics'
csv_configs: Config = {
    # The number of rows in the CSV to ignore
    'HEADER_ROWS_TO_SKIP': 0,
    # Default timezone for datetimes without explicit timezones
    'TIMEZONE': 'Europe/Madrid',
    # Column numbers for each event field, starting from 0
    'CSV_NAME': 0,
    'CSV_START_DATE': 1,
    'CSV_END_DATE': 2,
    'CSV_DESCRIPTION': 3,
    'CSV_LOCATION': 4,
    # The character separating columns in the CSV
    'CSV_DELIMITER': ',',
}

# Load the CSV rows into convert.csv_data, with every value as a string
convert.read_csv(csv_file_location, csv_configs)
# Parse the start and end strings, since make_ical needs datetimes, or dates for
# all-day events
for row in convert.csv_data:
    start_date = row[csv_configs['CSV_START_DATE']]
    row[csv_configs['CSV_START_DATE']] = datetime.strptime(
        start_date, '%Y-%m-%d %H:%M:%S',
    )
    end_date = row[csv_configs['CSV_END_DATE']]
    row[csv_configs['CSV_END_DATE']] = datetime.strptime(
        end_date, '%Y-%m-%d %H:%M:%S',
    )

# Create a calendar with one event per row
convert.make_ical(csv_configs)
convert.save_ical(ical_file_location)
