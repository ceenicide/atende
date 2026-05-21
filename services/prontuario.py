import json
import psycopg2.extras
from database import get_db


def adicionar_nota(telefone, nota, consulta_id=None):
    db = get_db()
    cur = db.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute("SELECT id FROM clinica_pacientes WHERE telefone = %s", (telefone,))
    pac = cur.fetchone()
    if not pac:
        cur.close()
        db.close()
        return None
    cur.execute(
        """
        INSERT INTO clinica_prontuario_notas (paciente_id, consulta_id, nota)
        VALUES (%s, %s, %s) RETURNING id
        """,
        (pac["id"], consulta_id, nota),
    )
    nid = cur.fetchone()["id"]
    db.commit()
    cur.close()
    db.close()
    return nid


def atualizar_dente(telefone, dente, status, observacao=None):
    db = get_db()
    cur = db.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute("SELECT id FROM clinica_pacientes WHERE telefone = %s", (telefone,))
    pac = cur.fetchone()
    if not pac:
        cur.close()
        db.close()
        return None
    cur.execute(
        """
        INSERT INTO clinica_odontograma (paciente_id, dente, status, observacao)
        VALUES (%s, %s, %s, %s)
        ON CONFLICT (paciente_id, dente) DO UPDATE SET
            status = EXCLUDED.status,
            observacao = EXCLUDED.observacao,
            atualizado_em = NOW()
        """,
        (pac["id"], str(dente), status, observacao),
    )
    db.commit()
    cur.close()
    db.close()
    return True


def obter_odontograma(telefone):
    db = get_db()
    cur = db.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute(
        """
        SELECT o.dente, o.status, o.observacao
        FROM clinica_odontograma o
        JOIN clinica_pacientes p ON p.id = o.paciente_id
        WHERE p.telefone = %s ORDER BY o.dente
        """,
        (telefone,),
    )
    rows = [dict(r) for r in cur.fetchall()]
    cur.close()
    db.close()
    return rows


def criar_plano_tratamento(telefone, titulo, etapas):
    db = get_db()
    cur = db.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute("SELECT id FROM clinica_pacientes WHERE telefone = %s", (telefone,))
    pac = cur.fetchone()
    if not pac:
        cur.close()
        db.close()
        return None
    if isinstance(etapas, str):
        etapas = [{"descricao": e.strip(), "status": "pendente"} for e in etapas.split(";") if e.strip()]
    cur.execute(
        """
        INSERT INTO clinica_plano_tratamento (paciente_id, titulo, etapas)
        VALUES (%s, %s, %s) RETURNING id
        """,
        (pac["id"], titulo, json.dumps(etapas)),
    )
    pid = cur.fetchone()["id"]
    db.commit()
    cur.close()
    db.close()
    return pid
