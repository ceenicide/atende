"""Agendamento em linguagem natural e informal."""
import re
from datetime import datetime

from services import agenda
from utils.texto_natural import normalizar_texto, quer_agendar, parece_saudacao, parece_menu

_sessoes = {}

PROCEDIMENTOS = [
    ("restaur", "Restauracao"),
    ("restaura", "Restauracao"),
    ("botar", "Restauracao"),
    ("arrumar", "Restauracao"),
    ("obtur", "Restauracao"),
    ("limpeza", "Limpeza"),
    ("limpar", "Limpeza"),
    ("profilax", "Limpeza"),
    ("canal", "Canal"),
    ("extra", "Extracao"),
    ("tirar", "Extracao"),
    ("arrancar", "Extracao"),
    ("clareamento", "Clareamento"),
    ("clarear", "Clareamento"),
    ("consulta", "Consulta"),
    ("avaliacao", "Consulta"),
    ("avaliar", "Consulta"),
    ("dor", "Consulta"),
    ("check", "Consulta"),
]


def _limpar_sessao(telefone):
    _sessoes.pop(telefone, None)


def _fmt_data_br(dt):
    if isinstance(dt, datetime):
        return dt.strftime("%d/%m/%Y as %H:%M")
    return str(dt)


def _texto_unico(texto):
    return re.sub(r"\s+", " ", texto.replace("\n", " ")).strip()


def _detectar_procedimento(texto):
    t = normalizar_texto(texto)
    for chave, nome in PROCEDIMENTOS:
        if chave in t:
            return nome
    return None


def _detectar_data_hora(texto):
    """Retorna (data_iso YYYY-MM-DD, hora HH:MM ou None, data_hora_completa ou None)."""
    texto = _texto_unico(texto)
    ano_atual = datetime.now().year

    m = re.search(
        r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})\s*(?:as|às|a)?\s*(\d{1,2})[:hH]?(\d{2})?",
        texto,
        re.I,
    )
    if m:
        d, mo, a, h, mi = m.groups()
        mi = mi or "00"
        data_iso = f"{a}-{int(mo):02d}-{int(d):02d}"
        hora = f"{int(h):02d}:{mi}"
        return data_iso, hora, f"{data_iso} {hora}"

    # dia 20/05 as 10h (sem ano)
    m = re.search(
        r"(\d{1,2})[/.-](\d{1,2})\s*(?:as|às|a)?\s*(\d{1,2})[:hH]?(\d{2})?",
        texto,
        re.I,
    )
    if m:
        d, mo, h, mi = m.groups()
        mi = mi or "00"
        data_iso = f"{ano_atual}-{int(mo):02d}-{int(d):02d}"
        hora = f"{int(h):02d}:{mi}"
        return data_iso, hora, f"{data_iso} {hora}"

    m = re.search(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", texto)
    data_iso = None
    if m:
        d, mo, a = m.groups()
        data_iso = f"{a}-{int(mo):02d}-{int(d):02d}"
    else:
        m = re.search(r"(?:dia\s+)?(\d{1,2})[/.-](\d{1,2})(?!\d)", texto)
        if m:
            d, mo = m.groups()
            data_iso = f"{ano_atual}-{int(mo):02d}-{int(d):02d}"

    hora = None
    m = re.search(r"(?:as|às|a)?\s*(\d{1,2})[:hH](\d{2})", texto, re.I)
    if m:
        hora = f"{int(m.group(1)):02d}:{m.group(2)}"
    else:
        m = re.search(r"\b(\d{1,2})\s*h\b", texto, re.I)
        if m:
            hora = f"{int(m.group(1)):02d}:00"

    data_hora = f"{data_iso} {hora}" if data_iso and hora else None
    return data_iso, hora, data_hora


def _extrair_nome(texto, push_name=None):
    texto = _texto_unico(texto)

    if "," in texto:
        nome = texto.split(",")[0].strip()
        if len(nome) >= 3:
            return nome.title()

    m = re.search(r"(?:sou|chamo|nome e)\s+([a-zA-ZÀ-ú\s]{3,40})", texto, re.I)
    if m:
        return m.group(1).strip().title()

    sem = texto
    sem = re.sub(r"\d{1,2}[/.-]\d{1,2}([/.-]\d{4})?(\s+as?\s+\d{1,2}[:hH]?\d{0,2})?", "", sem, flags=re.I)
    sem = re.sub(r"\b\d{1,2}\s*h\b", "", sem, flags=re.I)
    for chave, _ in PROCEDIMENTOS:
        sem = re.sub(rf"\b{chave}\w*\b", "", sem, flags=re.I)
    sem = re.sub(
        r"\b(quero|uma|um|pro|pra|para|no|dia|as|horas?|marcar|agendar|consulta|fazer|preciso|to|da|me|minha|meu|uma|de)\b",
        "",
        sem,
        flags=re.I,
    )
    sem = re.sub(r"\s+", " ", sem).strip(" ,.-")
    if len(sem) >= 3 and not sem.isdigit() and not _detectar_procedimento(sem):
        return sem.title()

    if push_name and len(push_name) >= 3:
        return push_name.strip().title()

    return None


def extrair_dados_agendamento(texto, push_name=None):
    texto = _texto_unico(texto)
    data_iso, hora, data_hora = _detectar_data_hora(texto)
    return {
        "nome": _extrair_nome(texto, push_name),
        "procedimento": _detectar_procedimento(texto),
        "data_iso": data_iso,
        "hora": hora,
        "data_hora": data_hora,
    }


def _horarios_formatados(data_iso):
    slots = agenda.horarios_disponiveis(data_iso)
    vistos = set()
    linhas = []
    for s in slots:
        h = s["inicio"]
        if h in vistos:
            continue
        vistos.add(h)
        # Exibir amigavel: 19/05/2026 08:00
        try:
            dt = datetime.strptime(h, "%Y-%m-%d %H:%M")
            linhas.append(f"- {dt.strftime('%d/%m as %H:%M')}")
        except ValueError:
            linhas.append(f"- {h}")
        if len(linhas) >= 8:
            break
    return linhas


def iniciar_agendamento(telefone):
    _sessoes[telefone] = {"estado": "aguardando_dados"}
    return (
        "Beleza, vamos marcar sua consulta!\n\n"
        "Me manda numa frase so, tipo:\n"
        "*Joao, limpeza, dia 20/05 as 10h*\n\n"
        "Ou vai mandando aos poucos que eu vou perguntando o que faltar.\n\n"
        "(_digite *cancelar* pra voltar_)"
    )


def listar_procedimentos_menu():
    linhas = ["*Valores a partir de:*"]
    for p in agenda.listar_procedimentos():
        linhas.append(f"- {p['nome']}: R$ {float(p['valor_base']):.2f}")
    return "\n".join(linhas)


def _msg_confirmar(telefone):
    consultas = agenda.proximas_consultas(telefone)
    pendentes = [c for c in consultas if c.get("status") == "agendado"]
    if not pendentes:
        return "Nao achei consulta pra confirmar. Digite *2* pra ver suas consultas."
    linhas = ["Pra confirmar, responda:"]
    for c in pendentes:
        linhas.append(f"*CONFIRMAR {c['id']}*  ({_fmt_data_br(c['inicio'])})")
    return "\n".join(linhas)


def _msg_cancelar(telefone):
    consultas = agenda.proximas_consultas(telefone)
    if not consultas:
        return "Voce nao tem consulta marcada."
    linhas = ["Pra cancelar, responda:"]
    for c in consultas:
        linhas.append(f"*CANCELAR {c['id']}*  ({_fmt_data_br(c['inicio'])})")
    return "\n".join(linhas)


def _parse_escolha_horario(texto, data_sessao):
    """Entende 10h, 10:00, 20/05/2026 10:30, etc."""
    texto = _texto_unico(texto)
    _, _, completa = _detectar_data_hora(texto)
    if completa:
        return completa

    m = re.search(r"(\d{4}-\d{2}-\d{2})\s+(\d{1,2}:\d{2})", texto)
    if m:
        return f"{m.group(1)} {m.group(2)}"

    m = re.search(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})\s+(\d{1,2})[:hH](\d{2})", texto)
    if m:
        d, mo, a, h, mi = m.groups()
        return f"{a}-{int(mo):02d}-{int(d):02d} {int(h):02d}:{mi}"

    m = re.search(r"(\d{1,2})[:hH](\d{2})", texto)
    if m and data_sessao:
        return f"{data_sessao} {int(m.group(1)):02d}:{m.group(2)}"

    return None


