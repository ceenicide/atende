from calendar import monthrange
from datetime import datetime, timedelta, time, date
import psycopg2.extras
from database import get_db, STATUS_CONSULTA

HORA_ABRE = time(8, 0)
HORA_FECHA = time(18, 0)
HORA_SAB_FECHA = time(12, 0)
SLOT_MINUTOS = 30


def _parse_datahora(s):
    s = s.strip()
    for fmt in (
        "%Y-%m-%d %H:%M",
        "%d/%m/%Y %H:%M",
        "%Y-%m-%d",
        "%d/%m/%Y",
    ):
        try:
            dt = datetime.strptime(s, fmt)
            if fmt in ("%Y-%m-%d", "%d/%m/%Y"):
                dt = dt.replace(hour=9, minute=0)
            return dt
        except ValueError:
            continue
    raise ValueError(f"Data/hora invalida: {s}")


def _horario_funcionamento(dt):
    if dt.weekday() == 6:
        return False
    limite = HORA_SAB_FECHA if dt.weekday() == 5 else HORA_FECHA
    t = dt.time()
    return HORA_ABRE <= t < limite


def _conflito(cur, dentista_id, sala_id, inicio, fim, ignorar_id=None):
    # Sobreposicao: consulta existente [inicio, fim] x novo [inicio, fim]
    params = [dentista_id, sala_id, fim, inicio]
    sql = """
        SELECT id FROM clinica_consultas
        WHERE status NOT IN ('cancelado', 'faltou')
          AND (dentista_id = %s OR sala_id = %s)
          AND inicio < %s AND fim > %s
    """
    if ignorar_id:
        sql += " AND id != %s"
        params.append(ignorar_id)
    cur.execute(sql, params)
    if cur.fetchone():
        return True

    cur.execute(
        """
        SELECT id FROM clinica_bloqueios
        WHERE (dentista_id IS NULL OR dentista_id = %s)
          AND (sala_id IS NULL OR sala_id = %s)
          AND inicio < %s AND fim > %s
        """,
        (dentista_id, sala_id, fim, inicio),
    )
    return cur.fetchone() is not None


def listar_dentistas():
    db = get_db()
    cur = db.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute("SELECT id, nome, cro FROM clinica_dentistas WHERE ativo = TRUE ORDER BY nome")
    rows = [dict(r) for r in cur.fetchall()]
    cur.close()
    db.close()
    return rows


def listar_procedimentos():
    db = get_db()
    cur = db.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute(
        "SELECT id, nome, duracao_minutos, valor_base FROM clinica_procedimentos WHERE ativo = TRUE"
    )
    rows = [dict(r) for r in cur.fetchall()]
    cur.close()
    db.close()
    return rows


def horarios_disponiveis(data_str, dentista_id=None, procedimento_id=None):
    dia = _parse_datahora(data_str).date()
    if dia.weekday() == 6:
        return []

    duracao = 30
    if procedimento_id:
        db = get_db()
        cur = db.cursor()
        cur.execute(
            "SELECT duracao_minutos FROM clinica_procedimentos WHERE id = %s",
            (procedimento_id,),
        )
        row = cur.fetchone()
        cur.close()
        db.close()
        if row:
            duracao = row[0]

    limite = HORA_SAB_FECHA if dia.weekday() == 5 else HORA_FECHA
    slots = []
    atual = datetime.combine(dia, HORA_ABRE)
    fim_dia = datetime.combine(dia, limite)

    dentistas = [dentista_id] if dentista_id else [d["id"] for d in listar_dentistas()]

    db = get_db()
    cur = db.cursor()
    while atual + timedelta(minutes=duracao) <= fim_dia:
        if atual > datetime.now():
            for did in dentistas:
                for sala_id in (1, 2):
                    fim_slot = atual + timedelta(minutes=duracao)
                    if not _conflito(cur, did, sala_id, atual, fim_slot):
                        slots.append(
                            {
                                "inicio": atual.strftime("%Y-%m-%d %H:%M"),
                                "dentista_id": did,
                                "sala_id": sala_id,
                            }
                        )
                        break
        atual += timedelta(minutes=SLOT_MINUTOS)
    cur.close()
    db.close()
    return slots[:12]


