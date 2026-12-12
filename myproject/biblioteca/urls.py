from django.urls import path
from . import views

urlpatterns = [
    path('minha-conta/', views.MinhaContaView.as_view(), name='minha_conta'),
    path('reservas/<int:pk>/responder/', views.ResponderReservaView.as_view(), name='responder_reserva'),
    path('',  views.inicio, name='inicio'),
    path(
        'minha-conta/',
        views.MinhaContaView.as_view(),
        name='minha_conta',
    ),
    path(
        'emprestimos/<int:pk>/renovar/',
        views.RenovarEmprestimoView.as_view(),
        name='renovar_emprestimo',
    ),
]