from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from io import StringIO
from unittest.mock import patch
from django.test import TestCase
from django.utils import timezone
from biblioteca.models import Categoria, Livro, Membro, Curso
from reservas.models import Reserva
from django.contrib.auth import get_user_model
from django.urls import reverse
from . import services

from django.db import close_old_connections, connection
from django.test import TestCase, TransactionTestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from django.urls import reverse
from django.core.management import call_command
from django.core import mail
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError

from biblioteca.models import Categoria, Livro, Membro, Curso, Emprestimo
from reservas.models import Reserva
from reservas.services import expirar_reservas_vencidas, promover_fila


class ReservaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        """Cria dados usados somente no banco temporário dos testes."""
        cls.categoria = Categoria.objects.create(nome="Literatura")

        cls.livro = Livro.objects.create(
            titulo="Livro para testar reservas",
            categoria=cls.categoria,
            qtd_total=3,
            qtd_disponivel=3,
        )

        cls.outro_livro = Livro.objects.create(
            titulo="Outro livro",
            categoria=cls.categoria,
            qtd_total=2,
            qtd_disponivel=2,
        )

        cls.membros = [
            Membro.objects.create(
                nome_completo=f"Pessoa Teste {numero}",
                tipo_membro="ADMIN",
                email=f"pessoa{numero}@example.com",
            )
            for numero in range(1, 5)
        ]

    def criar_reserva(self, membro=None, livro=None, **campos):
        """Facilita criar reservas com diferentes situações."""
        return Reserva.objects.create(
            membro=membro or self.membros[0],
            livro=livro or self.livro,
            **campos,
        )

    def test_nova_reserva_entra_na_fila(self):
        reserva = self.criar_reserva()

        self.assertEqual(reserva.status, Reserva.Status.NA_FILA)
        self.assertIsNotNone(reserva.criada_em)

    def test_promocao_envia_email_com_prazo_e_link_de_resposta(self):
        reserva = self.criar_reserva()

        with self.captureOnCommitCallbacks(execute=True):
            promovidas = promover_fila(self.livro)

        self.assertEqual(promovidas, [reserva])
        self.assertEqual(len(mail.outbox), 1)
        mensagem = mail.outbox[0]
        self.assertEqual(mensagem.to, [reserva.membro.email])
        self.assertIn("Seu livro está disponível", mensagem.subject)
        self.assertIn("IFMG — Campus Ibirité", mensagem.body)
        self.assertIn("das 9h às 18h", mensagem.body)
        self.assertEqual(mensagem.body.count(f"/reservas/{reserva.token}/responder/"), 1)
        reserva.refresh_from_db()
        self.assertTrue(reserva.avisada_por_email)

    def test_promocao_sem_email_nao_interrompe_fluxo(self):
        membro = Membro.objects.create(
            nome_completo="Pessoa sem email", tipo_membro="ADMIN", email=None
        )
        reserva = self.criar_reserva(membro=membro)

        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(promover_fila(self.livro), [reserva])
        self.assertEqual(mail.outbox, [])
        reserva.refresh_from_db()
        self.assertFalse(reserva.avisada_por_email)

    def test_get_responder_nao_altera_reserva(self):
        reserva = self.criar_reserva(status=Reserva.Status.AGUARDANDO_RETIRADA)
        reserva.expira_em = timezone.now() + timedelta(hours=24)
        reserva.save(update_fields=["expira_em"])

        resposta = self.client.get(reverse("reservas:responder", args=[reserva.token]))

        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, "Aceitar")
        self.assertContains(resposta, "Recusar")
        reserva.refresh_from_db()
        self.assertIsNone(reserva.aceita_em)
        self.assertEqual(reserva.status, Reserva.Status.AGUARDANDO_RETIRADA)

    def test_post_aceitar_grava_data_de_aceite(self):
        reserva = self.criar_reserva(
            status=Reserva.Status.AGUARDANDO_RETIRADA,
            expira_em=timezone.now() + timedelta(hours=24),
        )

        resposta = self.client.post(
            reverse("reservas:responder", args=[reserva.token]),
            {"escolha": "aceitar"},
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, "Reserva confirmada!")
        reserva.refresh_from_db()
        self.assertIsNotNone(reserva.aceita_em)
        self.assertEqual(reserva.status, Reserva.Status.AGUARDANDO_RETIRADA)

    def test_post_recusar_promove_proxima_reserva_e_envia_email(self):
        reserva = self.criar_reserva(
            status=Reserva.Status.AGUARDANDO_RETIRADA,
            expira_em=timezone.now() + timedelta(hours=24),
        )
        proxima = self.criar_reserva(membro=self.membros[1])

        with self.captureOnCommitCallbacks(execute=True):
            resposta = self.client.post(
                reverse("reservas:responder", args=[reserva.token]),
                {"escolha": "recusar"},
            )

        self.assertEqual(resposta.status_code, 200)
        reserva.refresh_from_db()
        proxima.refresh_from_db()
        self.assertEqual(reserva.status, Reserva.Status.CANCELADA)
        self.assertIsNotNone(reserva.encerrada_em)
        self.assertEqual(proxima.status, Reserva.Status.AGUARDANDO_RETIRADA)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [proxima.membro.email])

    def test_reserva_vencida_nao_pode_ser_respondida_antes_da_rotina(self):
        reserva = self.criar_reserva(
            status=Reserva.Status.AGUARDANDO_RETIRADA,
            expira_em=timezone.now() - timedelta(seconds=1),
        )
        url = reverse("reservas:responder", args=[reserva.token])
        self.assertTemplateUsed(self.client.get(url), "reservas/link_invalido.html")
        for escolha in ("aceitar", "recusar"):
            resposta = self.client.post(url, {"escolha": escolha})
            self.assertTemplateUsed(resposta, "reservas/link_invalido.html")
        reserva.refresh_from_db()
        self.assertIsNone(reserva.aceita_em)
        self.assertEqual(reserva.status, Reserva.Status.AGUARDANDO_RETIRADA)

    def test_falha_de_smtp_preserva_promocao_e_permite_reenvio(self):
        reserva = self.criar_reserva()
        with patch("reservas.services.enviar_email", side_effect=OSError("SMTP indisponível")):
            with self.assertLogs("reservas.services", level="ERROR"):
                with self.captureOnCommitCallbacks(execute=True):
                    promover_fila(self.livro)
        reserva.refresh_from_db()
        self.assertEqual(reserva.status, Reserva.Status.AGUARDANDO_RETIRADA)
        self.assertFalse(reserva.avisada_por_email)
        self.assertIsNone(reserva.notificada_em)
        self.assertEqual(services.reenviar_avisos_pendentes(), 1)
        self.assertEqual(services.reenviar_avisos_pendentes(), 0)
        reserva.refresh_from_db()
        self.assertTrue(reserva.avisada_por_email)
        self.assertEqual(mail.outbox[0].to, [reserva.membro.email])

    def test_token_invalido_mostra_pagina_amigavel(self):
        resposta = self.client.get(
            reverse("reservas:responder", args=["00000000-0000-0000-0000-000000000000"])
        )

        self.assertEqual(resposta.status_code, 404)
        self.assertContains(resposta, "Este link não é mais válido", status_code=404)

        resposta_malformada = self.client.get("/reservas/token-invalido/responder/")
        self.assertEqual(resposta_malformada.status_code, 404)
        self.assertContains(
            resposta_malformada, "Este link não é mais válido", status_code=404
        )

    def test_reserva_que_nao_aguarda_mostra_link_invalido(self):
        reserva = self.criar_reserva(status=Reserva.Status.CANCELADA)

        resposta = self.client.get(reverse("reservas:responder", args=[reserva.token]))

        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, "Este link não é mais válido")

    def test_expira_apenas_reservas_aguardando_com_prazo_atingido(self):
        agora = timezone.now()
        aguardando = Reserva.Status.AGUARDANDO_RETIRADA
        primeira = self.criar_reserva(status=aguardando, expira_em=agora)
        segunda = self.criar_reserva(
            membro=self.membros[1],
            status=aguardando,
            expira_em=agora - timedelta(seconds=1),
        )
        preservadas = [
            self.criar_reserva(status=aguardando, expira_em=agora + timedelta(seconds=1)),
            self.criar_reserva(status=aguardando),
            self.criar_reserva(
                livro=self.outro_livro, status=Reserva.Status.NA_FILA, expira_em=agora
            ),
        ]
        estados = [reserva.status for reserva in preservadas]

        with patch("reservas.services.now", return_value=agora):
            self.assertEqual(expirar_reservas_vencidas(), (2, {self.livro.pk}))
            self.assertEqual(expirar_reservas_vencidas(), (0, set()))

        for reserva in (primeira, segunda):
            reserva.refresh_from_db()
            self.assertEqual(reserva.status, Reserva.Status.EXPIRADA)
            self.assertEqual(reserva.encerrada_em, agora)
            self.assertEqual(reserva.history.first().status, Reserva.Status.EXPIRADA)

        for reserva, estado in zip(preservadas, estados):
            reserva.refresh_from_db()
            self.assertEqual(reserva.status, estado)
            self.assertIsNone(reserva.encerrada_em)

    def test_expiracao_promove_a_fila_sem_ultrapassar_o_estoque(self):
        agora = timezone.now()
        aguardando = Reserva.Status.AGUARDANDO_RETIRADA
        for membro in self.membros[:2]:
            self.criar_reserva(
                membro=membro, status=aguardando, expira_em=agora
            )
        no_prazo = self.criar_reserva(
            membro=self.membros[2], status=aguardando,
            expira_em=agora + timedelta(hours=1),
        )
        sem_prazo = self.criar_reserva(membro=self.membros[3], status=aguardando)
        fila = [self.criar_reserva(membro=membro) for membro in self.membros[:2]]
        Reserva.objects.filter(pk__in=[r.pk for r in fila]).update(criada_em=agora)
        outro = self.criar_reserva(livro=self.outro_livro)

        with patch("reservas.services.now", return_value=agora):
            self.assertEqual(expirar_reservas_vencidas(), (2, {self.livro.pk}))
            self.assertEqual(expirar_reservas_vencidas(), (0, set()))

        primeira, segunda = fila
        primeira.refresh_from_db()
        self.assertEqual(primeira.status, aguardando)
        self.assertEqual(primeira.expira_em, agora + timedelta(hours=24))
        self.assertEqual(primeira.history.first().status, aguardando)
        for reserva in (segunda, outro):
            reserva.refresh_from_db()
            self.assertEqual(reserva.status, Reserva.Status.NA_FILA)
        for reserva in (no_prazo, sem_prazo):
            reserva.refresh_from_db()
            self.assertEqual(reserva.status, aguardando)

        self.livro.refresh_from_db()
        self.assertEqual(self.livro.qtd_disponivel, 3)
        self.assertEqual(self.livro.qtd_livre_para_reserva, 0)

    def test_inicio_e_catalogo_nao_alteram_reservas(self):
        for rota in ("portal:inicio", "portal:catalogo"):
            with self.subTest(rota=rota):
                reserva = self.criar_reserva(
                    status=Reserva.Status.AGUARDANDO_RETIRADA,
                    expira_em=timezone.now() - timedelta(hours=1),
                )

                self.assertEqual(self.client.get(reverse(rota)).status_code, 200)

                reserva.refresh_from_db()
                self.assertEqual(reserva.status, Reserva.Status.AGUARDANDO_RETIRADA)

    def test_lista_e_acao_do_admin_processam_vencidas(self):
        admin = get_user_model().objects.create_superuser(
            username="admin-reservas", password="senha-de-teste",
        )
        self.client.force_login(admin)
        url = reverse("admin:reservas_reserva_changelist")
        vencida = {
            "status": Reserva.Status.AGUARDANDO_RETIRADA,
            "expira_em": timezone.now() - timedelta(hours=1),
        }
        pela_lista = self.criar_reserva(**vencida)
        self.assertEqual(self.client.get(url).status_code, 200)
        pela_lista.refresh_from_db()
        self.assertEqual(pela_lista.status, Reserva.Status.EXPIRADA)

        pela_acao = self.criar_reserva(**vencida)
        resposta = self.client.post(url, {
            "action": "processar_reservas_vencidas",
            "_selected_action": pela_lista.pk,
        }, follow=True)

        self.assertContains(resposta, "Reservas expiradas: 1.")
        pela_acao.refresh_from_db()
        self.assertEqual(pela_acao.status, Reserva.Status.EXPIRADA)

    def test_rotinas_diarias_atualiza_emprestimos_e_reservas(self):
        emprestimo = Emprestimo.objects.create(
            membro=self.membros[0], livro=self.outro_livro,
        )
        Emprestimo.objects.filter(pk=emprestimo.pk).update(
            data_prevista_devolucao=timezone.localdate() - timedelta(days=1),
        )
        reserva = self.criar_reserva(
            status=Reserva.Status.AGUARDANDO_RETIRADA,
            expira_em=timezone.now() - timedelta(hours=1),
        )
        saida = StringIO()

        call_command("rotinas_diarias", stdout=saida)

        emprestimo.refresh_from_db()
        reserva.refresh_from_db()
        self.assertEqual(emprestimo.status, "ATRASADO")
        self.assertEqual(reserva.status, Reserva.Status.EXPIRADA)
        self.assertIn("Reservas expiradas: 1.", saida.getvalue())

    def test_tokens_sao_diferentes(self):
        primeira = self.criar_reserva(membro=self.membros[0])
        segunda = self.criar_reserva(membro=self.membros[1])

        self.assertIsNotNone(primeira.token)
        self.assertNotEqual(primeira.token, segunda.token)

    def test_tres_reservas_ocupam_posicoes_consecutivas(self):
        reservas = [
            self.criar_reserva(membro=membro)
            for membro in self.membros[:3]
        ]

        self.assertEqual(
            [reserva.posicao_na_fila() for reserva in reservas],
            [1, 2, 3],
        )

    def test_reserva_de_outro_livro_nao_altera_posicao(self):
        self.criar_reserva(livro=self.outro_livro)
        reserva = self.criar_reserva()

        self.assertEqual(reserva.posicao_na_fila(), 1)

    def test_reserva_cancelada_nao_ocupa_posicao(self):
        primeira = self.criar_reserva(membro=self.membros[0])
        segunda = self.criar_reserva(membro=self.membros[1])

        primeira.status = Reserva.Status.CANCELADA
        primeira.save(update_fields=["status"])

        self.assertEqual(segunda.posicao_na_fila(), 1)

    def test_reserva_aguardando_retirada_nao_ocupa_fila(self):
        self.criar_reserva(
            membro=self.membros[0],
            status=Reserva.Status.AGUARDANDO_RETIRADA,
        )
        reserva = self.criar_reserva(membro=self.membros[1])

        self.assertEqual(reserva.posicao_na_fila(), 1)

    def test_empate_na_data_e_desempatado_pelo_id(self):
        primeira = self.criar_reserva(membro=self.membros[0])
        segunda = self.criar_reserva(membro=self.membros[1])

        # Simula duas reservas com exatamente a mesma data.
        instante = timezone.now()
        Reserva.objects.filter(
            pk__in=[primeira.pk, segunda.pk]
        ).update(criada_em=instante)

        primeira.refresh_from_db()
        segunda.refresh_from_db()

        self.assertEqual(primeira.posicao_na_fila(), 1)
        self.assertEqual(segunda.posicao_na_fila(), 2)

    def test_reserva_fora_da_fila_nao_tem_posicao(self):
        for status in (
            Reserva.Status.AGUARDANDO_RETIRADA,
            Reserva.Status.CONCLUIDA,
            Reserva.Status.EXPIRADA,
            Reserva.Status.CANCELADA,
        ):
            with self.subTest(status=status):
                reserva = self.criar_reserva(status=status)
                self.assertIsNone(reserva.posicao_na_fila())

    def test_reserva_nao_salva_nao_tem_posicao(self):
        reserva = Reserva(
            membro=self.membros[0],
            livro=self.livro,
        )

        self.assertIsNone(reserva.posicao_na_fila())

    def test_aguardando_retirada_com_prazo_passado_esta_vencida(self):
        reserva = self.criar_reserva(
            status=Reserva.Status.AGUARDANDO_RETIRADA,
            expira_em=timezone.now() - timedelta(minutes=1),
        )

        self.assertTrue(reserva.esta_vencida())

    def test_aguardando_retirada_com_prazo_futuro_nao_esta_vencida(self):
        reserva = self.criar_reserva(
            status=Reserva.Status.AGUARDANDO_RETIRADA,
            expira_em=timezone.now() + timedelta(hours=1),
        )

        self.assertFalse(reserva.esta_vencida())

    def test_reserva_sem_prazo_nao_esta_vencida(self):
        reserva = self.criar_reserva(
            status=Reserva.Status.AGUARDANDO_RETIRADA,
        )

        self.assertFalse(reserva.esta_vencida())

    def test_reserva_vence_no_instante_do_prazo(self):
        instante = timezone.now()
        reserva = self.criar_reserva(
            status=Reserva.Status.AGUARDANDO_RETIRADA,
            expira_em=instante,
        )

        with patch("reservas.models.timezone.now", return_value=instante):
            self.assertTrue(reserva.esta_vencida())

    def test_outros_status_nao_sao_considerados_vencidos(self):
        for status in (
            Reserva.Status.NA_FILA,
            Reserva.Status.CONCLUIDA,
            Reserva.Status.EXPIRADA,
            Reserva.Status.CANCELADA,
        ):
            with self.subTest(status=status):
                reserva = self.criar_reserva(
                    status=status,
                    expira_em=timezone.now() - timedelta(days=1),
                )
                self.assertFalse(reserva.esta_vencida())

    def test_consultar_vencimento_nao_altera_status(self):
        reserva = self.criar_reserva(
            status=Reserva.Status.AGUARDANDO_RETIRADA,
            expira_em=timezone.now() - timedelta(hours=1),
        )

        reserva.esta_vencida()
        reserva.refresh_from_db()

        self.assertEqual(
            reserva.status,
            Reserva.Status.AGUARDANDO_RETIRADA,
        )


class QuantidadeLivreParaReservaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.categoria = Categoria.objects.create(nome="Ciências")

        cls.livro = Livro.objects.create(
            titulo="Livro com três exemplares",
            categoria=cls.categoria,
            qtd_total=3,
            qtd_disponivel=3,
        )

        cls.outro_livro = Livro.objects.create(
            titulo="Livro independente",
            categoria=cls.categoria,
            qtd_total=2,
            qtd_disponivel=2,
        )

        cls.membros = [
            Membro.objects.create(
                nome_completo=f"Integrante Teste {numero}",
                tipo_membro="ADMIN",
                email=f"integrante{numero}@example.com",
            )
            for numero in range(1, 5)
        ]

    def criar_reserva(self, membro, status, livro=None):
        return Reserva.objects.create(
            membro=membro,
            livro=livro or self.livro,
            status=status,
        )

    def test_sem_reservas_todos_exemplares_estao_livres(self):
        self.assertEqual(self.livro.qtd_livre_para_reserva, 3)

    def test_uma_reserva_aguardando_segura_um_exemplar(self):
        self.criar_reserva(
            self.membros[0],
            Reserva.Status.AGUARDANDO_RETIRADA,
        )

        self.assertEqual(self.livro.qtd_livre_para_reserva, 2)

    def test_duas_reservas_aguardando_seguram_dois_exemplares(self):
        for membro in self.membros[:2]:
            self.criar_reserva(
                membro,
                Reserva.Status.AGUARDANDO_RETIRADA,
            )

        self.assertEqual(self.livro.qtd_livre_para_reserva, 1)

    def test_outros_status_nao_seguram_exemplares(self):
        for membro, status in zip(
            self.membros,
            (
                Reserva.Status.NA_FILA,
                Reserva.Status.CONCLUIDA,
                Reserva.Status.EXPIRADA,
                Reserva.Status.CANCELADA,
            ),
        ):
            self.criar_reserva(membro, status)

        self.assertEqual(self.livro.qtd_livre_para_reserva, 3)

    def test_reserva_de_outro_livro_nao_reduz_quantidade(self):
        self.criar_reserva(
            self.membros[0],
            Reserva.Status.AGUARDANDO_RETIRADA,
            livro=self.outro_livro,
        )

        self.assertEqual(self.livro.qtd_livre_para_reserva, 3)

    def test_quantidade_livre_nunca_fica_negativa(self):
        self.livro.qtd_disponivel = 1
        self.livro.save(update_fields=["qtd_disponivel"])

        for membro in self.membros[:2]:
            self.criar_reserva(
                membro,
                Reserva.Status.AGUARDANDO_RETIRADA,
            )

        self.assertEqual(self.livro.qtd_livre_para_reserva, 0)

    def test_consulta_nao_modifica_estoque_fisico(self):
        self.criar_reserva(
            self.membros[0],
            Reserva.Status.AGUARDANDO_RETIRADA,
        )

        self.assertEqual(self.livro.qtd_livre_para_reserva, 2)

        self.livro.refresh_from_db()
        self.assertEqual(self.livro.qtd_disponivel, 3)
        self.assertTrue(self.livro.disponivel)

