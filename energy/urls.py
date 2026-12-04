from django.urls import path
from . import views
from .lab import sql_lab

urlpatterns = [
    path('', views.dashboard, name='overview'),
    path('analytics/', views.dashboard, {'advanced': True}, name='analytics'),
    path('api/charts/', views.chart_data, name='chart-data'),
    path('history/', views.history, name='history'),
    path('history/prices/', views.history, {'prices': True}, name='opsd-prices'),
    path('database/', views.database_info, name='database'),
    path('database/sql-lab/', sql_lab, name='sql-lab'),
    path('records/<slug:resource>/', views.listing, name='records'),
    path('records/<slug:resource>/new/', views.edit_record, name='create'),
    path('records/<slug:resource>/<int:pk>/', views.detail, name='detail'),
    path('records/<slug:resource>/<int:pk>/edit/', views.edit_record, name='edit'),
    path('records/<slug:resource>/<int:pk>/delete/', views.delete_record, name='delete'),
]
