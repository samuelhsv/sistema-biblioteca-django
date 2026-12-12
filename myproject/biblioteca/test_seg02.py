from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from biblioteca.models import Categoria, Emprestimo, Livro, Membro
from reservas.models import Reserva


class IsolamentoEntreMembrosTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        usuario_model = get_user_model()
        cls.usuario_a = usuario_model.objects.create_user(
            username="membro_a", password="senha-segura-teste"
        )
        cls.usuario_b = usuario_model.objects.create_user(
            username="membro_b", password="senha-segura-teste"
        )
        cls.membro_a = Membro.objects.create(
            usuario=cls.usuario_a, nome_completo="Membro A", tipo_membro="ADMIN"
        )
        cls.membro_b = Membro.objects.create(
            usuario=cls.usuario_b, nome_completo="Membro B", tipo_membro="ADMIN"
        )
        categoria = Categoria.objects.create(nome="Segurança")
        cls.livro = Livro.objects.create(
            titulo="Livro de segurança", categoria=categoria,
            qtd_total=2, qtd_disponivel=2,
        )
        cls.emprestimo_b = Emprestimo.objects.create(
            membro=cls.membro_b, livro=cls.livro
        )
        cls.reserva_b = Reserva.objects.create(
            membro=cls.membro_b, livro=cls.livro
        )

    def setUp(self):
        self.client.force_login(self.usuario_a)

    def test_nao_renova_emprestimo_de_outro_membro(self):
        resposta = self.client.post(
            reverse("renovar_emprestimo", args=[self.emprestimo_b.pk])
        )
        self.assertEqual(resposta.status_code, 404)
        self.emprestimo_b.refresh_from_db()
        self.assertEqual(self.emprestimo_b.qtd_renovacoes, 0)

    def test_nao_cancela_reserva_de_outro_membro(self):
        resposta = self.client.post(
            reverse("reservas:cancelar", args=[self.reserva_b.pk])
        )
        self.assertEqual(resposta.status_code, 404)
        self.reserva_b.refresh_from_db()
        self.assertEqual(self.reserva_b.status, Reserva.Status.NA_FILA)

    def test_conta_exibe_apenas_dados_do_membro_logado(self):
        resposta = self.client.get(reverse("minha_conta"))
        self.assertEqual(resposta.status_code, 200)
        self.assertNotContains(resposta, "Membro B")
        self.assertNotContains(resposta, "Livro de segurança")

    def test_membro_comum_nao_acessa_admin(self):
        resposta = self.client.get(reverse("admin:index"))
        self.assertIn(resposta.status_code, (302, 403))

    def test_senha_do_usuario_e_armazenada_com_hash(self):
        self.assertNotEqual(self.usuario_a.password, "senha-segura-teste")
        self.assertTrue(self.usuario_a.check_password("senha-segura-teste"))

    def test_gets_de_portal_e_admin_nao_alteram_reservas_vencidas(self):
        self.reserva_b.status = Reserva.Status.AGUARDANDO_RETIRADA
        self.reserva_b.expira_em = timezone.now() - timedelta(minutes=1)
        self.reserva_b.save(update_fields=["status", "expira_em"])

        self.client.get(reverse("portal:inicio"))
        self.client.get(reverse("portal:catalogo"))

        administrador = get_user_model().objects.create_superuser(
            username="admin_seg02", password="senha-segura-teste",
            email="admin@example.com",
        )
        self.client.force_login(administrador)
        self.client.get(reverse("admin:reservas_reserva_changelist"))

        self.reserva_b.refresh_from_db()
        self.assertEqual(
            self.reserva_b.status, Reserva.Status.AGUARDANDO_RETIRADA
        )

    def test_post_sem_token_csrf_e_bloqueado(self):
        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(self.usuario_a)

        renovar = cliente.post(
            reverse("renovar_emprestimo", args=[self.emprestimo_b.pk])
        )
        cancelar = cliente.post(
            reverse("reservas:cancelar", args=[self.reserva_b.pk])
        )
        self.assertEqual(renovar.status_code, 403)
        self.assertEqual(cancelar.status_code, 403)

    def test_grupo_bibliotecario_recebe_permissoes_limitadas(self):
        call_command("configurar_grupo_bibliotecario", verbosity=0)
        grupo = Group.objects.get(name="Bibliotecário")
        codenames = set(grupo.permissions.values_list("codename", flat=True))

        self.assertIn("view_livro", codenames)
        self.assertIn("change_reserva", codenames)
        self.assertNotIn("delete_livro", codenames)
        self.assertNotIn("add_user", codenames)