class CancelarReservaViewTests(TestCase):
    def setUp(self):
        self.curso = Curso.objects.create(nome="Curso de teste")

        self.usuario = get_user_model().objects.create_user(
            username="usuario_teste",
            password="senha123",
        )

        self.membro = Membro.objects.create(
            usuario=self.usuario,
            nome_completo="Usuário Teste",
            tipo_membro="ALUNO",
            email="usuario@example.com",
            ra="12345",
            curso=self.curso,
            periodo=1,
        )

        self.categoria = Categoria.objects.create(nome="Categoria de teste")
        self.livro = Livro.objects.create(
            titulo="Livro de teste",
            categoria=self.categoria,
            qtd_total=5,
            qtd_disponivel=5,
        )

        self.reserva = Reserva.objects.create(
            membro=self.membro,
            livro=self.livro,
        )

    def test_usuario_pode_cancelar_propria_reserva_na_fila(self):
        self.client.force_login(self.usuario)

        resposta = self.client.post(
            reverse("reservas:cancelar", args=[self.reserva.pk])
        )

        self.reserva.refresh_from_db()

        self.assertEqual(self.reserva.status, Reserva.Status.CANCELADA)
        self.assertEqual(resposta.status_code, 302)

    def test_usuario_nao_pode_cancelar_reserva_de_outra_pessoa(self):
        outro_membro = Membro.objects.create(
            nome_completo="Outro Usuário",
            tipo_membro="ALUNO",
            email="outro@example.com",
            ra="67890",
            curso=self.curso,
            periodo=2,
        )

        self.reserva.membro = outro_membro
        self.reserva.save()

        self.client.force_login(self.usuario)

        resposta = self.client.post(
            reverse("reservas:cancelar", args=[self.reserva.pk])
        )

        self.reserva.refresh_from_db()

        self.assertEqual(resposta.status_code, 404)
        self.assertEqual(self.reserva.status, Reserva.Status.NA_FILA)

    def test_cancelar_reserva_aguardando_promove_proxima_da_fila(self):
        self.reserva.status = Reserva.Status.AGUARDANDO_RETIRADA
        self.reserva.save()

        outro_membro = Membro.objects.create(
            nome_completo="Próximo Usuário",
            tipo_membro="ALUNO",
            email="proximo@example.com",
            ra="67890",
            curso=self.curso,
            periodo=2,
        )

        proxima_reserva = Reserva.objects.create(
            membro=outro_membro,
            livro=self.livro,
        )

        self.client.force_login(self.usuario)

        with self.captureOnCommitCallbacks(execute=True):
            resposta = self.client.post(
                reverse("reservas:cancelar", args=[self.reserva.pk])
            )

        self.reserva.refresh_from_db()
        proxima_reserva.refresh_from_db()

        self.assertEqual(resposta.status_code, 302)
        self.assertEqual(self.reserva.status, Reserva.Status.CANCELADA)
        self.assertEqual(
            proxima_reserva.status,
            Reserva.Status.AGUARDANDO_RETIRADA,
        )
        self.assertTrue(proxima_reserva.avisada_por_email)
        self.assertIsNotNone(proxima_reserva.notificada_em)
        self.assertEqual(mail.outbox[0].to, [outro_membro.email])
        self.assertIsNotNone(proxima_reserva.expira_em)

