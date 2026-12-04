from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation

import jdatetime
from django import template

from energy.forms import reference_label

register = template.Library()
PERSIAN = str.maketrans('0123456789,.-', '۰۱۲۳۴۵۶۷۸۹٬٫−')


@register.filter
def digits(value):
    return str(value).translate(str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹'))


@register.filter
def fa_number(value, precision=2):
    if value is None:
        return '—'
    try:
        number = Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        return value
    precision = int(precision)
    text = f'{number:,.{precision}f}'
    return (text.rstrip('0').rstrip('.') if '.' in text else text).translate(PERSIAN)


@register.filter
def jalali(value):
    if isinstance(value, datetime):
        value = value.astimezone(timezone.utc)
        day = jdatetime.date.fromgregorian(date=value.date())
        return digits(f'{day:%Y/%m/%d} · {value:%H:%M}')
    if isinstance(value, date):
        return digits(f'{jdatetime.date.fromgregorian(date=value):%Y/%m/%d}')
    return value


@register.filter
def local_ref(value):
    return reference_label(value)


@register.filter
def lab_value(value):
    if isinstance(value, date):
        return jalali(value)
    if isinstance(value, (int, Decimal)):
        return fa_number(value, 4)
    return '—' if value is None else value


@register.filter
def lab_heading(value):
    return {
        'hour': 'آغاز ساعت (UTC)', 'day': 'روز', 'month': 'آغاز ماه میلادی', 'year': 'آغاز سال میلادی',
        'load_mw': 'بار (مگاوات)', 'load_mwh': 'مصرف (مگاوات‌ساعت)', 'solar_mwh': 'تولید خورشیدی (مگاوات‌ساعت)',
        'wind_mwh': 'تولید بادی (مگاوات‌ساعت)', 'change_mwh': 'تغییر مصرف (مگاوات‌ساعت)', 'plant_code': 'شناسهٔ نیروگاه',
        'name': 'نام', 'country_code': 'کد کشور', 'source_code': 'کد منبع', 'plants': 'تعداد نیروگاه',
        'capacity_mw': 'ظرفیت (مگاوات)', 'mwh': 'تولید دستی (مگاوات‌ساعت)', 'eur_mwh': 'قیمت (یورو/مگاوات‌ساعت)',
        'min_price': 'کمینه (یورو/مگاوات‌ساعت)', 'max_price': 'بیشینه (یورو/مگاوات‌ساعت)',
        'avg_price': 'میانگین (یورو/مگاوات‌ساعت)', 'price_hours': 'ساعات دارای قیمت',
        'renewable_pct': 'سهم خورشید و باد (%)', 'matched_hours': 'ساعات پوشش مشترک',
    }.get(value, value)
