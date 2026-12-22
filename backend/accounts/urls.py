from django.urls import path

from accounts import api

urlpatterns = [
    path("csrf/", api.CsrfView.as_view()),
    path("signup/", api.SignUpView.as_view()),
    path("login/", api.LoginView.as_view()),
    path("me/", api.CurrentUserView.as_view()),
    path("logout/", api.LogoutView.as_view()),
    path("company/domains/", api.CompanyDomainsView.as_view()),
]
