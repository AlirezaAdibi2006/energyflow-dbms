from datetime import date, datetime, time, timezone
from decimal import Decimal
import re

import jdatetime
from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError

from .models import ConsumptionRecord, GenerationRecord, ManualPrice, PowerPlant

DIGITS = str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩−', '01234567890123456789-')
REFERENCE_LABELS = {
    'DE': 'آلمان', 'LU': 'لوکزامبورگ', 'DE_LU': 'منطقهٔ معاملاتی آلمان–لوکزامبورگ',
    'SOLAR': 'خورشیدی', 'WIND': 'بادی', 'HYDRO': 'برق‌آبی', 'GAS': 'گاز طبیعی', 'OTHER': 'سایر',
}


def reference_label(obj):
    return REFERENCE_LABELS.get(obj.code, obj.name)


def parse_date(value):
    text = value.strip().translate(DIGITS).replace('/', '-')
    if not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', text):
        raise ValueError('Invalid date shape')
    year, month, day = map(int, text.split('-'))
    if 1300 <= year < 1600:
        return jdatetime.date(year, month, day).togregorian()
    if not 1900 <= year <= 2200:
        raise ValueError('Unsupported Gregorian year')
    return date(year, month, day)


def as_hour(value):
    return datetime.combine(value, time.min, tzinfo=timezone.utc)


class LocalDateField(forms.CharField):
    def to_python(self, value):
        value = super().to_python(value)
        if not value:
            return None
        try:
            return parse_date(value)
        except ValueError as exc:
            raise ValidationError('تاریخ معتبر وارد کنید؛ مانند ۱۴۰۳/۰۱/۰۱ یا 2024-03-20.') from exc


