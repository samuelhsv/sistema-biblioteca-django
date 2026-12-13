# Manual do bibliotecário

Este manual explica as tarefas de circulação e inventário feitas pelo painel
administrativo da Biblioteca FLUI.

## Acessar o painel

1. Para o trabalho normal, abra o painel de produção:
   `https://bibliotecaflui.pythonanywhere.com/admin/`.
2. Use o painel de homologação
   (`https://fluihomolog.pythonanywhere.com/admin/`) somente para testes e
   treinamento com dados fictícios.
3. Entre com sua própria conta autorizada do grupo **Bibliotecário**. A equipe
   mantém a referência de acesso à produção no gerenciador de senhas, em
   **Projeto Biblioteca / 03 - Produção**. Não copie a senha para este manual,
   não a compartilhe e não use uma conta superusuária para tarefas de rotina.
4. No painel, use as seções **Biblioteca Comunitária FLUI**, **Reservas** e
   **Inventário**. As opções disponíveis dependem das permissões da sua conta.

## Consultar livros e membros

1. Abra **Livros** ou **Membros** no painel.
2. Use a busca no alto da lista para localizar por título, nome, RA ou SIAPE.
3. Use os filtros à direita para restringir a lista por categoria, disponibilidade,
   tipo de membro ou situação.
4. Abra um registro pelo título ou nome para consultar seus dados.

O indicador de situação do membro mostra se há empréstimo atrasado ou pendente.
Resolva a devolução antes de registrar um novo empréstimo para esse membro.

## Registrar um empréstimo

1. Em **Biblioteca Comunitária FLUI**, abra **Empréstimos**.
2. Clique em **Adicionar empréstimo**.
3. No campo **Membro**, pesquise e selecione a pessoa cadastrada.
4. No campo **Livro**, pesquise e selecione o livro disponível.
5. Clique em **Salvar**.

O sistema registra a data do empréstimo e calcula o prazo inicial pelo perfil:
14 dias para aluno, 28 para professor e 7 para outros perfis. O exemplar disponível
é descontado do estoque. Se o membro tiver pendência ou não houver exemplar
livre para empréstimo, o sistema recusa o registro e mostra o motivo.

## Registrar uma devolução

1. Abra **Empréstimos** e localize o registro ativo pelo nome do membro, título
   ou status.
2. Marque a caixa ao lado do empréstimo. Selecione somente os itens que foram
   devolvidos.
3. No menu **Ação**, escolha **Marcar como devolvido** e clique em **Executar**.
4. Confira a mensagem de confirmação e o status **Devolvido** na lista.

A data de devolução fica registrada e o exemplar volta ao estoque. Se houver uma
fila de reservas, o sistema poderá liberar o exemplar para a próxima pessoa e
enviar o aviso por e-mail.

## Renovar empréstimos

1. Em **Empréstimos**, marque os registros que deseja renovar.
2. No menu **Ação**, escolha **Renovar empréstimos selecionados** e clique em
   **Executar**.
3. Leia as mensagens: o painel informa quantos empréstimos foram renovados e
   explica os que não puderam ser renovados.

A renovação é permitida para empréstimos ativos, sem pendências do membro e sem
pessoas aguardando na fila daquele livro. O prazo total não passa de 30 dias a
partir do empréstimo original. Empréstimos devolvidos ou atrasados não são
renovados por essa ação.

## Atender reservas e registrar retirada

1. Abra **Reservas** no painel e localize as reservas pelo membro, livro ou
   situação.
2. Uma reserva **Aguardando retirada** tem prazo e pode ter aviso por e-mail
   registrado na própria lista.
3. Quando a pessoa vier buscar o livro, marque a reserva correspondente.
4. No menu **Ação**, escolha **Registrar retirada (criar empréstimo)** e clique
   em **Executar**.
5. Confira a mensagem e verifique o novo empréstimo na lista **Empréstimos**.

Essa ação conclui a reserva e cria o empréstimo. Se a reserva não estiver
aguardando retirada, tiver vencido ou faltar permissão para criar empréstimos,
o painel informa o problema e não conclui aquela retirada.

### Processar reservas vencidas

Reservas vencidas são processadas pela rotina diária ou pela ação explícita do
admin; apenas abrir uma página não altera reservas.

1. Na lista **Reservas**, marque uma reserva para habilitar o menu de ações.
2. Escolha **Processar reservas vencidas agora** e clique em **Executar**.
3. Leia a mensagem com a quantidade processada. A rotina pode liberar vagas para
   as próximas pessoas da fila e enviar os avisos correspondentes.

Essa ação processa todas as reservas vencidas, não apenas a linha marcada. Se a
lista estiver vazia ou a ação não estiver disponível, avise a pessoa responsável
pelo sistema para executar `python manage.py rotinas_diarias` no ambiente correto.

## Fazer uma conferência de inventário

1. Em **Inventário**, abra **Conferências** e clique em **Adicionar conferência**.
2. Salve o formulário. O sistema registra a pessoa responsável e a data de início.
3. Na lista, marque a conferência criada. No menu **Ação**, escolha **Gerar itens
   a partir do acervo** e clique em **Executar**.
4. Abra a conferência novamente. Na seção de itens, conte os exemplares
   disponíveis no acervo físico e preencha **Quantidade encontrada**. O sistema
   compara essa contagem com a quantidade disponível registrada, sem incluir
   exemplares emprestados.
5. Salve. A coluna **Diferença** mostra quantidade encontrada menos quantidade
   esperada. Valor negativo indica que foram encontrados menos exemplares
   disponíveis; valor positivo indica mais.
6. Na lista de conferências, abra **Ver relatório** para revisar divergências e
   livros ainda não conferidos.
7. Depois da revisão, marque **Finalizada** na conferência e salve. Uma conferência
   finalizada não permite alterar ou acrescentar itens.

Os itens são gerados com a quantidade disponível registrada no sistema naquele
momento. Faça a contagem física e investigue divergências antes de finalizar;
este relatório não altera automaticamente o estoque dos livros.

## Boas práticas

- Confira membro, livro, status e quantidade antes de usar uma ação em lote.
- Selecione somente os registros correspondentes à tarefa. A ação de processar
  reservas vencidas é uma exceção: ela processa todas as vencidas.
- Não apague registros para corrigir erros. Peça orientação à pessoa responsável
  pelo sistema e informe o identificador do registro.
- Não inclua dados pessoais reais em materiais compartilhados. Para treinamento
  e apresentação, use os dados fictícios de homologação.
