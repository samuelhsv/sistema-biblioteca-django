from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from biblioteca.models import Emprestimo, Livro, Membro
from reservas.models import Reserva
from reservas.services import enviar_aviso_reserva, reenviar_avisos_pendentes


class FluxoReservaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.livro = Livro.objects.create(titulo="Livro", qtd_total=1, qtd_disponivel=1)
        cls.usuario = get_user_model().objects.create_user(username="leitora")
        cls.membro = Membro.objects.create(
            nome_completo="Leitora", tipo_membro="ADMIN",
            email="leitora@example.com", usuario=cls.usuario,
        )
        cls.proximo = Membro.objects.create(
            nome_completo="Próximo", tipo_membro="ADMIN", email="proximo@example.com",
        )

    def test_resposta_da_conta_libera_vaga_e_notifica_proximo(self):
        ativa = Reserva.objects.create(
            membro=self.membro, livro=self.livro,
            status=Reserva.Status.AGUARDANDO_RETIRADA,
            expira_em=timezone.now() + timedelta(hours=1),
        )
        fila = Reserva.objects.create(membro=self.proximo, livro=self.livro)
        self.client.force_login(self.usuario)
        url = reverse("responder_reserva", args=[ativa.pk])
        self.assertContains(self.client.get(reverse("minha_conta")), "Confirmar retirada")
        self.assertRedirects(self.client.post(url, {"decisao": "aceitar"}), reverse("minha_conta"))
        ativa.refresh_from_db()
        self.assertIsNotNone(ativa.aceita_em)
        self.assertEqual(self.client.post(reverse("responder_reserva", args=[fila.pk]), {"decisao": "recusar"}).status_code, 404)
        with self.captureOnCommitCallbacks(execute=True):
            resposta = self.client.post(url, {"decisao": "recusar"})
        self.assertEqual(resposta.status_code, 302)
        fila.refresh_from_db()
        self.assertEqual(fila.status, Reserva.Status.AGUARDANDO_RETIRADA)
        self.assertIsNotNone(fila.notificada_em)
        self.assertEqual(mail.outbox[0].to, [self.proximo.email])
        self.assertFalse(enviar_aviso_reserva(fila.pk))
        self.assertEqual(len(mail.outbox), 1)

    def test_devolucao_promove_primeira_reserva(self):
        emprestimo = Emprestimo.objects.create(livro=self.livro, membro=self.membro)
        fila = Reserva.objects.create(livro=self.livro, membro=self.proximo)
        with self.captureOnCommitCallbacks(execute=True):
            emprestimo.status = "DEVOLVIDO"
            emprestimo.save()
        fila.refresh_from_db()
        self.assertEqual(fila.status, Reserva.Status.AGUARDANDO_RETIRADA)
        self.assertIsNotNone(fila.notificada_em)

    def test_aviso_falho_e_retentado_pela_rotina(self):
        ativa = Reserva.objects.create(
            membro=self.membro, livro=self.livro,
            status=Reserva.Status.AGUARDANDO_RETIRADA,
            expira_em=timezone.now() + timedelta(hours=1),
        )
        with patch("biblioteca.utils.send_mail", side_effect=OSError("SMTP indisponível")):
            with self.assertLogs("reservas.services", level="ERROR"):
                self.assertFalse(enviar_aviso_reserva(ativa.pk))
        ativa.refresh_from_db()
        self.assertIsNone(ativa.notificada_em)
        self.assertEqual(reenviar_avisos_pendentes(), 1)
        self.assertEqual(reenviar_avisos_pendentes(), 0)