class ReservaBaseTest(TestCase):
    def setUp(self):

        curso = Curso.objects.create(nome="Ciência da Computação")
        self.livro = Livro.objects.create(titulo="Código Limpo", qtd_total=1, qtd_disponivel=1)
        User = get_user_model()
        self.user1 = User.objects.create_user("RA0001", password="x")
        self.m1 = Membro.objects.create(nome_completo="Aluno Um", tipo_membro="ALUNO",
                                        ra="RA0001", curso=curso, periodo=1, usuario=self.user1)
        self.m2 = Membro.objects.create(nome_completo="Aluno Dois", tipo_membro="ALUNO",
                                        ra="RA0002", curso=curso, periodo=1)


class SolicitarTests(ReservaBaseTest):
    def test_exemplar_livre_vira_aguardando_com_prazo_24h(self):
        reserva = services.solicitar(self.m1, self.livro)
        self.assertEqual(reserva.status, Reserva.Status.AGUARDANDO_RETIRADA)
        self.assertIsNone(reserva.notificada_em)
        self.assertGreater(reserva.expira_em, timezone.now())

    def test_segunda_pessoa_entra_na_fila(self):
        services.solicitar(self.m1, self.livro)          # fica com o único exemplar
        reserva = services.solicitar(self.m2, self.livro)
        self.assertEqual(reserva.status, Reserva.Status.NA_FILA)
        self.assertEqual(reserva.posicao_na_fila(), 1)

    def test_reserva_duplicada_e_recusada(self):
        services.solicitar(self.m1, self.livro)
        with self.assertRaises(ValidationError):
            services.solicitar(self.m1, self.livro)

    def test_membro_com_pendencia_e_recusado(self):
        outro = Livro.objects.create(titulo="Outro livro", qtd_total=1, qtd_disponivel=1)
        ontem = timezone.localdate() - timedelta(days=1)
        Emprestimo.objects.create(membro=self.m1, livro=outro, data_prevista_devolucao=ontem)
        with self.assertRaises(ValidationError):
            services.solicitar(self.m1, self.livro)
        self.assertEqual(Reserva.objects.count(), 0)

    def test_limite_de_reservas_ativas(self):
        livros = [
            self.livro,
            Livro.objects.create(
                titulo="Livro Dois",
                qtd_total=1,
                qtd_disponivel=1,
            ),
            Livro.objects.create(
                titulo="Livro Tres",
                qtd_total=1,
                qtd_disponivel=1,
            ),
            Livro.objects.create(
                titulo="Livro Quatro",
                qtd_total=1,
                qtd_disponivel=1,
            ),
        ]

        for livro in livros[:3]:
            services.solicitar(self.m1, livro)

        with self.assertRaises(ValidationError):
            services.solicitar(self.m1, livros[3])

    def test_membro_com_livro_emprestado_nao_pode_reservar(self):
        emprestimo = Emprestimo(
            membro=self.m1,
            livro=self.livro,
        )
        emprestimo.full_clean()
        emprestimo.save()

        with self.assertRaises(ValidationError):
            services.solicitar(self.m1, self.livro)


