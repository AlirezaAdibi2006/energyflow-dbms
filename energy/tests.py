import csv
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, connection, transaction
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse

from .forms import parse_date
from .lab import LESSONS, run_lesson
from .management.commands.import_opsd import COLUMNS
from .models import (BiddingZone, ConsumptionRecord, Country, EnergySource, GenerationRecord,
                     HistoricalEnergyRecord, ManualPrice, OpsdPrice, PowerPlant)
from .services import analytics

HOUR = datetime(2019, 1, 1, tzinfo=timezone.utc)


class DomainTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.country = Country.objects.get(code='DE')
        cls.zone = BiddingZone.objects.get(code='DE_LU')
        cls.source = EnergySource.objects.get(code='SOLAR')
        cls.plant = PowerPlant.objects.create(code='T1', name='نیروگاه آزمایشی', country=cls.country, source=cls.source, capacity_mw=10)
        cls.operator = get_user_model().objects.create_user('operator', password='example-classroom-password')

    def setUp(self):
        self.client.force_login(self.operator)

    def test_pages_require_authentication(self):
        self.client.logout()
        for name, args in [('overview', ()), ('chart-data', ()), ('history', ()), ('sql-lab', ()), ('create', ('plants',))]:
            with self.subTest(name=name):
                self.assertRedirects(self.client.get(reverse(name, args=args)), f'/accounts/login/?next={reverse(name, args=args)}')
        self.assertContains(self.client.get(reverse('login')), 'نام کاربری')
        self.assertRedirects(self.client.post(reverse('login'), {'username': 'operator', 'password': 'example-classroom-password'}), reverse('overview'))

    def test_csrf_and_logout_require_post(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.operator)
        self.assertEqual(client.post(reverse('create', args=['plants'])).status_code, 403)
        self.assertEqual(client.get(reverse('logout')).status_code, 405)
        self.assertContains(client.post(reverse('logout')), 'درخواست تأیید نشد', status_code=403)
        client.get(reverse('overview'))
        self.assertRedirects(client.post(reverse('logout'), {'csrfmiddlewaretoken': client.cookies['csrftoken'].value}), reverse('login'))

    def test_plant_crud_and_search(self):
        payload = {'code': 'solar-۲', 'name': 'آفتاب', 'country': self.country.pk, 'source': self.source.pk, 'capacity_mw': '۱٬۲۳۴٫۵'}
        url = reverse('create', args=['plants'])
        self.assertContains(self.client.get(url), 'ظرفیت نامی')
        response = self.client.post(url, payload)
        self.assertEqual(response.status_code, 302, response.context and response.context['form'].errors)
        plant = PowerPlant.objects.get(code='SOLAR-2')
        self.assertEqual(plant.capacity_mw, Decimal('1234.5'))
        self.assertContains(self.client.get(response.url), 'آفتاب')
        listing = reverse('records', args=['plants'])
        self.assertContains(self.client.get(listing, {'q': 'آفتاب', 'country': 'DE', 'source': 'SOLAR'}), 'آفتاب')
        self.assertNotContains(self.client.get(listing, {'source': 'WIND'}), 'آفتاب')
        edit = reverse('edit', args=['plants', plant.pk])
        self.assertEqual(self.client.get(edit).status_code, 200)
        self.assertEqual(self.client.post(edit, {**payload, 'capacity_mw': '۲'}).status_code, 302)
        plant.refresh_from_db()
        self.assertEqual(plant.capacity_mw, 2)
        delete = reverse('delete', args=['plants', plant.pk])
        self.assertContains(self.client.get(delete), 'تأیید حذف')
        self.assertTrue(PowerPlant.objects.filter(pk=plant.pk).exists())
        self.assertRedirects(self.client.post(delete), listing)
        self.assertFalse(PowerPlant.objects.filter(pk=plant.pk).exists())

    def test_all_hourly_crud_and_duplicate_feedback(self):
        for resource, model, field, ref, metric, value in [
            ('generation', GenerationRecord, 'plant', self.plant, 'mwh', '۱۰٫۵'),
            ('consumption', ConsumptionRecord, 'country', self.country, 'mwh', '۱۰٫۵'),
            ('prices', ManualPrice, 'zone', self.zone, 'eur_mwh', '−۱۰٫۵'),
        ]:
            with self.subTest(resource=resource):
                url = reverse('create', args=[resource])
                payload = {field: ref.pk, 'hour': '۱۳۹۷/۱۰/۱۱ ۰۰:۰۰', metric: value}
                response = self.client.post(url, payload)
                self.assertEqual(response.status_code, 302, response.context and response.context['form'].errors)
                item = model.objects.get()
                self.assertEqual(item.hour, HOUR)
                self.assertEqual(getattr(item, metric), Decimal('-10.5' if metric == 'eur_mwh' else '10.5'))
                self.assertContains(self.client.get(response.url), '۱۳۹۷/۱۰/۱۱')
                self.assertContains(self.client.post(url, payload), 'قبلاً یک رکورد')
                edit = reverse('edit', args=[resource, item.pk])
                self.assertContains(self.client.get(edit), '۱۳۹۷/۱۰/۱۱ ۰۰:۰۰')
                self.assertEqual(self.client.post(edit, {**payload, metric: '۲'}).status_code, 302)
                item.refresh_from_db()
                self.assertEqual(getattr(item, metric), 2)
                self.assertEqual(self.client.post(reverse('delete', args=[resource, item.pk])).status_code, 302)
                self.assertFalse(model.objects.exists())

    def test_validations_and_protected_delete(self):
        self.assertEqual(parse_date('۱۴۰۳/۰۱/۰۱').isoformat(), '2024-03-20')
        with self.assertRaises(ValueError):
            parse_date('۱۳۹۹/۱۳/۰۱')
        invalid = self.client.post(reverse('create', args=['generation']), {'plant': self.plant.pk, 'hour': '۱۳۹۷/۱۰/۱۱ ۰۰:۰۱', 'mwh': '-1'})
        self.assertEqual(set(invalid.context['form'].errors), {'hour', 'mwh'})
        self.assertFalse(GenerationRecord.objects.exists())
        GenerationRecord.objects.create(plant=self.plant, hour=HOUR, mwh=1)
        detail = reverse('detail', args=['plants', self.plant.pk])
        self.assertContains(self.client.post(reverse('delete', args=['plants', self.plant.pk]), follow=True), 'رکوردهای وابسته')
        self.assertEqual(self.client.get(detail).status_code, 200)

    def test_postgresql_constraints_without_forms(self):
        self.assertEqual(connection.vendor, 'postgresql')
        ConsumptionRecord.objects.create(country=self.country, hour=HOUR, mwh=1)
        invalid = [
            (ConsumptionRecord, dict(country=self.country, hour=HOUR, mwh=2), 'ef_consumption_key'),
            (ConsumptionRecord, dict(country=self.country, hour=HOUR + timedelta(minutes=1), mwh=1), 'ef_consumption_utc_hour'),
            (ConsumptionRecord, dict(country=self.country, hour=HOUR + timedelta(hours=1), mwh=-1), 'ef_consumption_mwh'),
            (HistoricalEnergyRecord, dict(country=self.country, hour=HOUR), 'ef_history_has_metric'),
            (GenerationRecord, dict(plant_id=999999, hour=HOUR, mwh=1), None),
        ]
        for model, values, name in invalid:
            with self.subTest(values=values):
                with self.assertRaises(IntegrityError) as error, transaction.atomic():
                    model.objects.create(**values)
                    with connection.cursor() as cursor:
                        cursor.execute('SET CONSTRAINTS ALL IMMEDIATE')
                if name:
                    self.assertEqual(error.exception.__cause__.diag.constraint_name, name)
                else:
                    self.assertEqual(error.exception.__cause__.sqlstate, '23503')

    def test_analytics_from_postgres_and_slice(self):
        HistoricalEnergyRecord.objects.create(country=self.country, hour=HOUR, load_mw=100, solar_mw=20, wind_mw=30)
        HistoricalEnergyRecord.objects.create(country=self.country, hour=HOUR + timedelta(hours=1), load_mw=200, wind_mw=20)
        HistoricalEnergyRecord.objects.create(country=self.country, hour=HOUR + timedelta(days=1), load_mw=700, solar_mw=7, wind_mw=7)
        OpsdPrice.objects.create(zone=self.zone, hour=HOUR, eur_mwh=-20)
        OpsdPrice.objects.create(zone=self.zone, hour=HOUR + timedelta(hours=3), eur_mwh=30)
        ManualPrice.objects.create(zone=self.zone, hour=HOUR, eur_mwh=999)
        ConsumptionRecord.objects.create(country=self.country, hour=HOUR, mwh=999)
        params = {'start': '۱۳۹۷/۱۰/۱۱', 'end': '۱۳۹۷/۱۰/۱۱', 'bucket': 'day'}
        response = self.client.get(reverse('analytics'), params)
        self.assertContains(response, 'پوشش داده‌ها')
        summary = response.context['summary']
        self.assertEqual(tuple(summary[k] for k in ('load_gwh', 'renewable_pct', 'avg_price', 'load_hours', 'matched_hours', 'price_hours', 'plants')), (Decimal('0.3'), 50, 5, 2, 1, 2, 1))
        chart = self.client.get(reverse('chart-data'), params).json()
        self.assertEqual(chart['bucket'], 'day')
        self.assertEqual([item['period'] for item in chart['series']], ['2019-01-01'])
        self.assertEqual(self.client.get(reverse('chart-data'), {'bucket': 'week'}).status_code, 400)
        self.assertEqual(analytics({'start': parse_date('2021-01-01')})[1], [])
        history = self.client.get(reverse('history'), {'end': '۱۳۹۷/۱۰/۱۱', 'metric': 'solar_mw'})
        self.assertEqual(history.context['page'].paginator.count, 1)
        self.assertContains(self.client.get(reverse('opsd-prices')), 'آلمان–لوکزامبورگ')
        self.assertContains(self.client.get(reverse('database')), 'ef_history')

    def test_lab_runs_every_lesson_and_rolls_back_writes(self):
        HistoricalEnergyRecord.objects.create(country=self.country, hour=HOUR, load_mw=71000)
        for key, lesson in LESSONS.items():
            with self.subTest(key=key):
                url = reverse('sql-lab') + f'?lesson={key}'
                page = self.client.get(url)
                self.assertContains(page, lesson.title)
                if lesson.writes:
                    self.assertIsNone(page.context['result'])
                    self.assertContains(self.client.post(url), 'بازگردانده شد')
        self.assertEqual(run_lesson('load_peaks')[1], [(HOUR, Decimal('71000'))])
        self.assertEqual(run_lesson('update_capacity')[1], [('LAB-UPDATE', Decimal('12.5'))])
        self.assertEqual(run_lesson('delete_fixture')[1][0][0], 'LAB-DELETE')
        with connection.cursor() as cursor:
            cursor.execute("SELECT to_regclass('pg_temp.lab_plant')")
            self.assertIsNone(cursor.fetchone()[0])
        self.assertEqual(PowerPlant.objects.count(), 1)
        self.assertEqual(self.client.get(reverse('sql-lab'), {'lesson': 'unknown'}).status_code, 404)


