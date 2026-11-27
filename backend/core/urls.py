from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('signup/', views.signup_view, name='signup'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('crop-recommender/', views.crop_recommender, name='crop_recommender'),
    path('disease-identifier/', views.disease_identifier, name='disease_identifier'),
    path('disease-history/', views.disease_history, name='disease_history'),
    path('chatbot/', views.chatbot_view, name='chatbot'),
    path('fertilizer-calculator/', views.fertilizer_calculator, name='fertilizer_calculator'),
    path('govt-schemes/', views.govt_schemes, name='govt_schemes'),
    path('mandi-rates/', views.mandi_rates, name='mandi_rates'),
]
