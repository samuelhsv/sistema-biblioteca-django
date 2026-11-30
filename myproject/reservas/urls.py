from django.urls import path

from . import views

app_name = "reservas"

urlpatterns = [
    path(
        "<int:reserva_id>/cancelar/",
        views.cancelar_reserva,
        name="cancelar",
    ),
]