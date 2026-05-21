"""Contexto inicial por tipo de paciente (cadastrado ou novo)."""
from datetime import datetime

from services import agenda, pacientes

MESES_PT = (
    "",
    "Janeiro",
    "Fevereiro",
    "Marco",
    "Abril",
    "Maio",
    "Junho",
    "Julho",
    "Agosto",
    "Setembro",
    "Outubro",
    "Novembro",
    "Dezembro",
)


def _fmt_consulta(c):
    inicio = c["inicio"]
    if isinstance(inicio, datetime):
        quando = inicio.strftime("%d/%m/%Y as %H:%M")
    else:
        quando = str(inicio)
    status = c.get("status", "")
    proc = c.get("procedimento", "Consulta")
    return f"#{c['id']} - {proc} | {quando} | _{status}_"


def _titulo_mes():
    hoje = datetime.now()
    return f"*Agenda {MESES_PT[hoje.month]}/{hoje.year} (horarios livres):*"


def contexto_paciente_cadastrado(telefone):
    p = pacientes.get_por_telefone(telefone)
    nome = (p.get("nome") if p else None) or "paciente"
    futuras = agenda.proximas_consultas(telefone)
    historico = pacientes.historico_consultas(telefone, limite=3)

    linhas = [f"Ola, *{nome}*! Voce ja esta no nosso cadastro."]
    linhas.append("\n*Suas consultas:*")

    if futuras:
        for c in futuras:
            linhas.append(_fmt_consulta(c))
        linhas.append("\n_Confirmar: CONFIRMAR + numero | Cancelar: CANCELAR + numero_")
    else:
        linhas.append("_Nenhuma consulta futura marcada._")

    agora = datetime.now()
    passadas = [
        c
        for c in historico
        if isinstance(c.get("inicio"), datetime) and c["inicio"] < agora
    ]
    if passadas:
        linhas.append("\n*Ultimas no historico:*")
        for c in passadas[:2]:
            linhas.append(_fmt_consulta(c))

    linhas.append("\n_Digite *menu* ou escreva o que precisa._")
    return "\n".join(linhas)


def contexto_paciente_novo(push_name=None):
    hoje = datetime.now()
    agenda_mes = agenda.agenda_mes_disponivel(hoje.year, hoje.month)

    linhas = [
        "Ola! Bem-vindo(a) a *Clinica Sorriso+* em Bacabal-MA.",
    ]
    if push_name:
        linhas[0] = f"Ola, *{push_name}*! Bem-vindo(a) a *Clinica Sorriso+*."

    linhas.append("\n*Servicos e precos:*")
    for p in agenda.listar_procedimentos():
        linhas.append(f"- {p['nome']}: R$ {float(p['valor_base']):.2f}")

    linhas.append(f"\n{agenda.formatar_agenda_mes(agenda_mes, _titulo_mes())}")

    linhas.append(
        "\n*Para marcar sua primeira consulta*, mande:\n"
        "_Nome, procedimento, dia e horario_\n"
        "Ex: *Maria Silva, limpeza, 25/05 as 10h*\n\n"
        "Ou digite *1* para comecar o agendamento."
    )
    return "\n".join(linhas)


def montar_contexto(telefone, push_name=None):
    if pacientes.esta_cadastrado(telefone):
        return contexto_paciente_cadastrado(telefone)
    return contexto_paciente_novo(push_name)


def combinar_com_resposta(contexto, resposta):
    if not contexto:
        return resposta
    if not resposta or not resposta.strip():
        return contexto
    return f"{contexto}\n\n──────────\n\n{resposta}"
