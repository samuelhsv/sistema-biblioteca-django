# 📚 Biblioteca Comunitária FLUI

[![CI](https://github.com/samuelhsv/sistema-biblioteca-django/actions/workflows/ci.yml/badge.svg?branch=develop)](https://github.com/samuelhsv/sistema-biblioteca-django/actions/workflows/ci.yml)

Sistema web de gestão de acervo, empréstimos e reservas para a Biblioteca Comunitária FLUI. Projeto estudantil desenvolvido em **Django** (arquitetura **MVT**), com deploy no **PythonAnywhere**.

> 🚧 **Projeto em desenvolvimento.** O núcleo administrativo (acervo, membros e empréstimos) já está em produção. Portal público, fila de espera e restrições estão sendo construídos em sprints até **17/12/2026**. A seção [Status do projeto](#-status-do-projeto) mostra o que já existe e o que está planejado.

<!-- Sugestão: adicione aqui o selo do CI depois da tarefa GOV-03 -->
<!-- ![CI](https://github.com/<org>/<repo>/actions/workflows/ci.yml/badge.svg) -->

## Sumário

- [Sobre o projeto](#-sobre-o-projeto)
- [Status do projeto](#-status-do-projeto)
- [Funcionalidades](#-funcionalidades)
- [Arquitetura](#-arquitetura)
- [Modelos de dados](#-modelos-de-dados)
- [Fluxo de reservas e fila de espera](#-fluxo-de-reservas-e-fila-de-espera)
- [Tecnologias](#-tecnologias)
- [Como rodar localmente](#-como-rodar-localmente)
- [Variáveis de ambiente](#-variáveis-de-ambiente)
- [Testes](#-testes)
- [Ambientes e deploy](#-ambientes-e-deploy)
- [Como contribuir](#-como-contribuir)
- [Segurança e LGPD](#-segurança-e-lgpd)
- [Documentação](#-documentação)
- [Equipe](#-equipe)

---

## 📖 Sobre o projeto

A Biblioteca Comunitária FLUI precisa controlar o acervo, quem pegou cada livro e quando ele deve voltar. Este sistema automatiza esse controle: o estoque se atualiza sozinho a cada empréstimo e devolução, e as regras de negócio (quem pode pegar livro, quanto tempo pode ficar com ele) ficam protegidas na camada de modelos, antes de qualquer dado chegar ao banco.

O projeto segue o princípio de **separação de responsabilidades**: regras de negócio e validação no `models.py`, apresentação nos templates, e coordenação nas views.

---

## 🧭 Status do projeto

| Área | Situação na `develop` |
|---|---|
| Acervo e balcão | Cadastro, empréstimo, devolução e controle de estoque integrados |
| Cadastro acadêmico | Curso e período do aluno, SIAPE, nome completo e e-mail do professor integrados |
| Portal | Início, login e catálogo com busca, filtros e paginação integrados |
| Circulação | Bloqueio por pendência, atualização de atrasos e renovação no admin integrados |
| Reservas | Modelo, retirada, expiração após o prazo e promoção da fila por vencimento integrados |
| Auditoria e inventário | Histórico de alterações, conferência física e relatório de divergências integrados |
| Integração do portal | Solicitação e cancelamento, detalhe do livro e Minha Conta dependem das respectivas entregas |

O andamento das entregas pode ser consultado nas [issues](https://github.com/samuelhsv/sistema-biblioteca-django/issues) e nas [pull requests](https://github.com/samuelhsv/sistema-biblioteca-django/pulls). O estado da implantação de cada ambiente deve ser conferido separadamente.

---

## ✨ Funcionalidades

### Já disponíveis

- **Cadastro de acervo** com categorias, autores (muitos-para-muitos) e controle de `qtd_total` e `qtd_disponivel`.
- **Cadastro de membros** com validação por perfil: alunos exigem **RA**; professores exigem **SIAPE**.
- **Empréstimos como máquina de estados** (Emprestado, Devolvido, Atrasado): ao salvar, o sistema baixa ou devolve unidades ao estoque automaticamente.
- **Prazo de devolução automático** de 7, 14 ou 28 dias, conforme o perfil do membro.
- **Bloqueio de empréstimo** de livros com estoque zerado.
- **Circulação no balcão** com bloqueio por pendência, atualização de atrasos e renovação conforme as regras do empréstimo.
- **Portal** com login e catálogo público com busca, filtros e paginação.
- **Reservas** com retirada no admin e promoção da fila por livro após expiração de uma vaga.
- **Auditoria e inventário** com histórico de alterações e conferência física.

### Em desenvolvimento

- **Portal do usuário:** detalhe do livro e Minha Conta, com empréstimos ativos, histórico e reservas.
- **Fluxo de reservas pelo portal:** solicitação e cancelamento, promoção por devolução ou cancelamento e aviso ao próximo da fila por e-mail.

---

## 🏗️ Arquitetura

O projeto usa a arquitetura **MVT** (Model-View-Template) do Django.

- **Banco de dados:** SQLite, para homologação rápida e portabilidade. Como toda a persistência passa pelo ORM, a migração para PostgreSQL exige apenas trocar os parâmetros de conexão.

- **Limitação de busca:** no SQLite, consultas com `icontains` não ignoram acentos. Por exemplo, buscar por `Jose` não encontra `José`. Essa limitação deve ser considerada nas pesquisas do catálogo.

- **Integridade referencial:**
  - Entidades de dependência absoluta usam `on_delete=models.CASCADE` (um empréstimo não existe sem o livro e o membro).
  - Entidades de classificação usam `SET_NULL` com `null=True` (apagar uma Categoria não apaga os livros).
  - O vínculo de aluno com `Curso` usa `PROTECT` para preservar cursos com alunos vinculados.
- **Consultas reversas semânticas:** uso de `related_name` (ex.: `livros_emprestados`) para montar históricos e painéis com poucas consultas.
- **Arquivos estáticos:** consolidados com `collectstatic`, separando o backend da entrega de assets.
- **Segurança web:** `ALLOWED_HOSTS` restrito e proteções nativas do Django contra SQL Injection, XSS e CSRF.
- **Apps próprios para funcionalidades novas** (`portal`, `reservas`, `inventario`), para reduzir conflitos no `models.py` central.

### A lógica de negócio nos modelos (POO aplicada)

| Conceito | Como aparece no código |
|---|---|
| **Herança** | Todas as entidades estendem `models.Model` e herdam persistência e serialização |
| **Validação de dados** | `Membro.clean()` aplica as regras por perfil e `Membro.save()` chama `full_clean()` antes de gravar. |
| **Transições de estoque** | `Emprestimo.save()` consulta o estado persistido e atualiza empréstimo e saldo na mesma transação quando a transição exige baixa ou reposição. |

Ao criar um empréstimo diretamente pelo ORM, execute `full_clean()` antes de `save()` para aplicar as validações de negócio.

---

## 🗂️ Modelos de dados

| Modelo | Papel |
|---|---|
| `Livro` | Título, autores, categoria, `qtd_total`, `qtd_disponivel` |
| `Autor` | Ligado a livros por `ManyToManyField` |
| `Categoria` | Classificação dos livros (`SET_NULL`) |
| `Membro` | Aluno (exige RA) ou Professor (exige SIAPE) |
| `Emprestimo` | Máquina de estados que controla o estoque |
| `Curso` | Curso do aluno (`PROTECT`) |
| `Reserva` | Fila de espera, prazo de retirada e encerramento |
| `Conferencia` / `ItemConferencia` | Conferência de inventário |

**Estoque e reservas:** o `qtd_disponivel` continua significando "exemplares na estante". Uma reserva aguardando retirada **segura** um exemplar sem alterar o estoque:

```
livres para novas reservas = qtd_disponivel − reservas aguardando retirada
```

---

## 🔄 Fluxo de reservas e fila de espera

```mermaid
stateDiagram-v2
  [*] --> NA_FILA: sem exemplar livre
  [*] --> AGUARDANDO_RETIRADA: com exemplar livre
  NA_FILA --> AGUARDANDO_RETIRADA: promoção por vencimento (prazo de 24h)
  NA_FILA --> CANCELADA: membro desistiu
  AGUARDANDO_RETIRADA --> CONCLUIDA: retirou (vira empréstimo)
  AGUARDANDO_RETIRADA --> CANCELADA: recusou ou cancelou
  AGUARDANDO_RETIRADA --> EXPIRADA: 24h sem retirada
  CONCLUIDA --> [*]
  CANCELADA --> [*]
  EXPIRADA --> [*]
```

A rotina de expiração encerra reservas vencidas e promove os próximos da fila do mesmo livro, respeitando o saldo e a ordem de chegada. Use `python manage.py rotinas_diarias` para executar também a atualização de atrasos. O diagrama inclui transições do modelo. A integração do portal e as demais formas de promoção são acompanhadas nas issues.

---

## 🧰 Tecnologias

- **Python** e **Django** (MVT, ORM, Admin, autenticação)
- **SQLite** (com caminho aberto para PostgreSQL)
- **Bootstrap 5.3** (portal)
- **django-simple-history** (auditoria)
- **python-dotenv** (configuração por variáveis de ambiente) *(planejado)*
- **GitHub Actions** (integração contínua) *(planejado)*
- **PythonAnywhere** (hospedagem)

> Versões exatas: consulte o `requirements.txt`. Use no computador local a mesma versão de Python do PythonAnywhere.

---

## 💻 Como rodar localmente
## Rodando o projeto na sua máquina

### 1. Clonar e criar o ambiente virtual

```bash
git clone <URL do repositório>
cd sistema-biblioteca-django

python -m venv .venv
# Linux ou Mac:  source .venv/bin/activate
# Windows:       .venv\Scripts\activate

pip install -r requirements.txt
```

### 2. Configurar o arquivo `.env`

O projeto lê suas configurações sensíveis (chave secreta, modo debug) de um
arquivo `.env`, que **não vai para o Git**. Cada pessoa cria o seu:

```bash
cd myproject
cp .env.example .env        # Windows: copy .env.example .env
```

Abra o `.env` e preencha:

| Variável | Para que serve | Valor local |
|---|---|---|
| `SECRET_KEY` | Chave usada pelo Django para assinar sessões, tokens e cookies | Gere uma (comando abaixo) |
| `DEBUG` | Liga o modo de desenvolvimento (páginas de erro detalhadas) | `True` |
| `ALLOWED_HOSTS` | Endereços que o servidor aceita, separados por vírgula, **sem espaços** | `127.0.0.1,localhost` |

Para gerar uma `SECRET_KEY` nova:

```bash
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Cole o resultado entre aspas simples: `SECRET_KEY='...'`.

> ⚠️ Nunca faça commit do `.env`, nunca compartilhe sua chave e nunca use
> `DEBUG=True` em produção. Cada ambiente (seu computador, homologação,
> produção) usa uma `SECRET_KEY` diferente.

### 3. Preparar o banco e rodar

```bash
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Acesse `http://127.0.0.1:8000/admin`.

### Problemas comuns

- `KeyError: 'SECRET_KEY'`: o `.env` não existe ou não está na mesma pasta do `manage.py`.
- `No module named django`: o ambiente virtual não está ativado.

---

## 🔐 Variáveis de ambiente

> Disponíveis a partir das tarefas HML-01 e HML-03. O arquivo `.env` **nunca** vai para o Git; o `.env.example` documenta cada variável com valores fictícios.

| Variável | Descrição | Exemplo |
|---|---|---|
| `SECRET_KEY` | Chave secreta do Django (obrigatória; gere uma nova para cada ambiente) | *(gerada)* |
| `DEBUG` | `True` só no computador local | `False` |
| `ALLOWED_HOSTS` | Hosts permitidos, separados por vírgula | `127.0.0.1,localhost` |
| `EMAIL_BACKEND` | Padrão imprime os e-mails no terminal; em homologação e produção use o SMTP | `django.core.mail.backends.smtp.EmailBackend` |
| `EMAIL_HOST_USER` | Conta Gmail do projeto | — |
| `EMAIL_HOST_PASSWORD` | **Senha de app** do Gmail (não a senha normal) | — |
| `DEFAULT_FROM_EMAIL` | Remetente dos e-mails | `Biblioteca FLUI <email-do-projeto@gmail.com>` |
| `SITE_URL` | Endereço do site, usado nos links dos e-mails | `http://127.0.0.1:8000` |

Para gerar uma `SECRET_KEY`:

```bash
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

---

## 🧪 Testes

```bash
python manage.py test
```

Cada regra de negócio nova precisa de pelo menos um teste automatizado. Os e-mails, durante os testes, ficam em `django.core.mail.outbox` em vez de serem enviados. A verificação automática (CI) roda os testes em todo Pull Request.

---

## 🚀 Ambientes e deploy

| Ambiente | Branch | Finalidade |
|---|---|---|
| **Produção** | `main` | Site oficial, usado pelas pessoas de verdade |
| **Homologação** | `develop` | Testes antes de ir para produção, com **dados fictícios** |
| **Local** | branches de tarefa | Desenvolvimento de cada pessoa |

- **Produção:** `https://bibliotecaflui.pythonanywhere.com`
- **Homologação:** `https://fluihomolog.pythonanywhere.com`

Rotina de atualização (detalhes no [`DEPLOY.md`](DEPLOY.md)):

```bash
cd ~/pasta-do-projeto
source .venv/bin/activate
git pull origin develop          # em produção: main
pip install -r requirements.txt
python manage.py migrate
python manage.py collectstatic --noinput
# Depois: aba Web → botão "Reload"
```

⚠️ Em produção, **faça backup do banco antes do `migrate`**. No plano gratuito do PythonAnywhere, o site expira se ninguém renovar em 1 mês.

---

## 🤝 Como contribuir

O fluxo completo está no [`CONTRIBUTING.md`](CONTRIBUTING.md). Resumo:

1. Atualize a `develop` e crie uma branch por tarefa: `tipo/CODIGO-descricao-curta` (ex.: `feat/CAD-01-curso-periodo-aluno`).
2. Faça commits pequenos no padrão *Conventional Commits*: `tipo(escopo): descrição no imperativo (CÓDIGO)`.
3. Rode `python manage.py test` antes de abrir o Pull Request.
4. Abra o PR **para a `develop`**, com `Closes #<número da issue>`, e marque quem revisa.
5. Depois da aprovação de outra pessoa e do CI verde, faça o merge (*Squash and merge*).
6. No fim de cada sprint, com tudo testado na homologação, um PR `develop → main` leva a versão para produção.

Ninguém faz commit direto na `main` ou na `develop`.

---

## 🔒 Segurança e LGPD

- Configurações sensíveis (chaves, senhas, `DEBUG`) ficam em variáveis de ambiente, nunca no código.
- Senhas são guardadas com **hash** pelo sistema de autenticação do Django; nenhum modelo tem campo de senha próprio.
- O portal só exibe ao usuário os dados dele mesmo; formulários usam proteção CSRF e nenhuma requisição `GET` altera dados.
- **Nome, RA, SIAPE e e-mail são dados pessoais protegidos pela LGPD.** A homologação usa somente dados fictícios, e a trilha de auditoria guarda cópias desses dados: o acesso a ela deve ser restrito e documentado.
- O admin é restrito a um grupo "Bibliotecário" com as permissões necessárias.

O resultado da revisão de segurança final ficará em `docs/SEGURANCA.md`.

---

## 📑 Documentação

| Documento | Conteúdo |
|---|---|
| [Issues do FLUI](https://github.com/samuelhsv/sistema-biblioteca-django/issues) | Tarefas e decisões em aberto |
| [`DEPLOY.md`](DEPLOY.md) | Como atualizar a homologação e a produção |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | Padrões de branch, commit e revisão |
| [`docs/ROTEIRO_HOMOLOGACAO.md`](docs/ROTEIRO_HOMOLOGACAO.md) | Checklist de testes em homologação |
| [`docs/FIXTURE.md`](docs/FIXTURE.md) | Dados de exemplo para homologação e desenvolvimento local |
| [`docs/TESTES_EMAIL.md`](docs/TESTES_EMAIL.md) | Como testar o envio de emails |
| `docs/SEGURANCA.md` | Revisão de segurança *(a criar)* |
| `docs/MANUAL_USUARIO.md` | Como usar o portal *(a criar)* |
| `docs/MANUAL_BIBLIOTECARIO.md` | Empréstimo, devolução, renovação, retirada e inventário no admin *(a criar)* |

---

## 👥 Equipe

Projeto estudantil desenvolvido por:

| Pessoa | Frente |
|---|---|
| **[Samuel](https://github.com/samuelhsv)** | Infraestrutura, governança de código, homologação e núcleo da fila de espera |
| **[Lilian Morais Brum](https://github.com/Lilianbrum)** | Cadastro, painel administrativo, auditoria e modelo de reservas |
| **[Geovana Maciel Martins](https://github.com/GeovanaMaciel)** | Organização do quadro, portal (layout e catálogo), inventário e desempenho |
| **Bruna** | Portal (conta do usuário), motor de restrições e revisão de segurança |

---

## 📄 Licença

*(A definir pela equipe e pelo professor.)*

## Auditoria de alterações

Livro, Membro, Empréstimo, Reserva, Categoria e Curso possuem histórico
de criação, alteração e exclusão, disponível no botão Histórico do admin.

Cada registro histórico guarda uma cópia dos dados e a data da operação.
Alterações feitas no admin identificam o usuário autenticado. Operações
fora de uma requisição precisam informar explicitamente o responsável
por meio de `_history_user`; caso contrário, o usuário fica vazio.

O acesso ao histórico segue as permissões dos respectivos modelos no
admin. Contas administrativas devem ser concedidas somente às pessoas
autorizadas pela biblioteca.

O histórico inclui cópias de dados pessoais, como nome, e-mail, telefone,
RA e SIAPE. Atualmente não há exclusão automática desses registros.
O prazo de retenção e o procedimento de descarte ainda precisam ser
definidos pela biblioteca antes do uso em produção.

Após aplicar as migrações, o histórico inicial dos registros existentes
pode ser criado com:

    python manage.py populate_history --auto

Esse comando registra o estado atual e não recupera alterações anteriores.

Operações com QuerySet.update(), bulk_create() e SQL direto não geram
histórico automaticamente. Alterações na relação de autores de um livro
também não são acompanhadas nesta implementação.
