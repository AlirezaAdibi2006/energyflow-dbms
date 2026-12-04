from django.contrib import admin
from django.contrib.auth.views import LoginView, LogoutView
from django.urls import include, path

from energy.forms import OperatorLoginForm

urlpatterns = [
    path('admin/', admin.site.urls),
    path('accounts/login/', LoginView.as_view(authentication_form=OperatorLoginForm), name='login'),
    path('accounts/logout/', LogoutView.as_view(), name='logout'),
    path('', include('energy.urls')),
]
