from django.urls import path
from . import views

app_name = 'portal'

urlpatterns = [
    path('', views.inicio, name='inicio'),
    path('catalogo/', views.CatalogoView.as_view(), name='catalogo'),
]