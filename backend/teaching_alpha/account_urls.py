"""Dedicated synthetic account API; no anonymous-cookie routes are included."""
from django.urls import path
from . import account_views as account
from . import views

urlpatterns = [
    path('', account.index),
    path('assets/<str:name>', account.asset),
    path('api/alpha-account/bootstrap', account.bootstrap),
    path('api/alpha-account/login', account.login),
    path('api/alpha-account/logout', account.logout),
    path('api/alpha-account/lessons', account.lesson_list),
    path('api/alpha-account/start', account.start),
    path('api/alpha-account/progress/<uuid:progress_id>/state', account.state),
    path('api/alpha-account/progress/<uuid:progress_id>/source', account.source),
    path('api/alpha-account/progress/<uuid:progress_id>/action', account.action),
    path('api/alpha-account/progress/<uuid:progress_id>/ask', account.ask),
]
handler400 = views.bad_request
handler403 = views.forbidden
handler404 = views.not_found
handler500 = views.unavailable
