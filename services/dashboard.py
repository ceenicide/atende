import psycopg2.extras
from database import get_db
from services import financeiro


def indicadores():
    db = get_db()
    cur = db.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    cur.execute(
        """
        SELECT COUNT(*) AS total FROM clinica_consultas
        WHERE DATE(inicio) = CURRENT_DATE AND status NOT IN ('cancelado')
        """
    )
    consultas_hoje = cur.fetchone()["total"]

    cur.execute(
        """
        SELECT COUNT(*) AS total FROM clinica_consultas
        WHERE DATE(inicio) = CURRENT_DATE AND status = 'concluido'
        """
    )
    concluidas = cur.fetchone()["total"]

    cur.execute(
        """
        SELECT COUNT(*) AS total FROM clinica_consultas
        WHERE DATE(inicio) = CURRENT_DATE AND status = 'faltou'
        """
    )
    faltas = cur.fetchone()["total"]

    cur.execute(
        """
        SELECT pr.nome, COUNT(*) AS qtd
        FROM clinica_consultas c
        JOIN clinica_procedimentos pr ON pr.id = c.procedimento_id
        WHERE c.inicio >= CURRENT_DATE - INTERVAL '30 days'
        GROUP BY pr.nome ORDER BY qtd DESC LIMIT 5
        """
    )
    top_procedimentos = [dict(r) for r in cur.fetchall()]

    cur.close()
    db.close()

    caixa = financeiro.fluxo_caixa("dia")
    taxa = round((concluidas / consultas_hoje * 100), 1) if consultas_hoje else 0

    return {
        "consultas_hoje": consultas_hoje,
        "concluidas_hoje": concluidas,
        "faltas_hoje": faltas,
        "taxa_comparecimento": taxa,
        "faturamento_dia": float(caixa["total"]),
        "top_procedimentos_30d": top_procedimentos,
    }
