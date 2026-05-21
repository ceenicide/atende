from datetime import datetime
import psycopg2.extras
from database import get_db


def esta_cadastrado(telefone):
    """Paciente com nome no cadastro ou com consulta ja registrada."""
    p = get_por_telefone(telefone)
    if not p:
        return False
    if p.get("nome") and len(str(p["nome"]).strip()) >= 3:
        return True
    db = get_db()
    cur = db.cursor()
    cur.execute(
        """
        SELECT 1 FROM clinica_consultas c
        JOIN clinica_pacientes pac ON pac.id = c.paciente_id
        WHERE pac.telefone = %s LIMIT 1
        """,
        (telefone,),
    )
    ok = cur.fetchone() is not None
    cur.close()
    db.close()
    return ok


def get_por_telefone(telefone):
    db = get_db()
    cur = db.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute("SELECT * FROM clinica_pacientes WHERE telefone = %s", (telefone,))
    row = cur.fetchone()
    cur.close()
    db.close()
    return dict(row) if row else None


def upsert(telefone, nome=None, **kwargs):
    db = get_db()
    cur = db.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute(
        """
        INSERT INTO clinica_pacientes (telefone, nome)
        VALUES (%s, %s)
        ON CONFLICT (telefone) DO UPDATE SET
            nome = COALESCE(EXCLUDED.nome, clinica_pacientes.nome),
            atualizado_em = NOW()
        RETURNING *
        """,
        (telefone, nome),
    )
    paciente = cur.fetchone()
    paciente_id = paciente["id"]

    campos = {
        "cpf": kwargs.get("cpf"),
        "email": kwargs.get("email"),
        "data_nascimento": kwargs.get("data_nascimento"),
        "responsavel": kwargs.get("responsavel"),
        "convenio": kwargs.get("convenio"),
        "alergias": kwargs.get("alergias"),
        "doencas_sistemicas": kwargs.get("doencas_sistemicas"),
        "medicamentos": kwargs.get("medicamentos"),
    }
    sets = []
    vals = []
    for col, val in campos.items():
        if val is not None:
            sets.append(f"{col} = %s")
            vals.append(val)
    if sets:
        vals.append(paciente_id)
        cur.execute(
            f"UPDATE clinica_pacientes SET {', '.join(sets)}, atualizado_em = NOW() WHERE id = %s",
            vals,
        )
        cur.execute("SELECT * FROM clinica_pacientes WHERE id = %s", (paciente_id,))
        paciente = cur.fetchone()

    db.commit()
    cur.close()
    db.close()
    return dict(paciente)


def atualizar_anamnese(telefone, alergias=None, doencas=None, medicamentos=None):
    p = get_por_telefone(telefone)
    if not p:
        return None
    return upsert(
        telefone,
        nome=p.get("nome"),
        alergias=alergias or p.get("alergias"),
        doencas_sistemicas=doencas or p.get("doencas_sistemicas"),
        medicamentos=medicamentos or p.get("medicamentos"),
    )


def historico_consultas(telefone, limite=5):
    db = get_db()
    cur = db.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute(
        """
        SELECT c.id, c.inicio, c.fim, c.status, p.nome AS procedimento,
               d.nome AS dentista
        FROM clinica_consultas c
        JOIN clinica_pacientes pac ON pac.id = c.paciente_id
        LEFT JOIN clinica_procedimentos p ON p.id = c.procedimento_id
        LEFT JOIN clinica_dentistas d ON d.id = c.dentista_id
        WHERE pac.telefone = %s
        ORDER BY c.inicio DESC
        LIMIT %s
        """,
        (telefone, limite),
    )
    rows = [dict(r) for r in cur.fetchall()]
    cur.close()
    db.close()
    return rows
