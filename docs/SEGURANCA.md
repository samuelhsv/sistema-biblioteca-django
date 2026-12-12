# Revisão de segurança (SEG-02)

Revisão do código e das instruções de deploy. A verificação de homologação exige
acesso ao PythonAnywhere e deve ser registrada abaixo antes da entrega.

## Resultado por item

| Item | Resultado | Evidência / ação necessária |
|---|---|---|
| `manage.py check --deploy` em homologação | Check local sem erros; HML pendente | Com `DEBUG=False` e chave fictícia local, o check não apontou erros e exibiu apenas `security.W005` (HSTS para subdomínios) e `security.W021` (preload). Esses avisos ficam intencionais até confirmar o escopo DNS/HTTPS e decidir explicitamente por preload. Executar também com o `.env` real de HML. |
| Isolamento entre membros | Implementado e coberto por testes | Renovação e cancelamento já filtram pelo membro autenticado; `test_seg02.py` cobre tentativas cruzadas, conta e acesso ao admin. |
| POST com CSRF e GET sem escrita | Revisado no código | Todos os formulários POST encontrados incluem `{% csrf_token %}`. Processamento de reservas vencidas saiu das páginas GET do portal e da lista do admin; ocorre pela rotina/ação explícita. Testes cobrem o GET e POST sem token. |
| Admin / grupo Bibliotecário | Grupo configurável | `python manage.py configurar_grupo_bibliotecario` concede somente visualizar, adicionar e alterar livros, autores, categorias, cursos, membros, empréstimos, reservas e inventário; não concede exclusão, usuários, grupos nem superusuário. Atribua `is_staff` e o grupo apenas às pessoas autorizadas. |
| Senhas | Configuração ativa | Validadores nativos de similaridade, tamanho mínimo, senha comum e numérica em `settings.py`; teste confirma armazenamento com hash verificável. No HML, inspecionar somente o prefixo PBKDF2/Argon2, nunca a senha. |
| Segredos no histórico Git | Não verificável nesta cópia | O ZIP disponibilizado não inclui `.git`; histórico não foi auditado. Executar busca de segredos no histórico completo antes da entrega. `.env` está no `.gitignore`; nunca versionar credenciais. Se houver vazamento, rotacionar o segredo afetado e invalidar sessões/chaves derivadas. |
| Backups | Procedimento documentado | Deploy de produção copia SQLite antes de atualizar. Baixar cópia semanal para armazenamento institucional fora do servidor; validar restauração periodicamente. Homologação usa dados descartáveis. |
| LGPD / acesso ao admin | Ação operacional pendente | Manter apenas nome, identificadores e contato necessários ao empréstimo. Não copiar dados reais para HML. Registrar no inventário operacional os nomes das contas com `is_staff`, função, responsável e data da última revisão. |
| Dependências / Dependabot | Configurado | Django atualizado para a versão de correção `6.0.11` e `.github/dependabot.yml` solicita atualizações semanais de Python e GitHub Actions. Ativar também **Dependabot alerts** e **Dependabot security updates** em Settings → Security → Code security and analysis. |

## Checklist de entrega em homologação

- [ ] Atualizar HML e conferir o SHA/branch implantado.
- [ ] Rodar `python manage.py check --deploy`; corrigir todos os avisos aplicáveis e colar a saída final no registro de entrega.
- [ ] Com duas contas de membro de teste, tentar IDs cruzados de renovação, cancelamento e conta; esperar 404/403 e confirmar que os dados não mudaram.
- [ ] Conferir `/admin/`: conta comum é redirecionada/negada; bibliotecário acessa somente módulos e ações previstos.
- [ ] Confirmar HTTPS, cookies `Secure` e ausência de redirecionamento em loop no domínio PythonAnywhere. O deploy também deve forçar HTTPS no painel da hospedagem.
- [ ] Confirmar hash de senha no banco de HML sem copiar senha ou hash completo para o relatório.
- [ ] Conferir que HML usa somente fixtures/dados fictícios.
- [ ] Registrar nomes das contas administrativas autorizadas no inventário operacional protegido.
- [ ] Confirmar backup pré-deploy e cópia semanal externa; testar restauração em cópia isolada.
- [ ] Ativar alertas de segurança e atualizações do Dependabot no GitHub.

## Comandos

Na raiz `myproject/`:

```bash
python manage.py check --deploy
python manage.py test biblioteca.test_seg02
python manage.py configurar_grupo_bibliotecario
```

O último comando é idempotente. Execute após as migrações e antes de atribuir
usuários ao grupo. Não conceda `is_superuser` a bibliotecários.