class ImportTests(TestCase):
    def write_csv(self, folder, rows):
        path = Path(folder) / 'synthetic-opsd.csv'
        with path.open('w', newline='', encoding='utf-8') as stream:
            writer = csv.writer(stream)
            writer.writerow(COLUMNS)
            writer.writerows(rows)
        return path

    def test_idempotence_missing_values_and_manual_separation(self):
        country = Country.objects.get(code='DE')
        zone = BiddingZone.objects.get(code='DE_LU')
        ConsumptionRecord.objects.create(country=country, hour=HOUR, mwh=777)
        ManualPrice.objects.create(zone=zone, hour=HOUR, eur_mwh=888)
        rows = [['2018-12-31T23:00:00Z', '99', '1', '2', '3'], ['2019-01-01T00:00:00Z', '100', '', '4', '-3'],
                ['2019-01-01T01:00:00Z', '', '', '0', ''], ['2019-01-01T02:00:00Z', '', '', '', ''],
                ['2020-01-01T00:00:00Z', '20', '21', '22', '23']]
        with TemporaryDirectory() as folder:
            path = self.write_csv(folder, rows)
            for _ in range(2):
                call_command('import_opsd', str(path), stdout=StringIO())
            rows[1][1] = '101'
            call_command('import_opsd', str(self.write_csv(folder, rows)), stdout=StringIO())
        self.assertEqual(HistoricalEnergyRecord.objects.count(), 2)
        self.assertIsNone(HistoricalEnergyRecord.objects.get(hour=HOUR).solar_mw)
        self.assertEqual(HistoricalEnergyRecord.objects.get(hour=HOUR).load_mw, 100)
        self.assertEqual(OpsdPrice.objects.get().eur_mwh, -3)
        self.assertEqual(ConsumptionRecord.objects.get().mwh, 777)
        self.assertEqual(ManualPrice.objects.get().eur_mwh, 888)

    def test_failure_after_batch_rolls_back_both_tables(self):
        rows = [[(HOUR + timedelta(hours=i)).isoformat(), '100', '1', '2', '3'] for i in range(1000)]
        rows.append([(HOUR + timedelta(hours=1000)).isoformat(), '-1', '1', '2', '3'])
        with TemporaryDirectory() as folder, self.assertRaisesMessage(CommandError, 'rolled back'):
            call_command('import_opsd', str(self.write_csv(folder, rows)), stdout=StringIO())
        self.assertFalse(HistoricalEnergyRecord.objects.exists())
        self.assertFalse(OpsdPrice.objects.exists())


class TransactionTests(TransactionTestCase):
    def test_foreign_key_violation_rolls_back_at_commit(self):
        with self.assertRaises(IntegrityError) as error:
            with transaction.atomic():
                country = Country.objects.create(code='ZZ', name='Synthetic country')
                ConsumptionRecord.objects.create(country=country, hour=HOUR, mwh=1)
                ConsumptionRecord.objects.create(country_id=999999, hour=HOUR, mwh=1)
        self.assertEqual(error.exception.__cause__.sqlstate, '23503')
        self.assertFalse(Country.objects.filter(code='ZZ').exists())
        self.assertFalse(ConsumptionRecord.objects.exists())
