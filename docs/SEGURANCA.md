# Revisão de segurança (SEG-02)

Revisão do código e das instruções de deploy. A verificação de homologação exige
acesso ao PythonAnywhere e deve ser registrada abaixo antes da entrega.

## Resultado por item

| Item | Resultado | Evidência / ação necessária |
|---|---|---|
| `manage.py check --deploy` em homologação | Branch SEG-02 verificada; dois avisos HSTS | HML está na branch `codex/seg-02-revisao-seguranca`, commit `6e6b230`. Com o `.env` de HML carregado, o check não apontou erros. Restaram `security.W005` (HSTS para subdomínios) e `security.W021` (preload). Force HTTPS está ligado no PythonAnywhere; após Reload, o site abriu por HTTPS e a conta B autenticou normalmente. Não ativar subdomínios/preload sem confirmar o escopo de todos os subdomínios e a política de preload. |
| Isolamento entre membros | Testes automatizados aprovados; visibilidade HML aprovada | Renovação e cancelamento filtram pelo membro autenticado; testes automatizados cobrem tentativas cruzadas. Em HML, `seg02_membro_a` foi negado em `/admin/` e Minha conta não mostrou a reserva de “Teste de homologação” criada por `seg02_membro_b`. No catálogo, A viu apenas o estoque agregado, sem a identidade de B. B liberou a reserva; A voltou a ver o exemplar disponível. A rota de detalhes voltou a funcionar após atualizar `develop`. |
| POST com CSRF e GET sem escrita | Revisado no código | Todos os formulários POST encontrados incluem `{% csrf_token %}`. Processamento de reservas vencidas saiu das páginas GET do portal e da lista do admin; ocorre pela rotina/ação explícita. Testes cobrem o GET e POST sem token. |
| Admin / grupo Bibliotecário | Grupo e acesso limitado verificados em HML | `python manage.py configurar_grupo_bibliotecario` concedeu 27 permissões de visualizar/adicionar/alterar aos modelos operacionais, sem exclusão, usuários, grupos ou superusuário. A conta admin de teste é superusuária; `seg02_membro_a`, sem staff/superuser, recebeu acesso negado em `/admin/`. A conta separada `seg02_bibliotecario` foi marcada como staff, permaneceu sem superusuário, recebeu o grupo Bibliotecário e entrou no admin. Na conferência visual, Usuários e Grupos não aparecem no painel dessa conta. |
| Senhas | Configuração ativa; hash confirmado em HML | Validadores nativos de similaridade, tamanho mínimo, senha comum e numérica em `settings.py`; teste automatizado confirma armazenamento com hash verificável. Em HML, `seg02_bibliotecario` está armazenado com `pbkdf2_sha256`. Nenhuma senha ou hash completo foi copiado para o relatório. |
| Segredos no histórico Git | Chaves de HML e produção rotacionadas | A varredura local dos objetos históricos encontrou uma `SECRET_KEY` Django fixa em versões antigas de `settings.py`; não é possível confirmar se foi usada em produção. A documentação identifica `bibliotecaflui.pythonanywhere.com` na conta `bibliotecaflui`; o painel informa que o site expirou (0 visitas este mês; 49 no anterior). As chaves de HML e produção foram trocadas separadamente por `get_random_secret_key()`; a verificação de produção confirmou que o Django lê a chave do `.env`. O site de produção permaneceu expirado, sem Reload. A troca invalida sessões antigas. `.env` está no `.gitignore`; `myproject/.env.example` contém um placeholder, sem chave utilizável. |
| Backups | Cópia antes de cada deploy documentada; cópia semanal externa adiada | Samuel autorizou adiar a cópia semanal para fora do servidor. O destino externo ainda precisa ser definido; não se afirma que existam cópias externas ou restauração testada. O procedimento pré-deploy mantém a cópia local antes do `git pull`. |
| LGPD / acesso ao admin | HML confirmado com dados fictícios; inventário de acesso registrado | A responsável confirmou que os registros de HML são fictícios; o sistema ainda está em desenvolvimento e sem uso operacional por leitores. Em 2026-12-13: `Lilianbrum` é da equipe de desenvolvimento e está ativa como superusuária; `fluihomolog` é a conta administrativa de HML e está ativa como superusuária; `seg02_bibliotecario` foi criada pela responsável para teste, está ativa como staff sem superusuário e pertence ao grupo Bibliotecário. |
| Dependências / Dependabot | Correções testadas em SEG-02; alertas restantes registrados para acompanhamento | Em HML, `pip list --outdated` listou `asgiref` 3.11.1→3.13.0, Django 6.0.11→6.1.4, Pillow 12.2.0→13.0.0, pip 24.3.1→26.3.1 e sqlparse 0.5.5→0.6.1. Django 6.0.11 é o patch mais recente da série 6.0; 6.1.4 é outra série e requer atualização planejada e testes de compatibilidade. Samuel confirmou que **Dependabot alerts** foram ativados. A automação semanal de pull requests e **Dependabot security updates** não fazem parte desta issue e não foram ativados. Após o push de `02df452`, GitHub reportou 152 registros de alerta na branch padrão: 12 críticos, 78 altos, 60 moderados e 2 baixos. A captura de `requirements-dev.txt` em `develop` mostra `-r requirements.txt`, duplicando alertas nos dois manifestos. `develop` fixa Django 6.0.6 e Pillow 12.2.0; SEG-02 atualiza para Django 6.0.11 e Pillow 13.0.0. Os seis alertas críticos distintos vistos na primeira triagem (cinco Pillow e um Django) são corrigidos na branch SEG-02. Os 195 testes passaram localmente e em HML; após Reload, a página abriu normalmente. Os alertas restantes da branch padrão foram registrados para acompanhamento separado; não foram individualmente triados nesta issue. |

