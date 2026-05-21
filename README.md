# 🤖 Bot Clínica Saúde+ — Bacabal/MA

Stack: Python + Flask + Evolution API + GPT-4o + PostgreSQL

## 📁 Estrutura

```
clinica-python/
├── bot_clinica.py       ← Arquivo principal do bot
├── send_sandeco.py      ← Envia mensagens via Evolution API
├── message_sandeco.py   ← Interpreta mensagens recebidas
├── .env                 ← Suas credenciais
└── requirements.txt     ← Dependências
```

## 🐳 Pré-requisito: evolution-docker rodando

O bot usa o **PostgreSQL do evolution-docker**. Certifique-se de que ele está no ar:

```bash
cd evolution-docker
docker compose up -d
```

A porta do PostgreSQL deve estar exposta. Se não estiver, adicione ao serviço `postgres` no `docker-compose.yml`:

```yaml
ports:
  - "5432:5432"
```

## 🚀 Como rodar

```bash
# 1. Instala as dependências
pip install -r requirements.txt

# 2. Edita o .env com sua chave da OpenAI
# OPENAI_API_KEY=sk-...

# 3. Roda o bot (as tabelas são criadas automaticamente)
python bot_clinica.py
```

## 🗄️ Banco de dados

Usa o PostgreSQL do evolution-docker:
- Host: localhost
- Porta: 5432
- Banco: evolution_db
- Usuário: root
- Tabelas criadas automaticamente: clinica_pacientes, clinica_agendamentos, clinica_mensagens

> As tabelas têm prefixo `clinica_` para não conflitar com as tabelas da Evolution API.

## 🔗 Configurar Webhook na Evolution API

```powershell
$body = '{"webhook":{"enabled":true,"url":"http://SEU_IP_LOCAL:5000/messages-upsert","webhookByEvents":false,"webhookBase64":false,"events":["MESSAGES_UPSERT"]}}'
Invoke-RestMethod -Method POST `
  -Uri "http://localhost:8081/webhook/set/NOME_DA_INSTANCIA" `
  -Headers @{"apikey"="chicocapial"} `
  -ContentType "application/json" `
  -Body $body
```

## 🔄 Fluxo

```
Paciente manda mensagem no WhatsApp
        ↓
Evolution API chama webhook (POST /messages-upsert)
        ↓
MessageSandeco interpreta a mensagem
        ↓
GPT-4o processa e responde
        ↓
Se detectar AGENDAR: → salva no PostgreSQL (evolution_db)
        ↓
SendSandeco envia resposta pro WhatsApp
```
