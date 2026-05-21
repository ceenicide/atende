import psycopg2.extras
from database import get_db


def listar_baixo_estoque():
    db = get_db()
    cur = db.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute(
        """
        SELECT material, quantidade, estoque_minimo, unidade
        FROM clinica_estoque
        WHERE ativo = TRUE AND quantidade <= estoque_minimo
        ORDER BY quantidade
        """
    )
    rows = [dict(r) for r in cur.fetchall()]
    cur.close()
    db.close()
    return rows


def registrar_consumo(material, quantidade, procedimento_id=None):
    db = get_db()
    cur = db.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute(
        "SELECT id, quantidade FROM clinica_estoque WHERE LOWER(material) LIKE LOWER(%s)",
        (f"%{material}%",),
    )
    item = cur.fetchone()
    if not item:
        cur.close()
        db.close()
        return None

    nova_qtd = float(item["quantidade"]) - float(quantidade)
    cur.execute(
        "UPDATE clinica_estoque SET quantidade = %s WHERE id = %s",
        (nova_qtd, item["id"]),
    )
    cur.execute(
        """
        INSERT INTO clinica_estoque_mov (estoque_id, quantidade, tipo, procedimento_id)
        VALUES (%s, %s, 'saida', %s)
        """,
        (item["id"], quantidade, procedimento_id),
    )
    db.commit()
    cur.close()
    db.close()
    return {"material": material, "quantidade_restante": nova_qtd}
