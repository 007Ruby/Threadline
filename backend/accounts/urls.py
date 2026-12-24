from django.urls import path

from accounts import api, microsoft_api

urlpatterns = [
    path("csrf/", api.CsrfView.as_view()),
    path("signup/", api.SignUpView.as_view()),
    path("login/", api.LoginView.as_view()),
    path("me/", api.CurrentUserView.as_view()),
    path("logout/", api.LogoutView.as_view()),
    path("company/domains/", api.CompanyDomainsView.as_view()),
    path("options/", microsoft_api.OptionsView.as_view()),
    path("microsoft/login/", microsoft_api.login_view),
    path("microsoft/callback/", microsoft_api.callback_view),
    path("microsoft/pending/", microsoft_api.PendingView.as_view()),
]
