import csv
from datetime import date, datetime, time, timezone
from decimal import Decimal, InvalidOperation

from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, transaction

from energy.models import BiddingZone, Country, HistoricalEnergyRecord, LIMIT, OpsdPrice

COLUMNS = (
    'utc_timestamp', 'DE_load_actual_entsoe_transparency', 'DE_solar_generation_actual',
    'DE_wind_onshore_generation_actual', 'DE_LU_price_day_ahead',
)
BATCH = 1000


def parse_amount(raw, signed=False):
    if not raw.strip():
        return None
    value = Decimal(raw)
    if not value.is_finite() or not (-LIMIT if signed else 0) <= value <= LIMIT or value.as_tuple().exponent < -4:
        raise ValueError(f'invalid measurement {raw!r}')
    return value


class Command(BaseCommand):
    help = 'Import the OPSD 2020-10-06 hourly single-index CSV for DE and DE–LU.'

    def add_arguments(self, parser):
        parser.add_argument('csv_path')
        parser.add_argument('--start', type=date.fromisoformat, default=date(2019, 1, 1))
        parser.add_argument('--end', type=date.fromisoformat, default=date(2020, 1, 1), help='Exclusive UTC date.')

    def handle(self, csv_path, start, end, **options):
        if start >= end:
            raise CommandError('--start must precede --end.')
        lower, upper = (datetime.combine(d, time.min, tzinfo=timezone.utc) for d in (start, end))
        batch_history, batch_prices = [], []
        scanned = energy_count = price_count = 0
        line = 1

        def flush():
            HistoricalEnergyRecord.objects.bulk_create(batch_history, batch_size=BATCH, ignore_conflicts=True)
            OpsdPrice.objects.bulk_create(batch_prices, batch_size=BATCH, ignore_conflicts=True)
            batch_history.clear()
            batch_prices.clear()

        try:
            with open(csv_path, encoding='utf-8-sig', newline='') as stream, transaction.atomic():
                rows = csv.reader(stream, strict=True)
                header = next(rows, [])
                if any(header.count(col) != 1 for col in COLUMNS):
                    raise ValueError('expected the hourly single-index header; required column missing or repeated')
                indexes = [header.index(col) for col in COLUMNS]
                country = Country.objects.get(code='DE')
                zone = BiddingZone.objects.get(code='DE_LU')
                previous = None
                for row in rows:
                    line = rows.line_num
                    if len(row) != len(header):
                        raise ValueError('wrong number of columns')
                    stamp, load, solar, wind, price = (row[i] for i in indexes)
                    hour = datetime.fromisoformat(stamp.replace('Z', '+00:00'))
                    if hour.utcoffset() is None or hour.utcoffset().total_seconds() != 0 or hour.minute or hour.second or hour.microsecond:
                        raise ValueError('timestamp must be an exact UTC hour')
                    if previous is not None and hour <= previous:
                        raise ValueError('duplicate or out-of-order timestamp in input')
                    previous = hour
                    if not lower <= hour < upper:
                        continue
                    scanned += 1
                    load, solar, wind = map(parse_amount, (load, solar, wind))
                    price = parse_amount(price, signed=True)
                    if any(value is not None for value in (load, solar, wind)):
                        batch_history.append(HistoricalEnergyRecord(country=country, hour=hour, load_mw=load, solar_mw=solar, wind_mw=wind))
                        energy_count += 1
                    if price is not None:
                        batch_prices.append(OpsdPrice(zone=zone, hour=hour, eur_mwh=price))
                        price_count += 1
                    if max(len(batch_history), len(batch_prices)) >= BATCH:
                        flush()
                if not scanned:
                    raise ValueError('no timestamps within the requested date range')
                flush()
        except (ValueError, InvalidOperation, OSError, csv.Error, DatabaseError, Country.DoesNotExist, BiddingZone.DoesNotExist) as exc:
            raise CommandError(f'Import rolled back near line {line}: {exc}') from exc
        self.stdout.write(self.style.SUCCESS(
            f'{scanned:,} selected hours; {energy_count:,} country and {price_count:,} price rows offered. Existing keys preserved.'
        ))