class PromoverFilaTests(ReservaBaseTest):
    def criar_emprestimo_ativo(self):
        membro = Membro.objects.create(
            nome_completo="Pessoa com empréstimo",
            tipo_membro="ADMIN",
        )
        return Emprestimo.objects.create(membro=membro, livro=self.livro)

    def test_devolucao_promove_apenas_primeira_pessoa_da_fila(self):
        emprestimo = self.criar_emprestimo_ativo()
        primeira = services.solicitar(self.m1, self.livro)
        segunda = services.solicitar(self.m2, self.livro)

        emprestimo.status = "DEVOLVIDO"
        emprestimo.data_devolucao = timezone.localdate()
        emprestimo.save(update_fields=["status", "data_devolucao"])
        emprestimo.save(update_fields=["status", "data_devolucao"])

        primeira.refresh_from_db()
        segunda.refresh_from_db()
        self.livro.refresh_from_db()
        self.assertEqual(primeira.status, Reserva.Status.AGUARDANDO_RETIRADA)
        self.assertEqual(segunda.status, Reserva.Status.NA_FILA)
        self.assertEqual(self.livro.qtd_disponivel, 1)
        self.assertEqual(self.livro.qtd_livre_para_reserva, 0)

    def test_cancelamento_de_reserva_aguardando_promove_proxima(self):
        primeira = services.solicitar(self.m1, self.livro)
        segunda = services.solicitar(self.m2, self.livro)

        services.cancelar(primeira)

        primeira.refresh_from_db()
        segunda.refresh_from_db()
        self.livro.refresh_from_db()
        self.assertEqual(primeira.status, Reserva.Status.CANCELADA)
        self.assertEqual(segunda.status, Reserva.Status.AGUARDANDO_RETIRADA)
        self.assertEqual(self.livro.qtd_disponivel, 1)
        self.assertEqual(self.livro.qtd_livre_para_reserva, 0)

    def test_cancelamento_bloqueia_livro_antes_de_consulta_lo(self):
        reserva = services.solicitar(self.m1, self.livro)

        with CaptureQueriesContext(connection) as consultas:
            services.cancelar(reserva)

        consultas_bd = [
            consulta["sql"].lstrip().upper()
            for consulta in consultas.captured_queries
            if consulta["sql"].lstrip().upper().startswith(("SELECT", "UPDATE"))
        ]
        self.assertTrue(consultas_bd[0].startswith("UPDATE"))

    def test_devolucao_sem_fila_so_repoe_o_estoque(self):
        emprestimo = self.criar_emprestimo_ativo()

        emprestimo.status = "DEVOLVIDO"
        emprestimo.data_devolucao = timezone.localdate()
        emprestimo.save(update_fields=["status", "data_devolucao"])

        self.livro.refresh_from_db()
        self.assertEqual(Reserva.objects.count(), 0)
        self.assertEqual(self.livro.qtd_disponivel, 1)
        self.assertEqual(self.livro.qtd_livre_para_reserva, 1)


