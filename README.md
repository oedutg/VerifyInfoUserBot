# VerifyInfoUserBot

Bot de moderação de perfis do Telegram, inspirado no SangMata. Python, Aiogram 3, PostgreSQL e Bot API Local.

## Versão 0.7 — desenvolvimento

- Adicionar o bot a um grupo inicia a verificação automaticamente, após o aviso de monitoramento. Não há comandos públicos de ativação, pausa ou exclusão.
- A primeira mensagem comum de uma conta cria uma referência dos campos visíveis (nome, sobrenome e username); observações posteriores comparam a última referência ao vivo, inclusive entre grupos. Bots e remetentes anônimos não são monitorados. Não há varredura de membros, coleta de mensagens privadas ou pesquisa global de pessoas.
- Cada alteração observada gera aviso uma única vez no grupo da detecção, sem intervalo artificial, se os alertas do grupo estiverem ativos. Updates repetidos ou antigos não geram novos registros. Os avisos são enviados apenas no grupo de origem e o histórico pessoal fica no privado. Os registros são atribuídos ao grupo da detecção; os avisos exibem os valores anteriores e atuais dos campos visíveis observados ao vivo. A verificação de fotos já autorizada em versões anteriores é preservada; não são feitas novas ativações automáticas de foto.
- O bot informa como contatar a administração sobre dados. A exclusão administrativa impede nova coleta da conta (mantendo apenas o ID necessário à exclusão), e exclusões e pedidos pendentes de versões anteriores são respeitados.
- Menus independentes de início, histórico, idioma, ajuda, privacidade, configurações do grupo e administração. Idiomas: português, inglês e espanhol.
- A Mini App usa autenticação de initData e histórico do titular. Sem armazenamento de imagens.

## Instalação

Requer Python 3.11+, PostgreSQL e Telegram Bot API em modo local. API e banco devem escutar apenas em localhost.

```sh
git clone https://github.com/oedutg/VerifyInfoUserBot.git
cd VerifyInfoUserBot
python3 -m venv venv
. venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
chmod 600 .env
```

Configure localmente BOT_TOKEN, DATABASE_URL, WEBHOOK_SECRET e ADMIN_IDS (IDs numéricos, separados por vírgula). Configure SUPPORT_URL para um canal de contato com o responsável. Nunca publique credenciais. Inicie a Bot API com --local em 127.0.0.1:8081.

```sh
python -m app check-db
python -m app serve
```

Verifique /health em 127.0.0.1:8080. Em uma instalação nova ou migração coordenada, registre o webhook local com `python -m app activate --confirm`. Após atualizar uma instalação já ativa, reinicie apenas o processo Python; consulte `python -m app status` e reative se os callbacks ainda não estiverem habilitados. Sem long polling. 200 conexões HTTP/webhook, 20 handlers concorrentes, pool de 10 conexões.

## Comandos

| Comando | Uso |
| --- | --- |
| /start | Menu inicial |
| /historico ou /history | Histórico pessoal no privado |
| /exportar ou /export | Exportação TXT |
| /idioma ou /lang | Idioma |
| /privacidade ou /privacy | Política de dados |
| /settings | Idioma dos alertas (administradores do grupo) |
| /admin | Painel privado dos responsáveis |
| /ping | Resposta simples pública; diagnóstico completo somente para ADMIN_IDS no privado |
| /admin apagar ID | Exclusão administrativa confirmada |

O bot precisa receber mensagens comuns: use permissões administrativas adequadas ou configure o modo de privacidade no BotFather. A verificação é baseada em observações, não em eventos instantâneos de alteração do perfil. Remover o bot de um grupo interrompe novas observações, sem apagar registros.

## Mini App e testes

Execute `python -m app mini` em localhost:8082; exponha apenas essa porta via HTTPS e configure MINI_APP_URL. A autenticação expira após 10 minutos. O histórico é paginado e a exportação TXT contém até 5.000 alterações recentes.

```sh
python -m compileall -q app tests
python -m unittest discover -s tests -v
```

A retenção é revisada pelo operador em /admin conforme RETENTION_DAYS, sem exclusão automática dos históricos. O operador deve tratar solicitações de privacidade adequadamente e manter backups privados. A supervisão dos processos, testes de integração e fila persistente de alertas permanecem pendentes. O histórico legado não contém identificação de grupo e não deve ser atribuído a grupos arbitrários.

Licença MIT.

## Canal de informações (Force Sub)

Configure FORCE_SUB_CHANNEL com @username público ou ID numérico -100...; para um canal privado, configure FORCE_SUB_URL com o convite https://t.me/+... . Adicione o bot como administrador do canal. Sem FORCE_SUB_CHANNEL, o recurso fica desabilitado. O /start e a navegação para o menu principal consultam getChatMember e oferecem os botões de inscrição e verificação. Não há armazenamento de lista de inscritos; a inscrição é consultada novamente a cada entrada no menu. Falhas de API não são interpretadas como ausência de inscrição. O /admin, o monitoramento de grupos, as informações de privacidade, o idioma e a consulta/exportação dos próprios dados continuam acessíveis, incluindo o acesso direto à Mini App já autenticada. Isso evita condicionar direitos sobre dados à inscrição em um canal. O botão da Mini App no menu principal só é exibido após liberação do menu.

## Importação Serverless

Com os três JSONs privados fora do repositório, execute `python -m app.legacy_import /root/SangMata-Backup` para validar, e repita com `--apply` após backup do PostgreSQL. A importação é única e transacional, preserva preferências existentes e exclusões, guarda perfis e históricos legados separadamente sem grupo de origem e sem identificadores de fotos. Grupos importados não são ativados até nova observação com aviso. Nenhuma mensagem é enviada pelo importador. O arquivo antigo deve permanecer protegido. O histórico privado inclui o legado e a exclusão administrativa e revisão de retenção também o abrangem.

