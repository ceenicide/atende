"""Normalizacao e deteccao de intencao em linguagem informal."""
import re
import unicodedata


def sem_acento(texto):
    if not texto:
        return ""
    return "".join(
        c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn"
    )


def normalizar_texto(texto):
    """Uma linha, minusculo, sem acento para comparacao."""
    t = texto.replace("\n", " ").replace("\r", " ")
    t = re.sub(r"\s+", " ", t).strip()
    return sem_acento(t.lower())


def parece_menu(texto):
    t = normalizar_texto(texto)
    t = re.sub(r"[^a-z0-9]", "", t)
    if t in ("menu", "meni", "manu", "mnue", "mebu", "inicio", "opcoes", "opcao", "mnu"):
        return True
    if len(t) <= 5 and t.startswith("men"):
        return True
    return t.startswith("menu")


def parece_saudacao(texto):
    t = normalizar_texto(texto)
    return t in (
        "oi",
        "ola",
        "oie",
        "eai",
        "e ai",
        "bom dia",
        "boa tarde",
        "boa noite",
        "opa",
        "hey",
        "hi",
        "hello",
    ) or len(t) < 4 and t in ("oi", "ol")


def quer_agendar(texto):
    t = normalizar_texto(texto)
    gatilhos = (
        "agendar",
        "marcar",
        "marca",
        "consulta",
        "horario",
        "vaga",
        "encaixe",
        "quero",
        "preciso",
        "to precisando",
        "da pra marcar",
        "da pra agendar",
        "marca pra mim",
        "agenda pra mim",
        "fazer ",
        "fazer um",
        "ir no dentista",
        "ir no odonto",
    )
    return any(g in t for g in gatilhos)


def so_numero_menu(texto):
    t = texto.strip()
    return t.isdigit() and len(t) == 1
