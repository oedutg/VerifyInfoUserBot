# VerifyInfoUserBot

Bot de moderação de perfis do Telegram, inspirado no SangMata, para hospedagem própria. Implementação independente em Python com Aiogram 3, PostgreSQL e Telegram Bot API Local.

## Versão 0.2 — desenvolvimento

- Registra mudanças de nome, sobrenome e username observadas em mensagens de grupos habilitados.
- Participação voluntária por grupo; /monitor on não inscreve membros automaticamente.
- Notifica alterações somente no próprio grupo, com intervalo mínimo de cinco minutos.
- Histórico próprio em conversa privada, com exportação TXT.
- Administradores controlam a ativação do grupo e o idioma.
- Português, inglês e espanhol.
- Retenção configurável, exclusão de dados e webhook autenticado.
- Sem pesquisa global de pessoas, scraping ou contas pessoais.

## Instalação

Requer Python 3.11+, PostgreSQL e servidor oficial Telegram Bot API em modo local. Consulte https://github.com/tdlib/telegram-bot-api para instalar a API. Use um usuário PostgreSQL dedicado, com banco próprio; não exponha PostgreSQL, a Bot API nem o webhook na internet.

```sh
git clone https://github.com/oedutg/VerifyInfoUserBot.git
cd VerifyInfoUserBot
python3 -m venv venv
. venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
chmod 600 .env
```

Edite .env localmente: token do seu bot, URL do banco, e segredo aleatório (por exemplo, `python -c "import secrets; print(secrets.token_urlsafe(32))"`). Nunca publique credenciais. Inicie a Bot API com --local e bind em 127.0.0.1:8081, usando suas próprias credenciais API ID/API HASH.

```sh
python -m app check-db
python -m app serve
```

Em outro terminal, verifique `curl http://127.0.0.1:8080/health`. Para um bot existente, coordene a desativação do serviço anterior e o logout da API pública antes de iniciar a sessão do bot na API local. Não faça isso em uma instância de produção ainda em uso. Só então execute:

```sh
python -m app activate --confirm
```

O webhook usa 200 conexões por padrão, pool PostgreSQL de 10 e concorrência de 20 handlers. O servidor não registra ou altera o webhook automaticamente no startup.

## Comandos

| Comando | Uso |
| --- | --- |
| /start | Ajuda no privado |
| /monitor on ou off | Ativação administrativa em grupo; off exclui dados do grupo |
| /lang pt, en ou es | Idioma do grupo (administrador) |
| /participar ou /optin | Participar voluntariamente no grupo |
| /sair ou /optout | Excluir os próprios registros deste grupo |
| /history ou /historico | Ver o próprio histórico no privado |
| /export ou /exportar | Exportar o próprio histórico no privado |
| /forget ou /esquecer | Excluir os próprios dados de todos os grupos |
| /privacy ou /privacidade | Informações sobre privacidade |

Para observar mensagens comuns, adicione o bot como administrador ou desative o modo de privacidade no BotFather, respeitando as permissões do grupo. As alterações são observadas quando o usuário envia mensagens; não são notificações instantâneas de alteração de perfil.

## Interface 0.2

Menu privado com botões, histórico paginado, seleção de idioma persistente, confirmação de exclusão e configurações administrativas via /settings e /alerts on|off. Use python -m app status para consultar o webhook. Após atualizar, reinicie o processo Python e execute python -m app activate --confirm para incluir callback_query nos updates autorizados. Não é necessário reiniciar a Bot API local.

## Em desenvolvimento

Detecção de foto, Mini App, importador do Serverless, Supervisor e testes reais com Telegram ainda não integrados nesta revisão. O banco antigo não identifica os grupos de origem; sua migração precisa preservar essa limitação. Não use dados reais em testes ou publique backups. A entrega de notificações não possui fila persistente. Mantenha backups privados, principalmente em VPS temporárias.

Código disponibilizado sob licença MIT.
