from django.urls import path
from . import views
from .views import RenovarEmprestimoView

urlpatterns = [
    path('minha-conta/', views.MinhaContaView.as_view(), name='minha_conta'),
    path('reservas/<int:pk>/responder/', views.ResponderReservaView.as_view(), name='responder_reserva'),
    path('',  views.inicio, name='inicio'),
    path(
        "emprestimos/<int:pk>/renovar/",
        RenovarEmprestimoView.as_view(),
        name="renovar_emprestimo",
    ),
]