class FilaNaoPodeSerFuradaTests(ReservaBaseTest):
    def test_quem_chega_depois_nao_fura_a_fila(self):
        m3 = Membro.objects.create(
            nome_completo="Aluno Três",
            tipo_membro="ADMIN",
        )
        Emprestimo.objects.create(membro=m3, livro=self.livro)
        r1 = services.solicitar(self.m1, self.livro)

        # Simula a devolução sem executar a promoção que pertence à RES-03.
        Livro.objects.filter(pk=self.livro.pk).update(
            qtd_disponivel=1,
            disponivel=True,
        )
        r2 = services.solicitar(self.m2, self.livro)

        r1.refresh_from_db()
        r2.refresh_from_db()
        self.assertEqual(r1.status, Reserva.Status.NA_FILA)
        self.assertEqual(r2.status, Reserva.Status.NA_FILA)


class SolicitarConcorrenciaTests(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        curso = Curso.objects.create(nome="Ciência da Computação")
        self.livro = Livro.objects.create(
            titulo="Último exemplar", qtd_total=1, qtd_disponivel=1
        )
        self.membros = [
            Membro.objects.create(
                nome_completo=f"Aluno {numero}",
                tipo_membro="ALUNO",
                ra=f"RA_CONCORRENCIA_{numero}",
                curso=curso,
                periodo=1,
            )
            for numero in (1, 2)
        ]

    def test_duas_pessoas_concorrentes_disputam_a_unica_vaga(self):
        barreira = Barrier(2)
        livro_id = self.livro.pk
        membro_ids = [membro.pk for membro in self.membros]

        def solicitar_concorrente(membro_id):
            close_old_connections()
            try:
                membro = Membro.objects.get(pk=membro_id)
                livro = Livro.objects.get(pk=livro_id)
                barreira.wait(timeout=5)
                return services.solicitar(membro, livro).status
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(solicitar_concorrente, membro_id)
                for membro_id in membro_ids
            ]
            statuses = [future.result(timeout=15) for future in futures]

        self.assertCountEqual(
            statuses,
            [Reserva.Status.AGUARDANDO_RETIRADA, Reserva.Status.NA_FILA],
        )
        self.assertEqual(
            Reserva.objects.filter(
                livro=self.livro,
                status=Reserva.Status.AGUARDANDO_RETIRADA,
            ).count(),
            1,
        )


