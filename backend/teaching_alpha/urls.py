"""Routes exclusive to the opt-in teaching alpha process."""

from django.urls import path

from . import views


urlpatterns = [
    path('', views.index),
    path('assets/<str:name>', views.asset),
    path('api/alpha/bootstrap', views.bootstrap),
    path('api/alpha/lessons', views.lesson_list),
    path('api/alpha/start', views.start),
    path('api/alpha/navigate', views.navigate),
    path('api/alpha/action', views.action),
    path('api/alpha/ask', views.ask),
    path('api/alpha/state', views.state),
    path('api/alpha/source', views.source),
    path('api/alpha/reset', views.reset),
]

handler400 = views.bad_request
handler403 = views.forbidden
handler404 = views.not_found
handler500 = views.unavailable
