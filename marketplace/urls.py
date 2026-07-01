from django.urls import path
from . import views

app_name = "marketplace"

urlpatterns = [
    path("", views.browse, name="browse"),
    path("listing/<int:pk>/", views.listing_detail, name="listing_detail"),
    path("listing/<int:pk>/subscribe/", views.subscribe, name="subscribe"),
    path("listing/<int:pk>/unsubscribe/", views.unsubscribe, name="unsubscribe"),
    path("listing/<int:pk>/review/", views.leave_review, name="leave_review"),
    path("publish/<int:strategy_pk>/", views.create_listing, name="create_listing"),
    path("my-subscriptions/", views.my_subscriptions, name="my_subscriptions"),
]