def agenda_mes_disponivel(ano=None, mes=None, max_dias=25):
    """
    Retorna dict { 'DD/MM': ['08:00', '08:30', ...] } do mes corrente (a partir de hoje).
    """
    hoje = datetime.now().date()
    ano = ano or hoje.year
    mes = mes or hoje.month
    ultimo_dia = monthrange(ano, mes)[1]
    inicio_dia = hoje.day if (ano, mes) == (hoje.year, hoje.month) else 1

    agenda = {}
    dias_processados = 0
    for dia in range(inicio_dia, ultimo_dia + 1):
        if dias_processados >= max_dias:
            break
        d = date(ano, mes, dia)
        if d.weekday() == 6:
            continue
        slots = horarios_disponiveis(d.strftime("%Y-%m-%d"))
        if not slots:
            continue
        horas = []
        vistos = set()
        for s in slots:
            try:
                dt = datetime.strptime(s["inicio"], "%Y-%m-%d %H:%M")
                h = dt.strftime("%H:%M")
            except ValueError:
                h = s["inicio"].split()[-1] if " " in s["inicio"] else s["inicio"]
            if h not in vistos:
                vistos.add(h)
                horas.append(h)
            if len(horas) >= 6:
                break
        if horas:
            agenda[d.strftime("%d/%m")] = horas
            dias_processados += 1
    return agenda


def formatar_agenda_mes(agenda_dict, titulo_mes=None):
    if not agenda_dict:
        return "Nenhum horario livre encontrado neste mes."
    linhas = [titulo_mes or "*Agenda disponivel (horarios livres):*"]
    for dia, horas in sorted(agenda_dict.items(), key=lambda x: x[0]):
        linhas.append(f"*{dia}:* {', '.join(horas)}")
    return "\n".join(linhas)


def criar_consulta(telefone, nome, procedimento_nome, data_hora_str, dentista_id=None):
    inicio = _parse_datahora(data_hora_str)
    if not _horario_funcionamento(inicio):
        raise ValueError("Horario fora do expediente (Seg-Sex 8h-18h, Sab 8h-12h).")

    db = get_db()
    cur = db.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    cur.execute(
        "SELECT id, duracao_minutos FROM clinica_procedimentos WHERE LOWER(nome) LIKE LOWER(%s) LIMIT 1",
        (f"%{procedimento_nome}%",),
    )
    proc = cur.fetchone()
    if not proc:
        cur.execute("SELECT id, duracao_minutos FROM clinica_procedimentos ORDER BY id LIMIT 1")
        proc = cur.fetchone()

    fim = inicio + timedelta(minutes=proc["duracao_minutos"])

    if not dentista_id:
        dentistas = listar_dentistas()
        dentista_id = dentistas[0]["id"] if dentistas else 1

    sala_id = 1
    if _conflito(cur, dentista_id, sala_id, inicio, fim):
        sala_id = 2
        if _conflito(cur, dentista_id, sala_id, inicio, fim):
            cur.close()
            db.close()
            raise ValueError("Horario indisponivel. Escolha outro horario.")

    from services import pacientes

    paciente = pacientes.upsert(telefone, nome)

    cur.execute(
        """
        INSERT INTO clinica_consultas
            (paciente_id, dentista_id, sala_id, procedimento_id, inicio, fim, status)
        VALUES (%s, %s, %s, %s, %s, %s, 'agendado')
        RETURNING id, inicio, fim, status
        """,
        (paciente["id"], dentista_id, sala_id, proc["id"], inicio, fim),
    )
    consulta = dict(cur.fetchone())
    db.commit()
    cur.close()
    db.close()
    consulta["paciente"] = paciente["nome"]
    consulta["procedimento_id"] = proc["id"]
    return consulta