## Checklist de entrega em homologação

- [x] Atualizar HML e conferir o SHA/branch implantado (`codex/seg-02-revisao-seguranca`, `6e6b230`).
- [x] Rodar `python manage.py check --deploy` em HML; nenhum erro, dois avisos HSTS (`W005` e `W021`) registrados. Decidir sobre subdomínios/preload somente após confirmar o escopo do domínio.
- [x] Confirmar isolamento entre membros: testes automatizados verificam que A não renova nem cancela registros de B (404, sem alteração) e não vê dados de B na conta; a separação também foi observada em HML.
- [x] Conferir `/admin/`: conta comum é negada; bibliotecário entra e não vê Usuários/Grupos.
- [x] Confirmar HTTPS, cookies `Secure` e ausência de redirecionamento em loop em HML. `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE` e `SECURE_SSL_REDIRECT` retornaram `True`; Force HTTPS está ligado no PythonAnywhere e o site abriu sem loop.
- [x] Confirmar hash de senha no banco de HML sem copiar senha ou hash completo para o relatório (`pbkdf2_sha256`).
- [x] Confirmar que HML usa somente dados fictícios (confirmado pela responsável).
- [x] Listar as contas administrativas de HML e suas permissões (ver resultado registrado acima).
- [x] Confirmar função das contas administrativas de HML: desenvolvimento (`Lilianbrum`), administração da HML (`fluihomolog`) e conta temporária de teste (`seg02_bibliotecario`).
- [x] Backups fora do escopo desta entrega por autorização de Samuel (exceção registrada; rotina não verificada).
- [x] Administrador do repositório ativou Dependabot alerts (confirmação de Samuel); automações de atualização semanal e security updates ficaram fora do escopo.
- [x] Rotacionar a `SECRET_KEY` de HML e produção após a possível exposição histórica.
- [x] Confirmar que `myproject/.env.example` contém somente placeholder.
- [x] Executar `python -m pip list --outdated` em HML e registrar o resultado; upgrades de série principal ficam sujeitos a revisão e testes.
- [x] Atualizar Pillow para 13.0.0 e validar localmente; `python manage.py test` passou (195 testes) com Pillow 13.0.0.
- [x] Atualizar HML para Pillow 13.0.0, executar os 195 testes e confirmar que a página abre após Reload.
- [x] Registrar os alertas restantes da branch padrão como acompanhamento separado; a remediação integral dos 152 registros não faz parte do escopo definido para SEG-02.

## Comandos

Na raiz `myproject/`:

```bash
python manage.py check --deploy
python manage.py test biblioteca.test_seg02
python manage.py configurar_grupo_bibliotecario
```

O último comando é idempotente. Execute após as migrações e antes de atribuir
usuários ao grupo. Não conceda `is_superuser` a bibliotecários.