def processar(telefone, texto, push_name=None):
    t = _texto_unico(texto)
    tl = normalizar_texto(t)

    if parece_menu(texto):
        _limpar_sessao(telefone)
        return None

    if tl in ("cancelar", "sair", "voltar", "desistir"):
        _limpar_sessao(telefone)
        return "Tranquilo, cancelei. Quando quiser e so digitar *menu*."

    if t == "2" or "minhas consulta" in tl or "ver consulta" in tl:
        consultas = agenda.proximas_consultas(telefone)
        if not consultas:
            return "Voce ainda nao tem consulta marcada. Quer marcar? Digite *1*."
        linhas = ["*Suas consultas:*"]
        for c in consultas:
            linhas.append(
                f"#{c['id']} - {c['procedimento']} | {_fmt_data_br(c['inicio'])} | {c['status']}"
            )
        linhas.append("\nConfirmar: *CONFIRMAR numero* | Cancelar: *CANCELAR numero*")
        return "\n".join(linhas)

    if t == "3" or tl.startswith("confirmar") and not re.search(r"\d", t):
        return _msg_confirmar(telefone)

    if t == "4" or (tl.startswith("cancelar") and not re.search(r"\d", t)):
        return _msg_cancelar(telefone)

    if t == "6" or any(x in tl for x in ("valor", "preco", "preço", "quanto custa")):
        return listar_procedimentos_menu()

    if parece_saudacao(t):
        return (
            "Oi! Tudo bem? Sou da *Clinica Sorriso+*.\n\n"
            "Digite *menu* ou me fala o que precisa, tipo:\n"
            "_quero marcar limpeza sexta_"
        )

    sessao = _get_sessao(telefone)

    # Tentativa de agendar direto (sem sessao)
    if not sessao:
        dados = extrair_dados_agendamento(t, push_name)
        if dados["data_hora"]:
            if not dados["nome"]:
                dados["nome"] = push_name.title() if push_name else None
            if dados["nome"] and dados["procedimento"]:
                dados["data_iso"] = dados["data_hora"]
                return _finalizar_agendamento(telefone, dados)
        if dados["nome"] and dados["procedimento"] and dados["data_iso"]:
            if dados["hora"]:
                dados["data_iso"] = f"{dados['data_iso']} {dados['hora']}"
                return _finalizar_agendamento(telefone, dados)
            _sessoes[telefone] = {**dados, "estado": "aguardando_hora"}
            linhas = _horarios_formatados(dados["data_iso"])
            if not linhas:
                return f"Poxa, nao tem horario livre nesse dia. Tenta outra data?"
            return (
                f"Show, {dados['nome']}! Horarios no dia {dados['data_iso'][8:10]}/{dados['data_iso'][5:7]}:\n"
                + "\n".join(linhas)
                + "\n\nQual horario te serve? (ex: *10h* ou *10:00*)"
            )
        if t == "1" or tl in ("agendar", "marcar", "marcacao", "agendamento"):
            return iniciar_agendamento(telefone)
        if quer_agendar(t) or dados["procedimento"]:
            return iniciar_agendamento(telefone)
        return None

    # Sessao ativa
    if sessao.get("estado") == "aguardando_dados":
        dados = extrair_dados_agendamento(t, push_name)
        nome = dados["nome"] or sessao.get("nome")
        proc = dados["procedimento"] or sessao.get("procedimento")
        data = dados["data_iso"] or sessao.get("data_iso")
        hora = dados["hora"] or sessao.get("hora")

        if not nome:
            return (
                "Qual seu *nome completo*?\n"
                "Pode mandar junto: _Maria, limpeza, 25/05 as 14h_"
            )
        if not proc:
            return (
                f"Oi {nome}! E qual procedimento?\n"
                "limpeza, restauracao, canal, extracao, clareamento ou consulta"
            )
        if not data:
            return "Qual *dia* voce prefere? Ex: 20/05/2026"

        if dados["data_hora"]:
            dados = {
                "nome": nome,
                "procedimento": proc,
                "data_iso": dados["data_hora"],
                "hora": None,
            }
            return _finalizar_agendamento(telefone, dados)

        if not hora:
            _sessoes[telefone] = {
                "estado": "aguardando_hora",
                "nome": nome,
                "procedimento": proc,
                "data_iso": data,
            }
            linhas = _horarios_formatados(data)
            if not linhas:
                return "Esse dia ta cheio. Manda outra data?"
            d, m = data[8:10], data[5:7]
            return (
                f"Otimo! Horarios no dia {d}/{m}:\n"
                + "\n".join(linhas)
                + "\n\nQual horario? (ex: *10h*)"
            )

        dados = {"nome": nome, "procedimento": proc, "data_iso": f"{data} {hora}", "hora": None}
        return _finalizar_agendamento(telefone, dados)

    if sessao.get("estado") == "aguardando_hora":
        data_hora = _parse_escolha_horario(t, sessao.get("data_iso"))
        if not data_hora:
            if parece_saudacao(t) or t.lower() in ("oi", "ok"):
                return "Qual horario voce prefere? Ex: *10h* ou *14:30*"
            return "Nao entendi o horario. Manda tipo *10h* ou *20/05 as 10:30*"

        dados = {
            "nome": sessao["nome"],
            "procedimento": sessao["procedimento"],
            "data_iso": data_hora,
            "hora": None,
        }
        return _finalizar_agendamento(telefone, dados)

    return None