## Interface rich

Menus privados e administrativos, histórico e configuração do grupo usam sendRichMessage e editMessageText com Rich HTML, com fallback HTML convencional em caso de rejeição explícita. Botões inline usam cores nativas; alertas de alteração preservam a formatação validada e têm botão verde de adicionar ao grupo. Suporte: https://t.me/oedutg (configurável por SUPPORT_URL). O botão da Mini App foi ocultado; seu código permanece inativo se o serviço não for iniciado. Requer Aiogram 3.29 ou posterior.

## Horários

Notificações usam o idioma do grupo; histórico pessoal e exportação TXT usam o idioma escolhido pelo titular. Os fusos regionais padrão são America/Sao_Paulo (pt), America/New_York (en) e Europe/Madrid (es), com horário de verão conforme a base IANA. A exibição contém somente a data e a hora local, sem sufixo UTC. Idioma não identifica a localização do usuário. Os timestamps no PostgreSQL permanecem inalterados, inclusive no histórico importado.

O /ping consulta Bot API (getMe sem cache), PostgreSQL e configuração do webhook a cada chamada administrativa, com timeout de cinco segundos por consulta. Exibe latência das consultas, duração do diagnóstico antes do envio, uptime do processo e totais agregados. A fila pendente não comprova falha de entrega; o webhook configurado não comprova entrega de todos os alertas. A última observação indica tempo decorrido desde a atividade registrada mais recente. Não altera registros e não depende de Force Sub.

## v0.7

Comandos /id, /myinfo (privado), /chatinfo, /status, /admins, /stats (administradores do grupo ou dono no privado), /version, /checkadmin (resposta a mensagem no grupo; verifica cargo real, não acusa por semelhança de nome), /backup e /broadcast (dono no privado). /settings tem filtros dos tipos de alerta e adesão explícita a comunicados. Os filtros alteram somente notificações, não o histórico. O broadcast exige confirmação, envia apenas a grupos ativos inscritos e interrompe a tentativa em flood limit; não é uma fila persistente de comunicados. Não envia mensagens privadas em massa.

Fila transacional de avisos: histórico e fila são gravados juntos. O worker respeita exclusões, configurações e remoção de perfis, usa retentativas limitadas e expira avisos após 24h. Erros de envio e totais em /stats. Entrega é pelo menos uma vez em falhas ambíguas (duplicatas podem ocorrer). Não há garantia de entrega de mensagens que o Telegram não enviou ao bot. Atualização cria as novas tabelas automaticamente na inicialização.

/backup cria um arquivo PostgreSQL custom em diretório privado, valida catálogo com pg_restore e informa apenas o nome do arquivo; não envia o banco ao Telegram. BACKUP_INTERVAL_HOURS=24 habilita backup diário; padrão desativado. BACKUP_DIR pode apontar a um volume externo previamente montado e verificado pelo operador; sem isso o backup é local. Não há remoção automática de backups: revisar retenção, espaço e exclusões antes de restaurar. Não há destino externo configurado automaticamente.

/ping também exibe quantidade de alertas na fila, entregues, falhas, retentativas e tempo médio de envio confirmado. /admins limita a exibição aos primeiros 20 administradores não anônimos. O comando /checkadmin confirma apenas o cargo real de quem enviou a mensagem respondida; não realiza classificação automática de suspeitos por nome.

## Menu nativo de comandos

O bot registra comandos com setMyCommands ao iniciar, em português, inglês e espanhol, com escopos separados para privado, grupos e administradores. Preferências salvas de idioma são reaplicadas aos escopos de cada chat e atualizadas na troca de idioma. /help e o botão Como funciona usam o mesmo catálogo; ajuda disponível sem Force Sub. Os nomes dos comandos são estáveis, as descrições são traduzidas. Comandos internos aparecem apenas nos escopos pertinentes e continuam protegidos nos handlers. A sincronização inicial pode levar algum tempo e o cliente Telegram pode manter cache temporário.

## Comparação entre grupos

Nome, sobrenome e username são comparados com a observação mais recente de perfis ativos ao vivo, ordenada por data e update_id. O lock por usuário impede duplicação entre grupos concorrentes. O aviso é enfileirado apenas no grupo que detectou a alteração; outros grupos apenas atualizam a referência local ao observar o mesmo estado. Os valores anteriores e atuais dos campos visíveis são exibidos no aviso, mesmo se a referência anterior foi observada em outro grupo monitorado; o histórico pessoal preserva a alteração completa. Entradas antigas da fila cujo valor anterior foi omitido continuam sem esse valor, sem reconstrução retrospectiva. Arquivos legados não entram na comparação. Grupos recebem um aviso de monitoramento atualizado antes da próxima observação, sem apagar perfis ou históricos. A verificação de foto permanece com as autorizações e referências locais anteriores. Não há consulta ativa de membros nem envio retroativo de alertas.

O estado notice_sent é persistido no PostgreSQL. Reiniciar serve/nohup não redefine avisos já confirmados; as duas migrações de transparência anteriores são executadas uma única vez. Mudanças de cargo do bot não invalidam uma confirmação em andamento: o envio usa uma geração de participação que muda somente na entrada/saída. Avisos pendentes continuam sendo tentados na próxima atividade do grupo. Se o processo cair após o Telegram aceitar a mensagem e antes de confirmar no banco, uma repetição ainda é possível; a Bot API não fornece chave de idempotência para sendMessage.
