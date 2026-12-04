from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from django.db import connection

from .forms import as_hour

SQL_DIRECTORY = Path(__file__).with_name('sql')


def date_bounds(cleaned):
    start, end = cleaned.get('start'), cleaned.get('end')
    return as_hour(start) if start else None, as_hour(end + timedelta(days=1)) if end else None


def date_queryset(queryset, cleaned):
    start, stop = date_bounds(cleaned)
    if start:
        queryset = queryset.filter(hour__gte=start)
    if stop:
        queryset = queryset.filter(hour__lt=stop)
    return queryset


def analytics(cleaned):
    start, stop = date_bounds(cleaned)
    bucket = cleaned.get('bucket') or 'month'
    with connection.cursor() as cursor:
        cursor.execute((SQL_DIRECTORY / 'analytics.sql').read_text(encoding='utf-8'), [bucket, start, stop])
        fields = [column.name for column in cursor.description]
        result = [dict(zip(fields, row)) for row in cursor.fetchall()]
    summary, *series = result
    return summary, [
        {key: float(value) if isinstance(value, Decimal) else value for key, value in row.items() if key != 'plants'}
        for row in series
    ]