def _get_sessao(telefone):
    return _sessoes.get(telefone)


def _finalizar_agendamento(telefone, dados):
    data_hora = str(dados["data_iso"]).strip()
    if len(data_hora) <= 10:
        if dados.get("hora"):
            data_hora = f"{data_hora} {dados['hora']}"
        else:
            data_hora = f"{data_hora} 09:00"
    elif dados.get("hora") and data_hora.count(":") < 1:
        data_hora = f"{data_hora} {dados['hora']}"

    try:
        c = agenda.criar_consulta(
            telefone,
            dados["nome"],
            dados["procedimento"],
            data_hora,
        )
        _limpar_sessao(telefone)
        return (
            f"Pronto, *{dados['nome']}*! Consulta marcada.\n\n"
            f"Codigo: *#{c['id']}*\n"
            f"{dados['procedimento']} - {_fmt_data_br(c['inicio'])}\n\n"
            f"Pra confirmar: *CONFIRMAR {c['id']}*\n\n"
            f"Clinica Sorriso+ - Bacabal/MA"
        )
    except ValueError as e:
        return f"Nao deu pra marcar: {e}\nTenta outro horario ou digite *menu*."
    except Exception as e:
        print(f"[agendamento] erro: {e}")
        return "Deu um probleminha aqui. Tenta de novo ou digite *menu*."
