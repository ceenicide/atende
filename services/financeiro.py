from datetime import date
import psycopg2.extras
from database import get_db


def registrar_pagamento(telefone, valor, forma="pix", parcelas=1, consulta_id=None):
    db = get_db()
    cur = db.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute("SELECT id FROM clinica_pacientes WHERE telefone = %s", (telefone,))
    pac = cur.fetchone()
    if not pac:
        cur.close()
        db.close()
        return None

    status = "pago" if parcelas == 1 else "pendente"
    cur.execute(
        """
        INSERT INTO clinica_pagamentos
            (paciente_id, consulta_id, valor, forma, parcelas, status, pago_em)
        VALUES (%s, %s, %s, %s, %s, %s, CASE WHEN %s = 'pago' THEN NOW() ELSE NULL END)
        RETURNING id, valor, forma, status
        """,
        (pac["id"], consulta_id, valor, forma, parcelas, status, status),
    )
    row = dict(cur.fetchone())
    db.commit()
    cur.close()
    db.close()
    return row


def inadimplentes():
    db = get_db()
    cur = db.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute(
        """
        SELECT pac.nome, pac.telefone, pg.valor, pg.vencimento, pg.forma
        FROM clinica_pagamentos pg
        JOIN clinica_pacientes pac ON pac.id = pg.paciente_id
        WHERE pg.status = 'pendente' AND (pg.vencimento IS NULL OR pg.vencimento < CURRENT_DATE)
        ORDER BY pg.vencimento NULLS FIRST
        LIMIT 20
        """
    )
    rows = [dict(r) for r in cur.fetchall()]
    cur.close()
    db.close()
    return rows


def fluxo_caixa(periodo="dia"):
    db = get_db()
    cur = db.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    filtro = "DATE(pago_em) = CURRENT_DATE" if periodo == "dia" else "DATE_TRUNC('month', pago_em) = DATE_TRUNC('month', CURRENT_DATE)"
    cur.execute(
        f"""
        SELECT COALESCE(SUM(valor), 0) AS total, COUNT(*) AS qtd
        FROM clinica_pagamentos
        WHERE status = 'pago' AND {filtro}
        """
    )
    row = dict(cur.fetchone())
    cur.close()
    db.close()
    return row


def repasse_dentistas(periodo="mes"):
    db = get_db()
    cur = db.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute(
        """
        SELECT d.nome, COALESCE(SUM(pg.valor) * 0.4, 0) AS repasse_estimado
        FROM clinica_dentistas d
        LEFT JOIN clinica_consultas c ON c.dentista_id = d.id AND c.status = 'concluido'
        LEFT JOIN clinica_pagamentos pg ON pg.consulta_id = c.id AND pg.status = 'pago'
          AND DATE_TRUNC('month', pg.pago_em) = DATE_TRUNC('month', CURRENT_DATE)
        WHERE d.ativo = TRUE
        GROUP BY d.id, d.nome
        """
    )
    rows = [dict(r) for r in cur.fetchall()]
    cur.close()
    db.close()
    return rows
