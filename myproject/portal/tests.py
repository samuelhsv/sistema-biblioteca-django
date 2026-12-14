
from django.test import TestCase
from django.urls import reverse
from biblioteca.models import Categoria, Livro, Autor, Membro, Curso, Emprestimo
from reservas.models import Reserva
from datetime import timedelta
from django.contrib.auth.models import User
from django.utils import timezone
from unittest.mock import patch
from django.db import connection
from django.test.utils import CaptureQueriesContext


class PaginaInicialTest(TestCase):

    def test_pagina_inicial_carrega(self):
        resposta = self.client.get(reverse('portal:inicio'))

        self.assertEqual(resposta.status_code, 200)
        self.assertTemplateUsed(resposta, 'portal/inicio.html')
        self.assertTemplateUsed(resposta, 'base.html')


class CatalogoTest(TestCase):

    def test_catalogo_carrega(self):
        resposta = self.client.get(reverse('portal:catalogo'))

        self.assertEqual(resposta.status_code, 200)
        self.assertTemplateUsed(resposta, 'portal/catalogo.html')

    def test_busca_por_titulo(self):
        categoria = Categoria.objects.create(
            nome='Produtividade/Gestão de Tempo'
        )

        Livro.objects.create(
            titulo='Essencialismo',
            categoria=categoria
        )

        resposta = self.client.get(
            reverse('portal:catalogo'),
            {'q': 'Essencialismo'}
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'Essencialismo')

    def test_busca_sem_resultados(self):
        resposta = self.client.get(
            reverse('portal:catalogo'),
            {'q': 'LivroQueNaoExiste'}
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.context['livros'].count(), 0)

    def test_filtro_por_categoria(self):
        categoria1 = Categoria.objects.create(nome='Tecnologia')
        categoria2 = Categoria.objects.create(nome='Literatura')

        Livro.objects.create(
            titulo='Python para Iniciantes',
            categoria=categoria1
        )

        Livro.objects.create(
            titulo='Dom Casmurro',
            categoria=categoria2
        )

        resposta = self.client.get(
            reverse('portal:catalogo'),
            {'categoria': categoria1.id}
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'Python para Iniciantes')
        self.assertNotContains(resposta, 'Dom Casmurro')

    def test_filtro_somente_disponiveis(self):
        categoria = Categoria.objects.create(nome='Tecnologia')

        livro_reservado = Livro.objects.create(
            titulo='Livro reservado',
            categoria=categoria,
            qtd_total=1,
            qtd_disponivel=1
        )

        livro_disponivel = Livro.objects.create(
            titulo='Livro disponível',
            categoria=categoria,
            qtd_total=3,
            qtd_disponivel=3
        )

        membro = Membro.objects.create(tipo_membro='ADMIN')

        Reserva.objects.create(
            livro=livro_disponivel,
            membro=membro,
            status=Reserva.Status.AGUARDANDO_RETIRADA
        )

        Reserva.objects.create(
            livro=livro_reservado,
            membro=membro,
            status=Reserva.Status.AGUARDANDO_RETIRADA
        )

        resposta = self.client.get(
            reverse('portal:catalogo'),
            {'disponiveis': '1'}
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertNotContains(resposta, 'Livro reservado')
        self.assertContains(resposta, 'Livro disponível')
        self.assertContains(resposta, 'Disponível (2)')

    def test_livro_indisponivel_exibe_quantidade_na_fila(self):
        categoria = Categoria.objects.create(nome='Literatura')

        livro = Livro.objects.create(
            titulo='Livro sem exemplares livres',
            categoria=categoria,
            qtd_total=1,
            qtd_disponivel=1
        )

        membro = Membro.objects.create(tipo_membro='ADMIN')

        Reserva.objects.create(
            livro=livro,
            membro=membro,
            status=Reserva.Status.AGUARDANDO_RETIRADA
        )

        outro_membro = Membro.objects.create(tipo_membro='ADMIN')

        Reserva.objects.create(
            livro=livro,
            membro=outro_membro,
            status=Reserva.Status.NA_FILA
        )

        resposta = self.client.get(reverse('portal:catalogo'))

        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'Indisponível')
        self.assertContains(resposta, '1 na fila')

    def test_paginacao_com_12_livros_por_pagina(self):
        categoria = Categoria.objects.create(nome='Tecnologia')

        for i in range(13):
            Livro.objects.create(
                titulo=f'Livro {i + 1}',
                categoria=categoria
            )

        resposta = self.client.get(
            reverse('portal:catalogo'),
            {'categoria': categoria.id}
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(len(resposta.context['livros']), 12)
        self.assertTrue(resposta.context['is_paginated'])

        segunda_pagina = self.client.get(
            reverse('portal:catalogo'),
            {
                'categoria': categoria.id,
                'page': 2
            }
        )

        self.assertEqual(segunda_pagina.status_code, 200)
        self.assertEqual(len(segunda_pagina.context['livros']), 1)
        self.assertContains(segunda_pagina, 'Livro 9')

        self.assertContains(
            segunda_pagina,
            f'categoria={categoria.id}'
        )

    def test_busca_por_autor(self):
        autor = Autor.objects.create(
            primeiro_nome='Machado',
            sobrenome='de Assis'
        )

        livro = Livro.objects.create(
            titulo='Memórias Póstumas'
        )
        livro.autores.add(autor)

        resposta = self.client.get(
            reverse('portal:catalogo'),
            {'q': 'Machado'}
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, livro.titulo)

    def test_busca_por_autor_com_filtro_de_categoria(self):
        categoria = Categoria.objects.create(nome='Literatura')
        outra_categoria = Categoria.objects.create(nome='Tecnologia')

        autor = Autor.objects.create(
            primeiro_nome='Machado',
            sobrenome='de Assis'
        )

        livro = Livro.objects.create(
            titulo='Dom Casmurro',
            categoria=categoria
        )
        livro.autores.add(autor)

        outro_livro = Livro.objects.create(
            titulo='Livro de Tecnologia',
            categoria=outra_categoria
        )
        outro_livro.autores.add(autor)

        resposta = self.client.get(
            reverse('portal:catalogo'),
            {
                'q': 'Machado',
                'categoria': categoria.id
            }
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'Dom Casmurro')
        self.assertNotContains(resposta, 'Livro de Tecnologia')

    def test_catalogo_acessivel_sem_login(self):
        resposta = self.client.get(reverse('portal:catalogo'))

        self.assertEqual(resposta.status_code, 200)

    @patch('portal.views.expirar_reservas_vencidas')
    def test_catalogo_mantem_mesmo_numero_de_consultas_com_5_ou_20_livros(self, mock_expirar):
        categoria = Categoria.objects.create(nome='Tecnologia')

        for i in range(5):
            Livro.objects.create(
                titulo=f'Livro {i + 1}',
                categoria=categoria
            )

        with CaptureQueriesContext(connection) as consultas_5:
            resposta_5 = self.client.get(reverse('portal:catalogo'))

        self.assertEqual(resposta_5.status_code, 200)

        for i in range(5, 20):
            Livro.objects.create(
                titulo=f'Livro {i + 1}',
                categoria=categoria
            )

        with self.assertNumQueries(len(consultas_5)):
            resposta_20 = self.client.get(reverse('portal:catalogo'))

        self.assertEqual(resposta_20.status_code, 200)


class DetalheLivroTest(TestCase):

    def setUp(self):
        self.livro = Livro.objects.create(
            titulo='Livro para teste'
        )

    def test_detalhe_livro_existente(self):
        resposta = self.client.get(
            reverse(
                'portal:detalhe_livro',
                kwargs={'pk': self.livro.pk}
            )
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertTemplateUsed(
            resposta,
            'portal/detalhe_livro.html'
        )

    def test_detalhe_livro_inexistente(self):
        resposta = self.client.get(
            reverse(
                'portal:detalhe_livro',
                kwargs={'pk': 99999}
            )
        )

        self.assertEqual(resposta.status_code, 404)

    def test_visitante_ve_link_de_login(self):
        resposta = self.client.get(
            reverse(
                'portal:detalhe_livro',
                kwargs={'pk': self.livro.pk}
            )
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'Entre para solicitar')
        self.assertContains(
            resposta,
            f'?next={self.livro.get_absolute_url()}'
        )

    def test_membro_com_exemplar_disponivel_ve_botao_solicitar(self):
        curso = Curso.objects.create(nome="Ciência da Computação")

        usuario = User.objects.create_user(
            username="joao",
            password="senha123"
        )

        Membro.objects.create(
            nome_completo="João Souza",
            tipo_membro="ALUNO",
            ra="54321",
            curso=curso,
            periodo=2,
            usuario=usuario,
        )

        self.client.force_login(usuario)

        resposta = self.client.get(
            reverse(
                'portal:detalhe_livro',
                kwargs={'pk': self.livro.pk}
            )
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, "Há exemplares disponíveis para solicitação.")
        self.assertContains(resposta, "Solicitar reserva")

        self.livro.disponivel = False
        self.livro.save(update_fields=["disponivel"])

        resposta = self.client.get(self.livro.get_absolute_url())
        self.assertContains(resposta, "Este livro está indisponível para novas reservas.")
        self.assertNotContains(resposta, "Entrar na fila")
        self.assertNotContains(resposta, "Solicitar reserva")

    def test_membro_com_devolucao_pendente_ve_aviso(self):
        curso = Curso.objects.create(
            nome="Ciência da Computação"
        )

        usuario = User.objects.create_user(
            username="ana",
            password="senha123"
        )

        membro = Membro.objects.create(
            nome_completo="Ana Souza",
            tipo_membro="ALUNO",
            ra="12345",
            curso=curso,
            periodo=4,
            usuario=usuario,
        )

        Emprestimo.objects.create(
            membro=membro,
            livro=self.livro,
            status="ATRASADO",
            data_prevista_devolucao=timezone.localdate() - timedelta(days=1),
        )

        self.client.force_login(usuario)

        resposta = self.client.get(
            reverse(
                'portal:detalhe_livro',
                kwargs={'pk': self.livro.pk}
            )
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertContains(
            resposta,
            "Você possui uma devolução pendente"
        )
        self.assertContains(
            resposta,
            "Solicitação indisponível"
        )
