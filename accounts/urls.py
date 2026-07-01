from django.urls import path
from . import views

app_name = "accounts"

urlpatterns = [
    path("login/", views.AlgoLoginView.as_view(), name="login"),
    path("logout/", views.AlgoLogoutView.as_view(), name="logout"),
    path("register/", views.register, name="register"),
    path("profile/<str:username>/", views.profile, name="profile"),
    path("profile/edit/", views.edit_profile, name="edit_profile"),
    path("settings/notifications/", views.notification_settings, name="notification_settings"),
]
