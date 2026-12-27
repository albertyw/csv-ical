"""
Example conversion of ical to csv
"""

from csv_ical import Convert


SAVE_LOCATION = 'examples/example.ics'
CSV_FILE_LOCATION = 'examples/example.csv'

# The character separating columns in the CSV
csv_delimiter = ','

convert = Convert()
# Load the iCal file into convert.cal
convert.read_ical(SAVE_LOCATION)
# Add a row to convert.csv_data for each event, with the columns: name, start,
# end, description, and location
convert.make_csv()
convert.save_csv(CSV_FILE_LOCATION, csv_delimiter)
