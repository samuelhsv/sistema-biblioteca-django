from django.contrib import messages
from django.core.exceptions import ValidationError
from . import services
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST
from .models import Reserva


@login_required
@require_POST
def cancelar_reserva(request, reserva_id):
    membro = getattr(request.user, "membro", None)

    if membro is None:
        messages.error(
            request,
            "Seu usuário não possui cadastro de membro."
        )
        return redirect("inicio")

    reserva = get_object_or_404(
        Reserva,
        pk=reserva_id,
        membro=membro,
    )

    try:
        services.cancelar(reserva)
    except ValidationError as erro:
        messages.error(request, " ".join(erro.messages))
    else:
        messages.success(request, "Reserva cancelada com sucesso.")

    return redirect("minha_conta")