class LocalHourField(forms.DateTimeField):
    def prepare_value(self, value):
        if isinstance(value, datetime):
            value = value.astimezone(timezone.utc)
            day = jdatetime.date.fromgregorian(date=value.date())
            return f'{day:%Y/%m/%d} {value:%H:%M}'.translate(str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹'))
        return value

    def to_python(self, value):
        if not value:
            return None
        try:
            day, clock = value.strip().translate(DIGITS).replace('T', ' ').split()
            if len(clock) != 5 or clock[2] != ':' or clock[3:] != '00':
                raise ValueError('Expected HH:00')
            return as_hour(parse_date(day)).replace(hour=int(clock[:2]))
        except (ValueError, AttributeError) as exc:
            raise ValidationError('تاریخ و ساعت کامل UTC وارد کنید؛ مانند ۱۳۹۷/۱۰/۱۱ ۰۸:۰۰.') from exc


class LocalDecimalField(forms.DecimalField):
    def to_python(self, value):
        if isinstance(value, str):
            value = value.strip().translate(DIGITS).replace('٬', '').replace('٫', '.')
        return super().to_python(value)


class OperatorLoginForm(AuthenticationForm):
    username = forms.CharField(label='نام کاربری', max_length=150, widget=forms.TextInput(attrs={'autocomplete': 'username', 'autofocus': True}))
    error_messages = {
        'invalid_login': 'نام کاربری یا گذرواژه درست نیست.',
        'inactive': 'این حساب فعال نیست.',
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['password'].label = 'گذرواژه'


class OperatorForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if isinstance(field, forms.ModelChoiceField):
                field.empty_label = 'انتخاب کنید'
                field.label_from_instance = lambda obj: str(obj) if isinstance(obj, PowerPlant) else reference_label(obj)

class PlantForm(OperatorForm):
    capacity_mw = LocalDecimalField(label='ظرفیت نامی (مگاوات)', min_value=Decimal('0.0001'), max_digits=14, decimal_places=4, widget=forms.TextInput(attrs={'inputmode': 'decimal', 'dir': 'ltr'}))

    class Meta:
        model = PowerPlant
        fields = ['code', 'name', 'country', 'source', 'capacity_mw']
        labels = {'code': 'شناسهٔ نیروگاه', 'name': 'نام نیروگاه', 'country': 'کشور', 'source': 'منبع انرژی'}
        help_texts = {'code': 'با حرف لاتین یا رقم شروع کنید؛ حروف بزرگ، ارقام، خط تیره و زیرخط مجازند.'}
        error_messages = {'code': {'unique': 'این شناسه قبلاً ثبت شده است.', 'invalid': 'شناسهٔ نیروگاه معتبر نیست.'}}

    def clean_code(self):
        return self.cleaned_data['code'].translate(DIGITS).upper()


class ObservationForm(OperatorForm):
    hour = LocalHourField(label='آغاز ساعت (UTC)', help_text='شمسی یا میلادی؛ ساعت را به‌صورت ۰۸:۰۰ وارد کنید.', widget=forms.TextInput(attrs={'dir': 'ltr', 'placeholder': '۱۳۹۷/۱۰/۱۱ ۰۸:۰۰'}))

    def clean(self):
        data = super().clean()
        parent = self.Meta.fields[0]
        if data.get(parent) and data.get('hour') and self.Meta.model.objects.filter(
            **{parent: data[parent], 'hour': data['hour']},
        ).exclude(pk=self.instance.pk).exists():
            self.add_error('hour', 'برای این مورد، در این ساعت قبلاً یک رکورد ثبت شده است.')
        return data


class ConsumptionForm(ObservationForm):
    mwh = LocalDecimalField(label='مصرف (مگاوات‌ساعت)', min_value=0, max_digits=14, decimal_places=4, widget=forms.TextInput(attrs={'inputmode': 'decimal', 'dir': 'ltr'}))

    class Meta:
        model = ConsumptionRecord
        fields = ['country', 'hour', 'mwh']
        labels = {'country': 'کشور'}


class GenerationForm(ObservationForm):
    mwh = LocalDecimalField(label='تولید (مگاوات‌ساعت)', min_value=0, max_digits=14, decimal_places=4, widget=forms.TextInput(attrs={'inputmode': 'decimal', 'dir': 'ltr'}))

    class Meta:
        model = GenerationRecord
        fields = ['plant', 'hour', 'mwh']
        labels = {'plant': 'نیروگاه'}


class PriceForm(ObservationForm):
    eur_mwh = LocalDecimalField(label='قیمت (یورو بر مگاوات‌ساعت)', max_digits=14, decimal_places=4, widget=forms.TextInput(attrs={'inputmode': 'decimal', 'dir': 'ltr'}))

    class Meta:
        model = ManualPrice
        fields = ['zone', 'hour', 'eur_mwh']
        labels = {'zone': 'منطقهٔ معاملاتی'}


class DateRangeForm(forms.Form):
    start = LocalDateField(label='از تاریخ', required=False, widget=forms.TextInput(attrs={'placeholder': '۱۳۹۷/۱۰/۱۱', 'dir': 'ltr'}))
    end = LocalDateField(label='تا تاریخ (شامل)', required=False, widget=forms.TextInput(attrs={'placeholder': '۱۳۹۸/۱۰/۱۰', 'dir': 'ltr'}))

    def clean(self):
        data = super().clean()
        if data.get('start') and data.get('end') and data['start'] > data['end']:
            self.add_error('end', 'تاریخ پایان نباید پیش از تاریخ آغاز باشد.')
        return data


class HistoryFilter(DateRangeForm):
    metric = forms.ChoiceField(label='شاخص', required=False, choices=[('', 'همهٔ شاخص‌ها'), ('load_mw', 'مصرف برق'), ('solar_mw', 'تولید خورشیدی'), ('wind_mw', 'تولید بادی خشکی')])


class AnalyticsFilter(DateRangeForm):
    bucket = forms.ChoiceField(label='دورهٔ تجمیع', required=False, choices=[('month', 'ماهانه (میلادی)'), ('year', 'سالانه (میلادی)'), ('day', 'روزانه')])
