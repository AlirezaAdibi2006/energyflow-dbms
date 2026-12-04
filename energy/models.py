from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.db.models.lookups import Exact
from django.utils import timezone
from django.core.exceptions import ValidationError

LIMIT = Decimal('9999999999.9999')
COUNTRY_CODE = r'^[A-Z]{2}$'
PLANT_CODE = r'^[A-Z0-9][A-Z0-9_-]*$'


def amount(minimum=0, **kwargs):
    return models.DecimalField(max_digits=14, decimal_places=4, validators=[
        MinValueValidator(minimum), MaxValueValidator(LIMIT),
    ], **kwargs)


def bounded(field, minimum=0, nullable=False):
    check = models.Q(**{f'{field}__gte': minimum, f'{field}__lte': LIMIT})
    return check | models.Q(**{f'{field}__isnull': True}) if nullable else check


def validate_hour(value):
    utc = value.astimezone(timezone.get_default_timezone())
    if utc.minute or utc.second or utc.microsecond:
        raise ValidationError('Enter an exact UTC hour (minutes and seconds must be zero).')


def hour_constraints(parent, prefix):
    return [
        models.UniqueConstraint(fields=[parent, 'hour'], name=f'{prefix}_key'),
        models.CheckConstraint(condition=Exact(
            models.F('hour'), models.Func(models.Value('hour'), models.F('hour'), models.Value('UTC'),
                                         function='DATE_TRUNC', output_field=models.DateTimeField()),
        ), name=f'{prefix}_utc_hour'),
    ]


class Reference(models.Model):
    name = models.CharField(max_length=80)

    class Meta:
        abstract = True
        ordering = ['code']

    def __str__(self):
        return f'{self.code} — {self.name}'


class Country(Reference):
    code = models.CharField(max_length=2, unique=True, validators=[RegexValidator(COUNTRY_CODE)])

    class Meta(Reference.Meta):
        db_table = 'ef_country'
        constraints = [models.CheckConstraint(condition=models.Q(code__regex=COUNTRY_CODE), name='ef_country_code')]


class EnergySource(Reference):
    code = models.CharField(max_length=24, unique=True)

    class Meta(Reference.Meta):
        db_table = 'ef_source'


class BiddingZone(Reference):
    code = models.CharField(max_length=12, unique=True)

    class Meta(Reference.Meta):
        db_table = 'ef_zone'


class PowerPlant(models.Model):
    code = models.CharField(max_length=24, unique=True, validators=[RegexValidator(PLANT_CODE, 'Use uppercase letters, digits, hyphen or underscore; start with a letter or digit.')])
    name = models.CharField(max_length=120)
    country = models.ForeignKey(Country, on_delete=models.PROTECT)
    source = models.ForeignKey(EnergySource, on_delete=models.PROTECT)
    capacity_mw = amount(Decimal('0.0001'), verbose_name='Capacity (MW)')

    class Meta:
        db_table = 'ef_plant'
        ordering = ['code']
        constraints = [
            models.CheckConstraint(condition=models.Q(code__regex=PLANT_CODE), name='ef_plant_code'),
            models.CheckConstraint(condition=bounded('capacity_mw', Decimal('0.0001')), name='ef_plant_capacity'),
        ]

    def __str__(self):
        return f'{self.code} — {self.name}'


class Hourly(models.Model):
    hour = models.DateTimeField(validators=[validate_hour], verbose_name='Hour start (UTC)')

    class Meta:
        abstract = True
        ordering = ['-hour', '-pk']


class GenerationRecord(Hourly):
    plant = models.ForeignKey(PowerPlant, on_delete=models.PROTECT, db_index=False)
    mwh = amount(verbose_name='Generation (MWh)')

    class Meta(Hourly.Meta):
        db_table = 'ef_generation'
        constraints = hour_constraints('plant', db_table) + [
            models.CheckConstraint(condition=bounded('mwh'), name='ef_generation_mwh'),
        ]


class ConsumptionRecord(Hourly):
    country = models.ForeignKey(Country, on_delete=models.PROTECT, db_index=False)
    mwh = amount(verbose_name='Consumption (MWh)')

    class Meta(Hourly.Meta):
        db_table = 'ef_consumption'
        constraints = hour_constraints('country', db_table) + [
            models.CheckConstraint(condition=bounded('mwh'), name='ef_consumption_mwh'),
        ]


class HistoricalEnergyRecord(Hourly):
    country = models.ForeignKey(Country, on_delete=models.PROTECT, db_index=False)
    load_mw = amount(null=True, blank=True)
    solar_mw = amount(null=True, blank=True)
    wind_mw = amount(null=True, blank=True)

    class Meta(Hourly.Meta):
        db_table = 'ef_history'
        constraints = hour_constraints('country', db_table) + [
            models.CheckConstraint(condition=bounded('load_mw', nullable=True), name='ef_history_load'),
            models.CheckConstraint(condition=bounded('solar_mw', nullable=True), name='ef_history_solar'),
            models.CheckConstraint(condition=bounded('wind_mw', nullable=True), name='ef_history_wind'),
            models.CheckConstraint(condition=~models.Q(load_mw__isnull=True, solar_mw__isnull=True, wind_mw__isnull=True), name='ef_history_has_metric'),
        ]


class ZonePrice(Hourly):
    zone = models.ForeignKey(BiddingZone, on_delete=models.PROTECT, db_index=False)
    eur_mwh = amount(-LIMIT, verbose_name='Price (EUR/MWh)')

    class Meta(Hourly.Meta):
        abstract = True


class OpsdPrice(ZonePrice):
    class Meta(ZonePrice.Meta):
        db_table = 'ef_opsd_price'
        constraints = hour_constraints('zone', db_table) + [
            models.CheckConstraint(condition=bounded('eur_mwh', -LIMIT), name='ef_opsd_price_amount'),
        ]


class ManualPrice(ZonePrice):
    class Meta(ZonePrice.Meta):
        db_table = 'ef_manual_price'
        constraints = hour_constraints('zone', db_table) + [
            models.CheckConstraint(condition=bounded('eur_mwh', -LIMIT), name='ef_manual_price_amount'),
        ]
