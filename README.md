# EnergyFlow — سامانهٔ مدیریت و تحلیل داده‌های انرژی
<img width="1366" height="1847" alt="image" src="https://github.com/user-attachments/assets/b8c09089-a818-4368-a6cf-0d2965ba321c" />

پروژهٔ دانشگاهی مبتنی بر Django و PostgreSQL با رابط فارسی و راست‌چین. نمودارها با Chart.js و JavaScript ساده رسم می‌شوند. داده‌های تاریخی آلمان و قیمت‌های بازار آلمان–لوکزامبورگ از OPSD می‌آیند و از رکوردهای دستی جدا هستند. برای نمایش و ورود تاریخ، تاریخ شمسی پشتیبانی می‌شود؛ ساعت‌ها و مرز فیلترها بر مبنای UTC هستند.

## راه‌اندازی محلی

پیش‌نیاز: Python 3.11 یا بالاتر و PostgreSQL. پروژه با PostgreSQL 16.2 آزموده شده است. دستورات زیر برای Bash هستند؛ در PowerShell برای فعال‌سازی محیط مجازی از `.venv\Scripts\Activate.ps1` و برای کپی از `Copy-Item .env.example .env` استفاده کنید.

از پوشهٔ `EnergyFlow` که `manage.py` در آن است:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

در `.env` مقدار `DJANGO_SECRET_KEY` و رمز پایگاه داده را عوض کنید. برای ساخت کلید تصادفی می‌توانید از `python -c "import secrets; print(secrets.token_urlsafe(48))"` استفاده کنید. `DJANGO_DEBUG=1` و `runserver` فقط برای آزمایش محلی‌اند.

### گزینهٔ اول: PostgreSQL با Docker Compose

```bash
docker compose up -d --wait db
```

اگر درگاه `5432` اشغال است، `POSTGRES_PORT` را در `.env` تغییر دهید. داده‌ها در volume ذخیره می‌شوند. تغییر `POSTGRES_PASSWORD` در `.env` رمز یک پایگاه دادهٔ از قبل ساخته‌شده را تغییر نمی‌دهد.

### گزینهٔ دوم: PostgreSQL نصب‌شده روی سیستم

با کاربر مدیر PostgreSQL در `psql` اجرا کنید و برای نقش `energyflow` همان رمزی را وارد کنید که در `.env` گذاشته‌اید:

```sql
CREATE ROLE energyflow LOGIN;
\password energyflow
CREATE DATABASE energyflow OWNER energyflow;
```

مقادیر `POSTGRES_HOST`، `POSTGRES_PORT`، `POSTGRES_DB` و `POSTGRES_USER` در `.env` باید مطابق سرور باشند. برای اجرای آزمون‌های Django، نقش آزمایشی محلی باید بتواند پایگاه دادهٔ تست بسازد؛ در صورت نیاز مدیر PostgreSQL می‌تواند در محیط محلی `ALTER ROLE energyflow CREATEDB;` را اجرا کند.

### ساخت جداول و اجرای برنامه

```bash
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

به <http://127.0.0.1:8000/> بروید و با حساب ساخته‌شده وارد شوید. پیش از ایمپورت هم می‌توانید ثبت دستی و تمرین‌های SQL را آزمایش کنید. همهٔ کاربران احرازهویت‌شده به رکوردهای دستی مشترک دسترسی دارند؛ این نسخه تفکیک دسترسی بر اساس مالک رکورد ندارد.

## واردکردن داده‌های رسمی OPSD

فایل CSV داخل ZIP نیست. [نسخهٔ ساعتی رسمی 2020-10-06](https://data.open-power-system-data.org/time_series/2020-10-06/time_series_60min_singleindex.csv) را دانلود کنید (حدود ۱۳۰ مگابایت). اگر آن را کنار `manage.py` ذخیره کرده‌اید:

```bash
python manage.py import_opsd time_series_60min_singleindex.csv
```

محدودهٔ پیش‌فرض سال ۲۰۱۹ میلادی در UTC است: در پایگاه خالی **۸٬۷۶۰ رکورد انرژی** و **۸٬۷۵۸ قیمت** وارد می‌شود. قیمت دو ساعت در منبع موجود نیست. اجرای دوباره رکورد تکراری نمی‌سازد و مقادیر موجود را بازنویسی نمی‌کند. برای بازهٔ دیگر از `--start` (شامل) و `--end` (غیرشامل)، با تاریخ میلادی `YYYY-MM-DD`، استفاده کنید. فیلتر پایان در رابط کاربری، برخلاف دستور ایمپورت، تمام روز انتخاب‌شده را شامل می‌شود.

## آزمون و مستندات

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

آزمون‌ها از PostgreSQL و یک پایگاه جداگانه استفاده می‌کنند و نیازی به دانلود CSV ندارند. برای بررسی دستی پس از ایمپورت، سابقه و نمودارهای سال ۲۰۱۹ را باز کنید، یک نیروگاه و رکورد تولید دستی ثبت کنید و یک تمرین تغییر داده را در آزمایشگاه SQL اجرا کنید؛ تمرین فقط جدول موقت را تغییر می‌دهد و تراکنش بازگردانده می‌شود.

- [طرح پایگاه داده و قواعد یکپارچگی](docs/database.md)، [نمودار ER (Mermaid)](docs/energyflow.mmd) و [DDL مرجع PostgreSQL](sql/schema.sql). برای نصب، `migrate` را اجرا کنید؛ فایل DDL صرفاً مرجع است.
- [بررسی و منبع داده‌ها](docs/dataset.md)؛ برای بازتولید بررسی: `python scripts/inspect_opsd.py time_series_60min_singleindex.csv`.
- [SQL تحلیل](energy/sql/analytics.sql) و [نمونه‌های آزمایشگاه SQL](energy/sql/lab.sql).
- فونت Vazirmatn و Chart.js به‌همراه مجوزهایشان در `energy/static/energy/` قرار دارند و هنگام اجرا از CDN دریافت نمی‌شوند.
