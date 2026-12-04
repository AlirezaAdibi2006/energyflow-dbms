from dataclasses import dataclass

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_safe

from .forms import (AnalyticsFilter, ConsumptionForm, DateRangeForm, GenerationForm,
                    HistoryFilter, PlantForm, PriceForm)
from .models import (ConsumptionRecord, Country, EnergySource, GenerationRecord,
                     HistoricalEnergyRecord, ManualPrice, OpsdPrice, PowerPlant)
from .services import analytics, date_queryset


@dataclass(frozen=True)
class Resource:
    label: str
    singular: str
    model: type
    form: type
    related: tuple


RESOURCES = {
    'plants': Resource('نیروگاه‌ها', 'نیروگاه', PowerPlant, PlantForm, ('country', 'source')),
    'generation': Resource('تولید دستی نیروگاه', 'رکورد تولید', GenerationRecord, GenerationForm, ('plant',)),
    'consumption': Resource('مصرف دستی', 'رکورد مصرف', ConsumptionRecord, ConsumptionForm, ('country',)),
    'prices': Resource('قیمت دستی برق', 'رکورد قیمت', ManualPrice, PriceForm, ('zone',)),
}


def resource_for(key):
    try:
        return RESOURCES[key]
    except KeyError as exc:
        raise Http404 from exc


def paginated(request, queryset):
    query = request.GET.copy()
    query.pop('page', None)
    return {'page': Paginator(queryset, 25).get_page(request.GET.get('page')), 'query': query.urlencode()}


@login_required
@require_safe
def listing(request, resource):
    spec = resource_for(resource)
    queryset = spec.model.objects.select_related(*spec.related)
    context = {}
    if resource == 'plants':
        term = request.GET.get('q', '').strip()[:120]
        country = request.GET.get('country', '')
        source = request.GET.get('source', '')
        if term:
            queryset = queryset.filter(Q(code__icontains=term) | Q(name__icontains=term))
        if country:
            queryset = queryset.filter(country__code=country)
        if source:
            queryset = queryset.filter(source__code=source)
        context.update(term=term, country=country, source=source, countries=Country.objects.all(), sources=EnergySource.objects.all())
    else:
        filters = DateRangeForm(request.GET)
        if filters.is_valid():
            queryset = date_queryset(queryset, filters.cleaned_data)
        context['filters'] = filters
    return render(request, 'energy/records.html', {**context, **paginated(request, queryset), 'resource': resource, 'spec': spec, 'title': spec.label})


@login_required
@require_safe
def detail(request, resource, pk):
    spec = resource_for(resource)
    item = get_object_or_404(spec.model.objects.select_related(*spec.related), pk=pk)
    form = spec.form(instance=item)
    readings = item.generationrecord_set.all()[:10] if resource == 'plants' else None
    add_reading = f'{reverse("create", args=["generation"])}?plant={item.pk}' if resource == 'plants' else None
    return render(request, 'energy/detail.html', {'item': item, 'fields': form, 'spec': spec, 'title': spec.singular, 'resource': resource, 'readings': readings, 'add_reading': add_reading})


@login_required
@require_http_methods(['GET', 'POST'])
def edit_record(request, resource, pk=None):
    spec = resource_for(resource)
    item = get_object_or_404(spec.model, pk=pk) if pk is not None else None
    initial = {}
    if resource == 'generation' and not item:
        plant = request.GET.get('plant', '')
        if plant.isascii() and plant.isdecimal() and len(plant) <= 18:
            initial['plant'] = int(plant)
    form = spec.form(request.POST if request.method == 'POST' else None, instance=item, initial=initial)
    if request.method == 'POST' and form.is_valid():
        try:
            with transaction.atomic():
                saved = form.save()
        except IntegrityError:
            form.add_error(None, 'ثبت انجام نشد. ممکن است همین رکورد ثبت شده باشد یا مرجع انتخاب‌شده دیگر وجود نداشته باشد.')
        else:
            messages.success(request, 'رکورد با موفقیت ذخیره شد.')
            return redirect('detail', resource=resource, pk=saved.pk)
    title = f'{"ویرایش" if item else "افزودن"} {spec.singular}'
    return render(request, 'energy/form.html', {'title': title, 'form': form, 'resource': resource})


@login_required
@require_http_methods(['GET', 'POST'])
def delete_record(request, resource, pk):
    spec = resource_for(resource)
    item = get_object_or_404(spec.model, pk=pk)
    if request.method == 'POST':
        try:
            with transaction.atomic():
                item.delete()
        except IntegrityError:
            messages.error(request, 'این رکورد هنوز در جای دیگری استفاده می‌شود. ابتدا رکوردهای وابسته را حذف کنید.')
            return redirect('detail', resource=resource, pk=pk)
        messages.success(request, 'رکورد حذف شد.')
        return redirect('records', resource=resource)
    return render(request, 'energy/delete.html', {'title': f'حذف {spec.singular}', 'item': item, 'resource': resource})


@login_required
@require_safe
def history(request, prices=False):
    filters = (DateRangeForm if prices else HistoryFilter)(request.GET)
    queryset = (OpsdPrice.objects.filter(zone__code='DE_LU').select_related('zone') if prices else
                HistoricalEnergyRecord.objects.filter(country__code='DE').select_related('country'))
    metric = ''
    if filters.is_valid():
        queryset = date_queryset(queryset, filters.cleaned_data)
        metric = filters.cleaned_data.get('metric')
        if metric:
            queryset = queryset.filter(**{f'{metric}__isnull': False})
    title = 'قیمت تاریخی برق' if prices else 'داده‌های تاریخی آلمان'
    return render(request, 'energy/history.html', {**paginated(request, queryset), 'filters': filters, 'prices': prices, 'metric': metric, 'title': title})


@login_required
@require_safe
def dashboard(request, advanced=False):
    params = request.GET if request.GET else {'bucket': 'month'}
    filters = AnalyticsFilter(params)
    summary = analytics(filters.cleaned_data)[0] if filters.is_valid() else None
    title = 'تحلیل داده‌ها' if advanced else 'نمای کلی'
    return render(request, 'energy/dashboard.html', {'title': title, 'summary': summary, 'filters': filters, 'advanced': advanced, 'chart_query': request.GET.urlencode()})


@login_required
@require_safe
def chart_data(request):
    filters = AnalyticsFilter(request.GET)
    if not filters.is_valid():
        return JsonResponse({'errors': filters.errors.get_json_data()}, status=400)
    summary, series = analytics(filters.cleaned_data)
    return JsonResponse({'bucket': filters.cleaned_data.get('bucket') or 'month', 'series': series})


@login_required
@require_safe
def database_info(request):
    return render(request, 'energy/database.html', {'title': 'معماری پایگاه داده'})


def csrf_failure(request, reason=''):
    return render(request, 'energy/csrf.html', {'title': 'درخواست تأیید نشد'}, status=403)
