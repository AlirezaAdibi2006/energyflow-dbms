"""Reproduce the EnergyFlow inspection of the official hourly OPSD CSV."""
import argparse
import csv
import hashlib
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

COLUMNS = (
    'DE_load_actual_entsoe_transparency', 'DE_solar_generation_actual',
    'DE_wind_onshore_generation_actual', 'DE_LU_price_day_ahead',
)
START = datetime(2019, 1, 1, tzinfo=timezone.utc)
STOP = datetime(2020, 1, 1, tzinfo=timezone.utc)


def inspect(path):
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    print(f'{path.stat().st_size:,} bytes; SHA-256 {digest}')
    seen = set()
    total = selected = irregular = 0
    previous = None
    all_blank = [0] * len(COLUMNS)
    selected_blank = all_blank.copy()
    extremes = [[None, None] for _ in COLUMNS]
    with path.open(encoding='utf-8-sig', newline='') as stream:
        rows = csv.reader(stream)
        header = next(rows)
        stamp_i = header.index('utc_timestamp')
        indexes = [header.index(column) for column in COLUMNS]
        for row in rows:
            total += 1
            hour = datetime.fromisoformat(row[stamp_i].replace('Z', '+00:00'))
            if previous is not None and hour - previous != timedelta(hours=1):
                irregular += 1
            previous = hour
            seen.add(hour)
            in_window = START <= hour < STOP
            selected += int(in_window)
            for i, column in enumerate(indexes):
                raw = row[column].strip()
                all_blank[i] += int(not raw)
                if not in_window:
                    continue
                if not raw:
                    selected_blank[i] += 1
                    continue
                value = Decimal(raw)
                low, high = extremes[i]
                extremes[i] = [value if low is None else min(low, value), value if high is None else max(high, value)]
    print(f'{len(header)} columns; {total:,} rows; {len(seen):,} unique hours; {irregular} irregular intervals')
    print(f'{min(seen).isoformat()} to {max(seen).isoformat()}; {selected:,} hours in 2019 UTC')
    for i, name in enumerate(COLUMNS):
        print(f'{name}: {all_blank[i]:,} total blanks; {selected_blank[i]:,} in 2019; 2019 range {extremes[i]}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv', type=Path)
    inspect(parser.parse_args().csv)
