from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST
from django.utils import timezone

from .models import Reserva


@login_required
@require_POST
def cancelar_reserva(request, reserva_id):
    try:
        membro = request.user.membro
    except Exception:
        messages.error(
            request,
            "Seu usuário não possui cadastro de membro."
        )
        return redirect("inicio")

    with transaction.atomic():
        reserva = get_object_or_404(
            Reserva.objects.select_for_update(),
            pk=reserva_id,
            membro=membro,
        )

        if reserva.status != Reserva.Status.NA_FILA:
            messages.error(
                request,
                "Só é possível cancelar reservas que estão na fila."
            )
            return redirect("minha_conta")

        reserva.status = Reserva.Status.CANCELADA
        reserva.encerrada_em = timezone.now() 
        reserva.save(update_fields=["status", "encerrada_em"])

    messages.success(request, "Reserva cancelada com sucesso.")
    return redirect("minha_conta")