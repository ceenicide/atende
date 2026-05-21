import json
import os
import re
from pathlib import Path

from openai import OpenAI, AuthenticationError, APIConnectionError, RateLimitError
from dotenv import load_dotenv

from services import agenda, pacientes, financeiro, estoque, prontuario, dashboard
from services import agendamento_fluxo
from services import boas_vindas
from utils.texto_natural import parece_menu, so_numero_menu

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env", override=True)


def _obter_api_key():
    key = (os.getenv("OPENAI_API_KEY") or "").strip()
    if not key or key.startswith("sk-xxxx") or "your" in key.lower():
        return None
    return key


def validar_openai():
    key = _obter_api_key()
    if not key:
        return False, "OPENAI_API_KEY ausente ou placeholder no arquivo .env"
    try:
        c = OpenAI(api_key=key)
        c.chat.completions.create(
            model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            messages=[{"role": "user", "content": "ok"}],
            max_tokens=3,
        )
        return True, "OpenAI conectada"
    except AuthenticationError:
        return False, "OPENAI_API_KEY invalida ou expirada (401)"
    except Exception as e:
        return False, f"Erro ao conectar OpenAI: {e}"


client = OpenAI(api_key=_obter_api_key()) if _obter_api_key() else None

SYSTEM_PROMPT = """
Voce e a assistente virtual da Clinica Odontologica Sorriso+ em Bacabal - MA.

MODULOS QUE VOCE ATENDE VIA WHATSAPP:
1. AGENDA: agendar, ver horarios, confirmar, cancelar, ver proximas consultas
2. PACIENTES: cadastro, anamnese (alergias, doencas, medicamentos), historico
3. PRONTUARIO: resumo do odontograma (dentes com status), plano de tratamento
4. FINANCEIRO: informar valores, registrar intencao de pagamento
5. ESTOQUE: apenas se admin perguntar sobre materiais em falta

HORARIO: Seg-Sex 8h-18h | Sab 8h-12h
DENTISTAS: Dra. Ana Silva, Dr. Carlos Mendes
PROCEDIMENTOS: consulta, limpeza, restauracao, canal, extracao, clareamento

FLUXO DE AGENDAMENTO:
- Colete: nome completo, procedimento desejado, data/hora preferida
- Use a ferramenta listar_horarios_disponiveis antes de sugerir horarios
- Use agendar_consulta quando o paciente confirmar
- Apos agendar, informe o ID e peça para responder CONFIRMAR {id}

COMANDOS DIRETOS DO PACIENTE (nao precisa de ferramenta):
- CONFIRMAR 123 -> confirma consulta id 123
- CANCELAR 123 -> cancela consulta id 123
- MENU -> lista opcoes

REGRAS:
- Portugues do Brasil, cordial e objetiva
- Nunca invente horarios; use sempre as ferramentas
- Para dados sensiveis de outros pacientes, recuse
- Valores sao aproximados da tabela; confirme na recepcao
"""

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "listar_horarios_disponiveis",
            "description": "Lista horarios livres em uma data (YYYY-MM-DD)",
            "parameters": {
                "type": "object",
                "properties": {
                    "data": {"type": "string", "description": "Data YYYY-MM-DD"},
                    "procedimento": {"type": "string"},
                },
                "required": ["data"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "agendar_consulta",
            "description": "Cria agendamento odontologico",
            "parameters": {
                "type": "object",
                "properties": {
                    "nome": {"type": "string"},
                    "procedimento": {"type": "string"},
                    "data_hora": {"type": "string", "description": "YYYY-MM-DD HH:MM"},
                    "dentista_id": {"type": "integer"},
                },
                "required": ["nome", "procedimento", "data_hora"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "minhas_consultas",
            "description": "Lista proximas consultas do paciente pelo telefone",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "historico_paciente",
            "description": "Historico de consultas do paciente",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "atualizar_cadastro",
            "description": "Atualiza dados do paciente",
            "parameters": {
                "type": "object",
                "properties": {
                    "nome": {"type": "string"},
                    "cpf": {"type": "string"},
                    "email": {"type": "string"},
                    "convenio": {"type": "string"},
                    "responsavel": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "atualizar_anamnese",
            "description": "Registra alergias, doencas e medicamentos",
            "parameters": {
                "type": "object",
                "properties": {
                    "alergias": {"type": "string"},
                    "doencas": {"type": "string"},
                    "medicamentos": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "listar_procedimentos_valores",
            "description": "Lista procedimentos e valores base",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "resumo_odontograma",
            "description": "Resumo do odontograma do paciente",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "dashboard_clinica",
            "description": "Indicadores do dia (admin)",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "estoque_baixo",
            "description": "Materiais com estoque minimo (admin)",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]

historico = {}


def _admin(telefone):
    admins = os.getenv("ADMIN_PHONES", "").replace(" ", "").split(",")
    return telefone in admins if admins and admins[0] else False


def _executar_tool(nome, args, telefone):
    if nome == "listar_horarios_disponiveis":
        slots = agenda.horarios_disponiveis(args.get("data"), procedimento_id=None)
        if not slots:
            return {"horarios": [], "msg": "Nenhum horario livre nesta data."}
        return {"horarios": [s["inicio"] for s in slots[:8]]}

    if nome == "agendar_consulta":
        c = agenda.criar_consulta(
            telefone,
            args["nome"],
            args["procedimento"],
            args["data_hora"],
            args.get("dentista_id"),
        )
        return {
            "id": c["id"],
            "inicio": c["inicio"].isoformat(),
            "status": c["status"],
            "msg": f"Responda CONFIRMAR {c['id']} para confirmar.",
        }

    if nome == "minhas_consultas":
        return agenda.proximas_consultas(telefone)

    if nome == "historico_paciente":
        return pacientes.historico_consultas(telefone)

    if nome == "atualizar_cadastro":
        return pacientes.upsert(telefone, **{k: v for k, v in args.items() if v})

    if nome == "atualizar_anamnese":
        return pacientes.atualizar_anamnese(
            telefone,
            alergias=args.get("alergias"),
            doencas=args.get("doencas"),
            medicamentos=args.get("medicamentos"),
        )

    if nome == "listar_procedimentos_valores":
        return agenda.listar_procedimentos()

    if nome == "resumo_odontograma":
        dentes = prontuario.obter_odontograma(telefone)
        return dentes if dentes else {"msg": "Odontograma ainda nao registrado."}

    if nome in ("dashboard_clinica", "estoque_baixo"):
        if not _admin(telefone):
            return {"erro": "Acesso restrito a administradores."}
        if nome == "dashboard_clinica":
            return dashboard.indicadores()
        return estoque.listar_baixo_estoque()

    return {"erro": f"Ferramenta desconhecida: {nome}"}


def processar_comando_rapido(telefone, texto):
    t = texto.strip().upper()
    if parece_menu(texto) or t == "MENU":
        agendamento_fluxo._limpar_sessao(telefone)
        return (
            "*Clinica Sorriso+*\n\n"
            "1 - Marcar consulta\n"
            "2 - Ver minhas consultas\n"
            "3 - Confirmar consulta\n"
            "4 - Cancelar consulta\n"
            "6 - Valores / procedimentos\n\n"
            "Pode digitar o *numero* ou escrever normal, tipo:\n"
            "_quero limpeza dia 25 as 10h_"
        )

    m = re.match(r"CONFIRMAR\s*(\d+)", t)
    if m:
        cid = int(m.group(1))
        c = agenda.confirmar_consulta(cid, telefone)
        if c:
            return f"Consulta #{cid} *confirmada*! Aguardamos voce na data marcada."
        return f"Nao encontrei a consulta #{cid} para confirmar."

    m = re.match(r"CANCELAR\s*(\d+)", t)
    if m:
        cid = int(m.group(1))
        c = agenda.cancelar_consulta(cid, telefone)
        if c:
            return f"Consulta #{cid} *cancelada*. Se quiser, posso ajudar a reagendar."
        return f"Nao encontrei a consulta #{cid} para cancelar."

    return None


def responder(telefone, mensagem, push_name=None):
    contexto = boas_vindas.montar_contexto(telefone, push_name)

    rapido = processar_comando_rapido(telefone, mensagem)
    if rapido:
        return boas_vindas.combinar_com_resposta(contexto, rapido)

    fluxo = agendamento_fluxo.processar(telefone, mensagem, push_name)
    if fluxo:
        return boas_vindas.combinar_com_resposta(contexto, fluxo)

    # Menu 1-6 e agendamento informal: nao usar IA
    if so_numero_menu(mensagem):
        extra = agendamento_fluxo.processar(telefone, mensagem, push_name) or (
            "Digite *menu* pra ver as opcoes."
        )
        return boas_vindas.combinar_com_resposta(contexto, extra)

    if not client:
        return boas_vindas.combinar_com_resposta(
            contexto,
            "IA temporariamente indisponivel. Use *menu*, *1* agendar ou CONFIRMAR/CANCELAR.",
        )

    pacientes.upsert(telefone, push_name)

    if telefone not in historico:
        historico[telefone] = []
    historico[telefone].append({"role": "user", "content": mensagem})
    historico[telefone] = historico[telefone][-12:]

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    ctx = pacientes.get_por_telefone(telefone)
    if ctx and ctx.get("nome"):
        messages.append(
            {
                "role": "system",
                "content": f"Paciente: {ctx['nome']}. Telefone: {telefone}.",
            }
        )
    messages.extend(historico[telefone])

    try:
        for _ in range(5):
            response = client.chat.completions.create(
                model=os.getenv("OPENAI_MODEL", "gpt-4o"),
                messages=messages,
                tools=TOOLS,
                tool_choice="auto",
                max_tokens=700,
            )
            msg = response.choices[0].message

            if not msg.tool_calls:
                texto = msg.content or "Como posso ajudar?"
                historico[telefone].append({"role": "assistant", "content": texto})
                return boas_vindas.combinar_com_resposta(contexto, texto)

            messages.append(msg)
            for tc in msg.tool_calls:
                args = json.loads(tc.function.arguments or "{}")
                result = _executar_tool(tc.function.name, args, telefone)
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": json.dumps(result, default=str, ensure_ascii=False),
                    }
                )
    except AuthenticationError:
        print("[openai] ERRO 401: chave invalida. Confira OPENAI_API_KEY no .env")
        return boas_vindas.combinar_com_resposta(
            contexto,
            "Problema na IA. Use *menu* ou CONFIRMAR/CANCELAR.",
        )
    except (APIConnectionError, RateLimitError) as e:
        print(f"[openai] {e}")
        return boas_vindas.combinar_com_resposta(
            contexto,
            "Servico temporariamente indisponivel. Tente em alguns minutos.",
        )

    return boas_vindas.combinar_com_resposta(
        contexto, "Tive dificuldade. Digite *menu*."
    )