def confirmar_consulta(consulta_id, telefone):
    db = get_db()
    cur = db.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute(
        """
        UPDATE clinica_consultas c
        SET status = 'confirmado', atualizado_em = NOW()
        FROM clinica_pacientes p
        WHERE c.id = %s AND c.paciente_id = p.id AND p.telefone = %s
          AND c.status IN ('agendado', 'confirmado')
        RETURNING c.*
        """,
        (consulta_id, telefone),
    )
    row = cur.fetchone()
    db.commit()
    cur.close()
    db.close()
    return dict(row) if row else None


def cancelar_consulta(consulta_id, telefone):
    db = get_db()
    cur = db.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute(
        """
        UPDATE clinica_consultas c
        SET status = 'cancelado', atualizado_em = NOW()
        FROM clinica_pacientes p
        WHERE c.id = %s AND c.paciente_id = p.id AND p.telefone = %s
          AND c.status NOT IN ('cancelado', 'concluido')
        RETURNING c.*
        """,
        (consulta_id, telefone),
    )
    row = cur.fetchone()
    db.commit()
    cur.close()
    db.close()
    return dict(row) if row else None


def proximas_consultas(telefone):
    db = get_db()
    cur = db.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute(
        """
        SELECT c.id, c.inicio, c.status, pr.nome AS procedimento, d.nome AS dentista
        FROM clinica_consultas c
        JOIN clinica_pacientes pac ON pac.id = c.paciente_id
        LEFT JOIN clinica_procedimentos pr ON pr.id = c.procedimento_id
        LEFT JOIN clinica_dentistas d ON d.id = c.dentista_id
        WHERE pac.telefone = %s AND c.inicio >= NOW()
          AND c.status NOT IN ('cancelado', 'concluido', 'faltou')
        ORDER BY c.inicio
        LIMIT 5
        """,
        (telefone,),
    )
    rows = [dict(r) for r in cur.fetchall()]
    cur.close()
    db.close()
    return rows


def consultas_para_lembrete_24h():
    db = get_db()
    cur = db.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute(
        """
        SELECT c.id, c.inicio, pac.telefone, pac.nome, pr.nome AS procedimento, d.nome AS dentista
        FROM clinica_consultas c
        JOIN clinica_pacientes pac ON pac.id = c.paciente_id
        LEFT JOIN clinica_procedimentos pr ON pr.id = c.procedimento_id
        LEFT JOIN clinica_dentistas d ON d.id = c.dentista_id
        WHERE c.status IN ('agendado', 'confirmado')
          AND c.lembrete_24h_enviado = FALSE
          AND c.inicio BETWEEN NOW() + INTERVAL '23 hours' AND NOW() + INTERVAL '25 hours'
        """
    )
    rows = [dict(r) for r in cur.fetchall()]
    cur.close()
    db.close()
    return rows


def marcar_lembrete_24h(consulta_id):
    db = get_db()
    cur = db.cursor()
    cur.execute(
        "UPDATE clinica_consultas SET lembrete_24h_enviado = TRUE WHERE id = %s",
        (consulta_id,),
    )
    db.commit()
    cur.close()
    db.close()


def consultas_retorno_6_meses():
    db = get_db()
    cur = db.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute(
        """
        SELECT c.id, pac.telefone, pac.nome, c.inicio AS ultima_consulta
        FROM clinica_consultas c
        JOIN clinica_pacientes pac ON pac.id = c.paciente_id
        WHERE c.status = 'concluido'
          AND c.lembrete_retorno_enviado = FALSE
          AND c.inicio::date = (CURRENT_DATE - INTERVAL '6 months')
        """
    )
    rows = [dict(r) for r in cur.fetchall()]
    cur.close()
    db.close()
    return rows


def marcar_lembrete_retorno(consulta_id):
    db = get_db()
    cur = db.cursor()
    cur.execute(
        "UPDATE clinica_consultas SET lembrete_retorno_enviado = TRUE WHERE id = %s",
        (consulta_id,),
    )
    db.commit()
    cur.close()
    db.close()