class ViewsTests(ReservaBaseTest):
    def test_get_nao_cria_reserva(self):
        self.client.force_login(self.user1)
        resp = self.client.get(reverse("reservas:solicitar", args=[self.livro.pk]))
        self.assertEqual(resp.status_code, 405)
        self.assertEqual(Reserva.objects.count(), 0)

    def test_post_cria_reserva(self):
        self.client.force_login(self.user1)

        resp = self.client.post(
            reverse("reservas:solicitar", args=[self.livro.pk])
        )

        self.assertEqual(resp.status_code, 302)
        self.assertEqual(Reserva.objects.count(), 1)

    def test_cancelar_reserva_de_outra_pessoa_retorna_404(self):
        reserva = services.solicitar(self.m2, self.livro)

        self.client.force_login(self.user1)

        resp = self.client.post(
            reverse("reservas:cancelar", args=[reserva.pk])
        )

        self.assertEqual(resp.status_code, 404)

        reserva.refresh_from_db()
        self.assertNotEqual(
            reserva.status,
            Reserva.Status.CANCELADA,
        )

    def test_cancelar_propria_reserva(self):
        reserva = services.solicitar(self.m1, self.livro)

        self.client.force_login(self.user1)

        resp = self.client.post(
            reverse("reservas:cancelar", args=[reserva.pk])
        )

        self.assertEqual(resp.status_code, 302)

        reserva.refresh_from_db()

        self.assertEqual(
            reserva.status,
            Reserva.Status.CANCELADA,
        )
        self.assertIsNotNone(reserva.encerrada_em)

    def test_redireciona_para_next_seguro(self):
        self.client.force_login(self.user1)
        resp = self.client.post(
            reverse("reservas:solicitar", args=[self.livro.pk]), {"next": "/livros/1/"}
        )
        self.assertRedirects(resp, "/livros/1/", fetch_redirect_response=False)

    def test_ignora_next_de_outro_site(self):
        self.client.force_login(self.user1)
        resp = self.client.post(
            reverse("reservas:solicitar", args=[self.livro.pk]),
            {"next": "https://site-falso.example/"},
        )
        self.assertRedirects(resp, reverse("portal:inicio"), fetch_redirect_response=False)


