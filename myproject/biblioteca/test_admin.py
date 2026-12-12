from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Autor, Categoria, Emprestimo, Livro, Membro
from reservas.models import Reserva


class PainelAdministrativoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.usuario = get_user_model().objects.create_superuser(
            username="admin_teste",
        )
        cls.categoria = Categoria.objects.create(nome="Categoria de teste")
        cls.autor = Autor.objects.create(primeiro_nome="Ana", sobrenome="Silva")
        cls.membro = Membro.objects.create(
            nome_completo="Pessoa de Teste",
            tipo_membro="ADMIN",
        )

    def setUp(self):
        self.client.force_login(self.usuario)

    def test_listas_do_admin_abrem(self):
        for modelo in ("livro", "emprestimo", "membro", "categoria", "autor"):
            with self.subTest(modelo=modelo):
                url = reverse(f"admin:biblioteca_{modelo}_changelist")
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_livro_novo_inicia_com_estoque_total_e_edicao_preserva_saldo(self):
        dados = {
            "titulo": "Livro de teste",
            "autores": [self.autor.pk],
            "categoria": self.categoria.pk,
            "qtd_total": 3,
            "disponivel": "on",
            "_save": "Salvar",
        }
        url = reverse("admin:biblioteca_livro_add")
        self.assertEqual(self.client.post(url, dados).status_code, 302)

        livro = Livro.objects.get(titulo="Livro de teste")
        self.assertEqual(livro.qtd_disponivel, 3)

        Emprestimo.objects.create(membro=self.membro, livro=livro)
        url = reverse("admin:biblioteca_livro_change", args=[livro.pk])
        dados.update(titulo="Título alterado", qtd_disponivel=99)

        self.assertEqual(self.client.post(url, dados).status_code, 302)
        livro.refresh_from_db()
        self.assertEqual(livro.titulo, "Título alterado")
        self.assertEqual(livro.qtd_disponivel, 2)

    def test_livro_novo_com_dois_exemplares_inicia_com_dois_disponiveis(self):
        dados = {
            "titulo": "Livro com dois exemplares",
            "autores": [self.autor.pk],
            "categoria": self.categoria.pk,
            "qtd_total": 2,
            "disponivel": "on",
            "_save": "Salvar",
        }
        url = reverse("admin:biblioteca_livro_add")
        resposta = self.client.post(url, dados)
        self.assertEqual(resposta.status_code, 302)

        livro = Livro.objects.get(titulo="Livro com dois exemplares")
        self.assertEqual(livro.qtd_total, 2)
        self.assertEqual(livro.qtd_disponivel, 2)
        self.assertTrue(livro.disponivel)

    def test_acao_devolve_emprestado_e_atrasado_sem_repor_duas_vezes(self):
        livro = Livro.objects.create(
            titulo="Livro emprestado",
            categoria=self.categoria,
            qtd_total=3,
            qtd_disponivel=3,
        )
        primeiro = Emprestimo.objects.create(membro=self.membro, livro=livro)
        segundo = Emprestimo.objects.create(membro=self.membro, livro=livro)
        segundo.status = "ATRASADO"
        segundo.save(update_fields=["status"])

        livro.refresh_from_db()
        self.assertEqual(livro.qtd_disponivel, 1)

        url = reverse("admin:biblioteca_emprestimo_changelist")
        dados = {
            "action": "marcar_como_devolvido",
            "_selected_action": [primeiro.pk, segundo.pk],
            "index": 0,
        }
        self.assertEqual(self.client.post(url, dados).status_code, 302)

        for emprestimo in (primeiro, segundo):
            emprestimo.refresh_from_db()
            self.assertEqual(emprestimo.status, "DEVOLVIDO")
            self.assertEqual(emprestimo.data_devolucao, timezone.localdate())

        livro.refresh_from_db()
        self.assertEqual(livro.qtd_disponivel, 3)

        # Aumenta o limite para que ele não esconda uma reposição indevida.
        livro.qtd_total = 5
        livro.save(update_fields=["qtd_total"])

        self.assertEqual(self.client.post(url, dados).status_code, 302)
        livro.refresh_from_db()
        self.assertEqual(livro.qtd_disponivel, 3)

    def test_aumentar_quantidade_total_atualiza_disponiveis(self):
        livro = Livro.objects.create(
            titulo="Livro para testar aumento",
            categoria=self.categoria,
            qtd_total=1,
            qtd_disponivel=1,
            disponivel=True,
        )
        dados = {
            "titulo": livro.titulo,
            "autores": [self.autor.pk],
            "categoria": self.categoria.pk,
            "qtd_total": 2,
            "disponivel": "on",
            "_save": "Salvar",
        }
        url = reverse("admin:biblioteca_livro_change", args=[livro.pk])
        resposta = self.client.post(url, dados)

        self.assertEqual(resposta.status_code, 302)
        livro.refresh_from_db()
        self.assertEqual(livro.qtd_disponivel, 2)

    def test_reduzir_quantidade_total_sem_emprestimos_mantem_disponivel(self):
        livro = Livro.objects.create(
            titulo="Livro para testar redução",
            categoria=self.categoria,
            qtd_total=2,
            qtd_disponivel=1,
            disponivel=True,
        )
        dados = {
            "titulo": livro.titulo,
            "autores": [self.autor.pk],
            "categoria": self.categoria.pk,
            "qtd_total": 1,
            "disponivel": "on",
            "_save": "Salvar",
        }
        url = reverse("admin:biblioteca_livro_change", args=[livro.pk])

        resposta = self.client.post(url, dados)

        self.assertEqual(resposta.status_code, 302)
        livro.refresh_from_db()
        self.assertEqual(livro.qtd_total, 1)
        self.assertEqual(livro.qtd_disponivel, 1)

    def test_acao_verifica_inconsistencia_do_estoque(self):
        livro = Livro.objects.create(
            titulo="Livro com estoque inconsistente",
            categoria=self.categoria,
            qtd_total=3,
            qtd_disponivel=2,
        )

        url = reverse("admin:biblioteca_livro_changelist")
        dados = {
            "action": "verificar_consistencia_estoque",
            "_selected_action": [livro.pk],
            "index": 0,
        }

        resposta = self.client.post(url, dados, follow=True)

        self.assertContains(resposta, "Inconsistências encontradas")
        self.assertContains(resposta, "Livro com estoque inconsistente")

    def test_acao_reprocessa_fila_do_livro(self):
        livro = Livro.objects.create(
            titulo="Livro com fila pendente",
            categoria=self.categoria,
            qtd_total=1,
            qtd_disponivel=0,
            disponivel=False,
        )
        reserva = Reserva.objects.create(membro=self.membro, livro=livro)
        Livro.objects.filter(pk=livro.pk).update(
            qtd_disponivel=1,
            disponivel=True,
        )

        resposta = self.client.post(
            reverse("admin:biblioteca_livro_changelist"),
            {
                "action": "reprocessar_fila",
                "_selected_action": [livro.pk],
                "index": 0,
            },
            follow=True,
        )

        reserva.refresh_from_db()
        self.assertEqual(reserva.status, Reserva.Status.AGUARDANDO_RETIRADA)
        self.assertIsNone(reserva.notificada_em)
        self.assertIsNotNone(reserva.expira_em)
        self.assertContains(resposta, "Reservas promovidas: 1")

    def test_acao_considera_emprestimos_atrasados(self):
        livro = Livro.objects.create(
            titulo="Livro com emprestimo atrasado",
            categoria=self.categoria,
            qtd_total=3,
            qtd_disponivel=3,
        )

        emprestimo = Emprestimo.objects.create(
            membro=self.membro,
            livro=livro
        )

        emprestimo.status = "ATRASADO"
        emprestimo.save(update_fields=["status"])

        url = reverse("admin:biblioteca_livro_changelist")
        dados = {
            "action": "verificar_consistencia_estoque",
            "_selected_action": [livro.pk],
            "index": 0,
        }

        resposta = self.client.post(url, dados, follow=True)

        self.assertContains(
            resposta,
            "Estoque consistente para todos os livros selecionados."
        )
