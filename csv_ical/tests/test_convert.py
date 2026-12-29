import csv
import datetime
import tempfile
import unittest
from pathlib import Path
from zoneinfo import ZoneInfo

from icalendar import Calendar, Event
from syspath import get_git_root

from csv_ical import convert

EXAMPLE_DIR = get_git_root() / 'examples'
EXAMPLE_ICS = EXAMPLE_DIR / 'example.ics'
EXAMPLE_CSV = EXAMPLE_DIR / 'example.csv'
CSV_CONFIGS: convert.Config = {
    'HEADER_ROWS_TO_SKIP': 0,
    'TIMEZONE': 'Europe/Madrid',
    'CSV_NAME': 0,
    'CSV_START_DATE': 1,
    'CSV_END_DATE': 2,
    'CSV_DESCRIPTION': 3,
    'CSV_LOCATION': 4,
    'CSV_DELIMITER': ',',
}


class TestExample(unittest.TestCase):
    def test_example_ics_crlf(self) -> None:
        with open(EXAMPLE_ICS, 'rb') as f:
            content = f.read()
        lf_count = content.count(b'\n')
        crlf_count = content.count(b'\r\n')
        self.assertGreater(crlf_count, 0)
        self.assertEqual(lf_count, crlf_count)


class TestConvert(unittest.TestCase):
    def setUp(self) -> None:
        self.convert = convert.Convert()

    def test_generate_configs(self) -> None:
        config = self.convert._generate_configs_from_default()
        self.assertEqual(config['CSV_NAME'], 0)

    def test_generate_configs_override(self) -> None:
        overrides: convert.ConfigOverrides = {
            'CSV_NAME': 5,
        } # type: ignore
        config = self.convert._generate_configs_from_default(overrides)
        self.assertEqual(config['CSV_NAME'], 5)

    def test_read_ical(self) -> None:
        self.convert.read_ical(EXAMPLE_ICS)
        self.assertTrue(self.convert.cal is not None)

    def test_read_csv(self) -> None:
        self.convert.read_csv(EXAMPLE_CSV)
        self.assertNotEqual(self.convert.csv_data, [])

    def test_make_ical(self) -> None:
        self.convert.read_csv(EXAMPLE_CSV)
        self.convert.csv_data = [self.convert.csv_data[0]]
        self.convert.csv_data[0][1] = datetime.datetime.now()
        self.convert.csv_data[0][2] = datetime.datetime.now()
        self.convert.make_ical(CSV_CONFIGS)
        self.assertTrue(self.convert.cal is not None)

    def test_make_csv(self) -> None:
        self.convert.read_ical(EXAMPLE_ICS)
        self.convert.make_csv()
        self.assertNotEqual(self.convert.csv_data, [])
        rows = self.convert.csv_data.copy()
        self.convert.make_csv()
        self.assertEqual(self.convert.csv_data, rows)

    def test_make_csv_exports_only_the_current_calendar(self) -> None:
        stamp = datetime.datetime(2026, 5, 1, tzinfo=datetime.timezone.utc)
        with tempfile.TemporaryDirectory() as directory:
            for index, title in enumerate(('Morning session', 'Evening session')):
                with self.subTest(title=title):
                    event = Event()
                    event.add('summary', title)
                    event.add('uid', f'{index}@example.test')
                    event.add('dtstamp', stamp)
                    event.add('dtstart', datetime.date(2026, 5, 1))
                    event.add('dtend', datetime.date(2026, 5, 2))
                    calendar = Calendar()
                    calendar.add('version', '2.0')
                    calendar.add('prodid', '-//csv-ical test//EN')
                    calendar.add_component(event)

                    source = Path(directory) / f'{index}.ics'
                    output = Path(directory) / f'{index}.csv'
                    source.write_bytes(calendar.to_ical())
                    self.convert.read_ical(source)
                    self.convert.make_csv()
                    self.convert.save_csv(str(output))

                    with output.open(encoding='utf-8', newline='') as stream:
                        titles = [row[0] for row in csv.reader(stream) if row]
                    self.assertEqual(titles, [title])

    def test_make_ical_all_day_with_timezone(self) -> None:
        start = datetime.date(2026, 9, 22)
        end = datetime.date(2026, 9, 23)
        self.convert.csv_data = [['All day', start, end, '', '']]

        calendar = self.convert.make_ical(CSV_CONFIGS)
        parsed = Calendar.from_ical(calendar.to_ical())
        event = parsed.walk('VEVENT')[0]

        self.assertEqual(event.decoded('DTSTART'), start)
        self.assertEqual(event.decoded('DTEND'), end)
        self.assertEqual(event['DTSTART'].params['VALUE'], 'DATE')
        self.assertEqual(event['DTEND'].params['VALUE'], 'DATE')
        self.assertNotIn('TZID', event['DTSTART'].params)
        self.assertNotIn('TZID', event['DTEND'].params)
        self.assertEqual(parsed.walk('VTIMEZONE'), [])

    def test_make_ical_mixed_date_and_datetime_with_timezone(self) -> None:
        date_start = datetime.date(2026, 9, 22)
        date_end = datetime.date(2026, 9, 23)
        time_start = datetime.datetime(2026, 9, 22, 10, 0)
        time_end = datetime.datetime(2026, 9, 22, 11, 0)
        self.convert.csv_data = [
            ['All day', date_start, date_end, '', ''],
            ['Timed', time_start, time_end, '', ''],
        ]

        calendar = self.convert.make_ical(CSV_CONFIGS)
        parsed = Calendar.from_ical(calendar.to_ical())
        all_day, timed = parsed.walk('VEVENT')

        self.assertEqual(all_day.decoded('DTSTART'), date_start)
        self.assertEqual(all_day.decoded('DTEND'), date_end)
        self.assertEqual(timed['DTSTART'].params['TZID'], 'Europe/Madrid')
        self.assertEqual(timed['DTEND'].params['TZID'], 'Europe/Madrid')
        self.assertEqual(timed.decoded('DTSTART').replace(tzinfo=None), time_start)
        self.assertEqual(timed.decoded('DTEND').replace(tzinfo=None), time_end)
        self.assertEqual(
            timed.decoded('DTSTART').utcoffset(), datetime.timedelta(hours=2),
        )
        self.assertEqual(len(parsed.walk('VTIMEZONE')), 1)

    def test_make_ical_preserves_existing_timezones(self) -> None:
        start = datetime.datetime(
            2026, 9, 22, 10, 0, tzinfo=ZoneInfo('America/New_York'),
        )
        end = datetime.datetime(
            2026, 9, 22, 15, 0, tzinfo=datetime.timezone.utc,
        )
        self.convert.csv_data = [['Timed', start, end, '', '']]

        calendar = self.convert.make_ical(CSV_CONFIGS)
        parsed = Calendar.from_ical(calendar.to_ical())
        event = parsed.walk('VEVENT')[0]

        self.assertEqual(event.decoded('DTSTART'), start)
        self.assertEqual(event.decoded('DTEND'), end)
        self.assertEqual(event['DTSTART'].params['TZID'], 'America/New_York')
        self.assertEqual(
            event.decoded('DTSTART').utcoffset(), datetime.timedelta(hours=-4),
        )
        self.assertNotIn('TZID', event['DTEND'].params)
        self.assertEqual(event['DTEND'].to_ical(), b'20260922T150000Z')
        self.assertEqual(
            [tz['TZID'] for tz in parsed.walk('VTIMEZONE')],
            ['America/New_York'],
        )

    def test_make_ical_localizes_only_naive_datetimes(self) -> None:
        start = datetime.datetime(2026, 9, 22, 10, 0)
        end = datetime.datetime(
            2026, 9, 22, 9, 0, tzinfo=datetime.timezone.utc,
        )
        self.convert.csv_data = [['Mixed', start, end, '', '']]

        calendar = self.convert.make_ical(CSV_CONFIGS)
        parsed = Calendar.from_ical(calendar.to_ical())
        event = parsed.walk('VEVENT')[0]

        self.assertEqual(event['DTSTART'].params['TZID'], 'Europe/Madrid')
        self.assertEqual(
            event.decoded('DTSTART'), start.replace(
                tzinfo=ZoneInfo('Europe/Madrid'),
            ),
        )
        self.assertEqual(event.decoded('DTEND'), end)
        self.assertNotIn('TZID', event['DTEND'].params)

    def test_make_ical_repeated_timezone_does_not_mutate_rows(self) -> None:
        start = datetime.datetime(2026, 9, 22, 10, 0)
        end = datetime.datetime(2026, 9, 22, 11, 0)
        self.convert.csv_data = [['Timed', start, end, '', '']]
        other_configs = CSV_CONFIGS.copy()
        other_configs['TIMEZONE'] = 'America/New_York'
        no_timezone = CSV_CONFIGS.copy()
        no_timezone['TIMEZONE'] = ''

        first = Calendar.from_ical(self.convert.make_ical(CSV_CONFIGS).to_ical())
        second = Calendar.from_ical(
            self.convert.make_ical(other_configs).to_ical(),
        )
        third = Calendar.from_ical(
            self.convert.make_ical(no_timezone).to_ical(),
        )
        first_event = first.walk('VEVENT')[0]
        second_event = second.walk('VEVENT')[0]
        third_event = third.walk('VEVENT')[0]
        for prop, value in (('DTSTART', start), ('DTEND', end)):
            self.assertEqual(first_event[prop].params['TZID'], 'Europe/Madrid')
            self.assertEqual(
                first_event.decoded(prop),
                value.replace(tzinfo=ZoneInfo('Europe/Madrid')),
            )
            self.assertEqual(
                second_event[prop].params['TZID'], 'America/New_York',
            )
            self.assertEqual(
                second_event.decoded(prop),
                value.replace(tzinfo=ZoneInfo('America/New_York')),
            )
            self.assertNotIn('TZID', third_event[prop].params)
            self.assertEqual(third_event.decoded(prop), value)
        self.assertEqual(self.convert.csv_data, [['Timed', start, end, '', '']])

    def test_make_ical_preserves_numeric_timezone_offsets(self) -> None:
        start = datetime.datetime.fromisoformat('2026-09-22T10:00:00+02:00')
        end = datetime.datetime.fromisoformat('2026-09-22T11:00:00-03:30')
        utc = datetime.datetime(2026, 9, 22, 15, 0, tzinfo=datetime.timezone.utc)
        repeat = start + datetime.timedelta(days=1)
        named = datetime.datetime(
            2026, 9, 22, 10, 0, tzinfo=ZoneInfo('America/New_York'),
        )
        short = datetime.datetime(
            2026, 9, 22, 10, 0,
            tzinfo=datetime.timezone(datetime.timedelta(hours=5, minutes=30), '+05:30'),
        )
        rows = [
            ['Fixed', start, end, '', ''],
            ['Repeat', repeat, utc, '', ''],
            ['Named', named, utc, '', ''],
            ['Short numeric label', short, utc, '', ''],
        ]
        self.convert.csv_data = [row.copy() for row in rows]
        expected_times = [(start, end), (repeat, utc), (named, utc), (short, utc)]
        numeric_tzids = ['UTC+02:00', 'UTC-03:30', '+05:30']
        no_timezone = CSV_CONFIGS.copy()
        no_timezone['TIMEZONE'] = ''
        for configs in (CSV_CONFIGS, no_timezone):
            with self.subTest(timezone=configs['TIMEZONE']):
                calendar = self.convert.make_ical(configs)
                for _ in range(2):
                    calendar = Calendar.from_ical(calendar.to_ical())
                    self.assertCountEqual(
                        [tz['TZID'] for tz in calendar.walk('VTIMEZONE')],
                        [*numeric_tzids, 'America/New_York'],
                    )
                    components = [
                        c['TZID'] if c.name == 'VTIMEZONE' else c.name
                        for c in calendar.subcomponents
                    ]
                    for tzid in numeric_tzids:
                        self.assertLess(
                            components.index(tzid), components.index('VEVENT'),
                        )
                    events = calendar.walk('VEVENT')
                    self.assertEqual(len(events), len(expected_times))
                    for i, (expected_start, expected_end) in enumerate(expected_times):
                        event = events[i]
                        for prop, value in (
                            ('DTSTART', expected_start), ('DTEND', expected_end),
                        ):
                            self.assertEqual(event.decoded(prop), value)
                            self.assertEqual(
                                event.decoded(prop).utcoffset(), value.utcoffset(),
                            )
                    fixed, repeated, named_event, short_event = events
                    self.assertEqual(fixed['DTSTART'].params['TZID'], 'UTC+02:00')
                    self.assertEqual(fixed['DTEND'].params['TZID'], 'UTC-03:30')
                    self.assertEqual(
                        repeated['DTSTART'].params['TZID'], 'UTC+02:00',
                    )
                    self.assertEqual(
                        named_event['DTSTART'].params['TZID'], 'America/New_York',
                    )
                    self.assertEqual(
                        short_event['DTSTART'].params['TZID'], '+05:30',
                    )
                    self.assertNotIn('TZID', repeated['DTEND'].params)
                    self.assertEqual(
                        repeated['DTEND'].to_ical(), b'20260922T150000Z',
                    )
        self.assertEqual(self.convert.csv_data, rows)

    def test_make_ical_does_not_duplicate_known_timezone(self) -> None:
        start = datetime.datetime(
            2026, 9, 22, 10, 0,
            tzinfo=datetime.timezone(datetime.timedelta(0), 'GMT'),
        )
        end = datetime.datetime(2026, 9, 22, 11, 0, tzinfo=datetime.timezone.utc)
        self.convert.csv_data = [['Known fixed timezone', start, end, '', '']]

        calendar = Calendar.from_ical(
            self.convert.make_ical(CSV_CONFIGS).to_ical(),
        )
        event = calendar.walk('VEVENT')[0]
        tzid = event['DTSTART'].params.get('TZID')
        # Some icalendar releases serialize named zero offsets as UTC.
        # If a TZID is emitted, its definition must occur only once.
        self.assertEqual(
            [tz['TZID'] for tz in calendar.walk('VTIMEZONE')], [tzid] if tzid else [],
        )
        self.assertEqual(event.decoded('DTSTART'), start)
        self.assertEqual(event.decoded('DTEND'), end)

    def test_make_ical_preserves_named_fixed_offset(self) -> None:
        start = datetime.datetime(
            2026, 9, 22, 10, 0,
            tzinfo=datetime.timezone(
                datetime.timedelta(hours=2), 'Custom fixed offset',
            ),
        )
        end = datetime.datetime(2026, 9, 22, 11, 0, tzinfo=datetime.timezone.utc)
        self.convert.csv_data = [['Named fixed offset', start, end, '', '']]

        calendar = Calendar.from_ical(
            self.convert.make_ical(CSV_CONFIGS).to_ical(),
        )
        event = calendar.walk('VEVENT')[0]
        self.assertEqual(event.decoded('DTSTART'), start)
        self.assertEqual(event.decoded('DTSTART').utcoffset(), start.utcoffset())
        self.assertEqual(event.decoded('DTEND'), end)
        self.assertEqual(
            [tz['TZID'] for tz in calendar.walk('VTIMEZONE')],
            [event['DTSTART'].params['TZID']],
        )

    def test_make_csv_vevent(self) -> None:
        self.convert.read_ical(EXAMPLE_ICS)
        self.convert.cal.subcomponents[0].name = 'asdf'
        self.convert.make_csv()
        self.assertNotEqual(self.convert.csv_data, [])

    def test_make_csv_no_dtstart(self) -> None:
        self.convert.read_ical(EXAMPLE_ICS)
        del self.convert.cal.subcomponents[0]['DTSTART']
        self.convert.make_csv()
        self.assertEqual(self.convert.csv_data[0][1], '')

    def test_make_csv_no_dtend(self) -> None:
        self.convert.read_ical(EXAMPLE_ICS)
        del self.convert.cal.subcomponents[0]['DTEND']
        self.convert.make_csv()
        self.assertEqual(self.convert.csv_data[0][2], '')

    def test_make_csv_duration(self) -> None:
        self.convert.read_ical(EXAMPLE_ICS)
        event = self.convert.cal.subcomponents[0]
        start = event.decoded('DTSTART')
        del event['DTEND']
        event.add('duration', datetime.timedelta(hours=1))
        self.convert.make_csv()
        self.assertEqual(
            self.convert.csv_data[0][2], str(start + datetime.timedelta(hours=1)),
        )

    def test_make_csv_all_day_duration(self) -> None:
        self.convert.cal = Calendar.from_ical(
            'BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\n'
            'DTSTART;VALUE=DATE:20210120\r\nDURATION:P2D\r\n'
            'END:VEVENT\r\nEND:VCALENDAR\r\n',
        )
        self.convert.make_csv()
        self.assertEqual(self.convert.csv_data[0][2], '2021-01-22')

    def test_make_csv_duration_across_dst(self) -> None:
        cases = [
            # Hours, minutes, and seconds are exact elapsed time.
            ('20260329T003000', 'PT3H', '2026-03-29 04:30:00+02:00'),
            ('20261025T003000', 'PT3H', '2026-10-25 02:30:00+01:00'),
            # Days and weeks are nominal calendar time.
            ('20260328T120000', 'P1D', '2026-03-29 12:00:00+02:00'),
            ('20260328T120000', 'P1DT1H', '2026-03-29 13:00:00+02:00'),
        ]
        for dtstart, duration, expected in cases:
            with self.subTest(duration=duration):
                self.convert = convert.Convert()
                self.convert.cal = Calendar.from_ical(
                    'BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\n'
                    f'DTSTART;TZID=Europe/Paris:{dtstart}\r\n'
                    f'DURATION:{duration}\r\n'
                    'END:VEVENT\r\nEND:VCALENDAR\r\n',
                )
                self.convert.make_csv()
                self.assertEqual(self.convert.csv_data[0][2], expected)

    def test_make_csv_naive_duration(self) -> None:
        self.convert.cal = Calendar.from_ical(
            'BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\n'
            'DTSTART:20260329T003000\r\nDURATION:PT3H\r\n'
            'END:VEVENT\r\nEND:VCALENDAR\r\n',
        )
        self.convert.make_csv()
        self.assertEqual(self.convert.csv_data[0][2], '2026-03-29 03:30:00')

    def test_make_csv_duration_no_dtstart(self) -> None:
        self.convert.read_ical(EXAMPLE_ICS)
        event = self.convert.cal.subcomponents[0]
        del event['DTSTART']
        del event['DTEND']
        event.add('duration', datetime.timedelta(hours=1))
        self.convert.make_csv()
        self.assertEqual(self.convert.csv_data[0][2], '')

    def test_save_ical(self) -> None:
        self.convert.read_ical(EXAMPLE_ICS)
        with tempfile.NamedTemporaryFile() as temp:
            self.convert.save_ical(temp.name)

    def test_save_csv(self) -> None:
        self.convert.read_csv(EXAMPLE_CSV)
        with tempfile.NamedTemporaryFile() as temp:
            self.convert.save_csv(temp.name)