class SituacaoReservaTests(ReservaBaseTest):

    def test_membro_sem_login(self):
        situacao = services.situacao_reserva(
            None,
            self.livro,
        )

        self.assertEqual(
            situacao.codigo,
            "SEM_LOGIN",
        )

    def test_membro_com_pendencia(self):
        with patch.object(
            Membro,
            "possui_pendencia",
            create=True,
            return_value=True,
        ):
            situacao = services.situacao_reserva(
                self.m1,
                self.livro,
            )

        self.assertEqual(
            situacao.codigo,
            "PENDENCIA",
        )

    def test_reserva_aguardando_retirada(self):
        services.solicitar(self.m1, self.livro)

        situacao = services.situacao_reserva(
            self.m1,
            self.livro,
        )

        self.assertEqual(
            situacao.codigo,
            "AGUARDANDO_RETIRADA",
        )

    def test_exemplar_livre(self):
        situacao = services.situacao_reserva(
            self.m1,
            self.livro,
        )

        self.assertEqual(
            situacao.codigo,
            "LIVRE",
        )

    def test_exemplar_disponivel_com_fila_retorna_na_fila(self):
        self.livro.qtd_disponivel = 0
        self.livro.disponivel = False
        self.livro.save(update_fields=["qtd_disponivel", "disponivel"])
        services.solicitar(self.m1, self.livro)

        # Simula estoque reposto antes da promoção da fila pela RES-03.
        Livro.objects.filter(pk=self.livro.pk).update(
            qtd_disponivel=1,
            disponivel=True,
        )
        self.livro.refresh_from_db()

        situacao = services.situacao_reserva(self.m2, self.livro)

        self.assertEqual(situacao.codigo, "NA_FILA")
        self.assertEqual(situacao.fila, 1)

    def test_sem_exemplar(self):
        self.livro.qtd_disponivel = 0
        self.livro.save()

        situacao = services.situacao_reserva(
            self.m1,
            self.livro,
        )

        self.assertEqual(
            situacao.codigo,
            "SEM_EXEMPLAR",
        )
