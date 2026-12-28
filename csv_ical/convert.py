"""
This file reads the CSV file and saves an ical file.
There are a bunch of configurable variables
"""

import csv
import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from typing import Any, Dict, List, Optional, TypedDict, Union
from uuid import uuid4

from icalendar import Calendar, Event, Timezone


class Config(TypedDict):
    HEADER_ROWS_TO_SKIP: int
    TIMEZONE: str
    CSV_NAME: int
    CSV_START_DATE: int
    CSV_END_DATE: int
    CSV_DESCRIPTION: int
    CSV_LOCATION: int
    CSV_DELIMITER: str
class ConfigOverrides(Config, total=False):
    pass
DEFAULT_CONFIG: Config = {
    'HEADER_ROWS_TO_SKIP':  0,
    'TIMEZONE': '',
    # The variables below refer to the column indexes in the CSV
    'CSV_NAME': 0,
    'CSV_START_DATE': 1,
    'CSV_END_DATE': 1,
    'CSV_DESCRIPTION': 2,
    'CSV_LOCATION': 3,

    # Delimiter used in CSV file
    'CSV_DELIMITER': ',',
}


def _add_duration(
    start: Union[datetime.date, datetime.datetime],
    duration: datetime.timedelta,
) -> Union[datetime.date, datetime.datetime]:
    if isinstance(start, datetime.datetime) and start.tzinfo:
        # Days are calendar time, but the rest is exact elapsed time
        end = start + datetime.timedelta(days=duration.days)
        return (
            end.astimezone(datetime.timezone.utc)
            + datetime.timedelta(seconds=duration.seconds)
        ).astimezone(start.tzinfo)
    return start + duration


class Convert():
    def __init__(self) -> None:
        self.csv_data: List[List[Any]] = []
        self.cal: Calendar = None

    def _generate_configs_from_default(
        self,
        overrides: Optional[ConfigOverrides] = None,
    ) -> Config:
        """ Generate configs by inheriting from defaults """
        config = DEFAULT_CONFIG.copy()
        non_optional_overrides: ConfigOverrides = {}  # type: ignore
        if overrides:
            non_optional_overrides = overrides
        for k, v in non_optional_overrides.items():
            config[k] = v  # type: ignore
        return config

    def read_ical(self, ical_file_location: Union[str, Path]) -> Calendar:
        """ Read the ical file """
        with open(ical_file_location, 'r', encoding='utf-8') as ical_file:
            data = ical_file.read()
        self.cal = Calendar.from_ical(data)
        return self.cal

    def read_csv(
        self,
        csv_location: Union[str, Path],
        csv_configs: Optional[Config] = None,
    ) -> List[List[Any]]:
        """ Read the csv file """
        csv_configs = self._generate_configs_from_default(csv_configs)
        with open(csv_location, 'r', encoding='utf-8-sig') as csv_file:
            csv_reader = csv.reader(csv_file, delimiter=csv_configs['CSV_DELIMITER'])
            self.csv_data = list(csv_reader)
        self.csv_data = self.csv_data[csv_configs['HEADER_ROWS_TO_SKIP']:]
        return self.csv_data

    def make_ical(
        self,
        csv_configs: Optional[Config] = None,
    ) -> Calendar:
        """ Make iCal entries """
        csv_configs = self._generate_configs_from_default(csv_configs)
        self.cal = Calendar()
        fixed_offsets: Dict[str, datetime.timezone] = {}
        numeric_offsets: Dict[str, datetime.timezone] = {}
        for row in self.csv_data:
            event = Event()
            event.add('summary', row[csv_configs['CSV_NAME']])
            start = row[csv_configs['CSV_START_DATE']]
            end = row[csv_configs['CSV_END_DATE']]
            if csv_configs['TIMEZONE']:
                config_tz = ZoneInfo(csv_configs['TIMEZONE'])
                if isinstance(start, datetime.datetime) and start.utcoffset() is None:
                    start = start.replace(tzinfo=config_tz)
                if isinstance(end, datetime.datetime) and end.utcoffset() is None:
                    end = end.replace(tzinfo=config_tz)
            event.add('dtstart', start)
            event.add('dtend', end)
            for prop, value in (('dtstart', start), ('dtend', end)):
                if (
                    isinstance(value, datetime.datetime)
                    and isinstance(value.tzinfo, datetime.timezone)
                ):
                    tzid = value.tzinfo.tzname(None)
                    if tzid != 'UTC':
                        numeric_tzid = datetime.timezone(
                            value.tzinfo.utcoffset(None),
                        ).tzname(None)
                        if numeric_tzid != 'UTC' and tzid in (
                            numeric_tzid, numeric_tzid[3:],
                        ):
                            # Avoid IANA aliases in older icalendar versions.
                            event[prop].params['TZID'] = tzid
                            numeric_offsets[tzid] = value.tzinfo
                        else:
                            fixed_offsets[tzid] = value.tzinfo
            event.add('description', row[csv_configs['CSV_DESCRIPTION']])
            event.add('location', row[csv_configs['CSV_LOCATION']])
            event.add('uid', uuid4().hex)
            event.add('dtstamp', datetime.datetime.now())
            self.cal.add_component(event)
        # Older readers need numeric timezone definitions before their use.
        for tzid, tzinfo in numeric_offsets.items():
            self.cal.subcomponents.insert(0, Timezone.from_tzinfo(tzinfo, tzid))
        self.cal.add_missing_timezones()
        # The library cannot infer fixed offsets from otherwise unknown TZIDs.
        missing_tzids = self.cal.get_missing_tzids()
        for tzid, tzinfo in fixed_offsets.items():
            if tzid in missing_tzids:
                self.cal.add_component(Timezone.from_tzinfo(tzinfo, tzid))
        return self.cal

    def make_csv(self) -> None:
        """ Make CSV """
        for event in self.cal.subcomponents:
            if event.name != 'VEVENT':
                continue
            dtstart: Union[str, datetime.date, datetime.datetime] = ''
            if event.get('DTSTART'):
                dtstart = event.get('DTSTART').dt
            dtend: Union[str, datetime.date, datetime.datetime] = ''
            if event.get('DTEND'):
                dtend = event.get('DTEND').dt
            elif (
                isinstance(dtstart, (datetime.date, datetime.datetime))
                and event.get('DURATION')
            ):
                dtend = _add_duration(dtstart, event.get('DURATION').dt)
            row = [
                event.get('SUMMARY'),
                dtstart,
                dtend,
                event.get('DESCRIPTION'),
                event.get('LOCATION'),
            ]
            row = [str(x) for x in row]
            self.csv_data.append(row)

    def save_ical(self, ical_location: str) -> None:
        """ Save the calendar instance to a file """
        data = self.cal.to_ical()
        with open(ical_location, 'wb') as ical_file:
            ical_file.write(data)

    def save_csv(
        self,
        csv_location: str,
        csv_delimiter: str = ',',
        *,
        utf8_bom: bool = False,
    ) -> None:
        """Save a UTF-8 CSV, optionally including a byte order mark for Excel."""
        encoding = 'utf-8-sig' if utf8_bom else 'utf-8'
        with open(csv_location, 'w', encoding=encoding, newline='') as csv_handle:
            writer = csv.writer(csv_handle, delimiter=csv_delimiter)
            for row in self.csv_data:
                writer.writerow([r.strip() for r in row])
