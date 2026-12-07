from django.urls import path

from .views import PlanRouteView, healthz

urlpatterns = [
    path("plan-route", PlanRouteView.as_view(), name="plan-route"),
    path("healthz", healthz, name="healthz"),
]
