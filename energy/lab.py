import re
from dataclasses import dataclass
from functools import lru_cache

from django.contrib.auth.decorators import login_required
from django.db import connection, transaction
from django.http import Http404
from django.shortcuts import render
from django.views.decorators.http import require_http_methods

from .services import SQL_DIRECTORY


@dataclass(frozen=True)
class Lesson:
    title: str
    concept: str
    use: str
    writes: bool = False


LESSONS = {
    'load_peaks': Lesson('اوج مصرف برق', 'فیلتر WHERE، مرتب‌سازی و زیرپرس‌وجوی تک‌مقداری', 'ساعت‌هایی را پیدا کنید که بار آلمان دست‌کم ۷۰٬۰۰۰ مگاوات بوده است.'),
    'negative_prices': Lesson('قیمت‌های منفی', 'INNER JOIN، شرط و ترتیب صعودی', 'ارزان‌ترین ساعت‌های دارای قیمت منفی در بازار آلمان–لوکزامبورگ را بررسی کنید.'),
    'daily_solar': Lesson('تولید خورشیدی روزانه', 'بازهٔ نیمه‌باز، تاریخ UTC، GROUP BY و SUM', 'تولید روزانهٔ خورشیدی را در ژوئن ۲۰۱۹ مقایسه کنید.'),
    'high_wind_months': Lesson('ماه‌های پرباد', 'GROUP BY و HAVING برای فیلتر گروه‌ها', 'ماه‌هایی را ببینید که تولید بادی خشکی دست‌کم ۵ تراوات‌ساعت بوده است.'),
    'plant_directory': Lesson('فهرست نیروگاه‌ها', 'دو INNER JOIN بر کلیدهای خارجی', 'کشور، منبع انرژی و ظرفیت هر نیروگاه ثبت‌شده را در یک خروجی ببینید.'),
    'source_inventory': Lesson('ظرفیت به تفکیک منبع', 'LEFT JOIN، شمارش، جمع و COALESCE', 'همهٔ منابع، حتی منابع بدون نیروگاه، در گزارش ظرفیت ظاهر می‌شوند.'),
    'plant_readings': Lesson('قرائت‌های دستی نیروگاه', 'پیوند چهار جدول بدون تکرار ویژگی‌های مرجع', 'آخرین قرائت‌های تولید دستی را همراه کشور و سوخت پیدا کنید.'),
    'idle_plants': Lesson('نیروگاه‌های بدون قرائت', 'زیرپرس‌وجوی هم‌بسته با NOT EXISTS', 'نیروگاه‌هایی را شناسایی کنید که هنوز دادهٔ تولید دستی ندارند.'),
    'price_summary': Lesson('خلاصهٔ قیمت بازار', 'توابع تجمیعی MIN، MAX، AVG و COUNT', 'دامنهٔ قیمت و تعداد ساعات مشاهده‌شده را برای منطقهٔ بازار بسنجید.'),
    'price_gaps': Lesson('ساعت‌های فاقد قیمت', 'CTE، generate_series و LEFT JOIN', 'ساعت‌های بدون قیمت در سال ۲۰۱۹ را بدون صفرگذاری پیدا کنید؛ خروجی حداکثر ۳۰ ردیف است.'),
    'monthly_change': Lesson('تغییر مصرف ماهانه', 'CTE برای تجمیع و تابع پنجره‌ای LAG', 'اختلاف مصرف هر ماه با ماه موجود قبلی را محاسبه کنید.'),
    'renewable_share': Lesson('سهم خورشید و باد خشکی', 'فیلتر پوشش مشترک، نسبت مجموع‌ها و NULLIF', 'درصد بار سالانهٔ پوشش‌داده‌شده از این دو منبع را با ساعات قابل مقایسه بسنجید.'),
    'update_capacity': Lesson('اصلاح ظرفیت', 'UPDATE، RETURNING و بازگردانی تراکنش', 'اصلاح ظرفیت را روی نیروگاه ساختگی در جدول موقت تمرین کنید.', True),
    'delete_fixture': Lesson('حذف رکورد آزمایشی', 'DELETE با شرط، RETURNING و بازگردانی تراکنش', 'حذف یک نیروگاه ساختگی را بدون دست‌زدن به داده‌های واقعی تمرین کنید.', True),
}


@lru_cache(maxsize=1)
def statements():
    text = (SQL_DIRECTORY / 'lab.sql').read_text(encoding='utf-8')
    parts = re.split(r'^-- lab: ([a-z_]+)\s*$', text, flags=re.MULTILINE)
    return {key: sql.strip() for key, sql in zip(parts[1::2], parts[2::2])}


def run_lesson(key):
    lesson = LESSONS[key]
    sql = statements()
    with transaction.atomic(), connection.cursor() as cursor:
        if lesson.writes:
            cursor.execute(sql['setup'])
        cursor.execute(sql[key])
        output = ([column.name for column in cursor.description], cursor.fetchall())
        if lesson.writes:
            transaction.set_rollback(True)
        return output


@login_required
@require_http_methods(['GET', 'POST'])
def sql_lab(request):
    key = request.GET.get('lesson', 'load_peaks')
    if key not in LESSONS:
        raise Http404
    lesson = LESSONS[key]
    result = run_lesson(key) if not lesson.writes or request.method == 'POST' else None
    return render(request, 'energy/lab.html', {
        'title': 'آزمایشگاه SQL', 'lessons': LESSONS, 'key': key, 'lesson': lesson,
        'sql': statements()[key], 'result': result,
    })
