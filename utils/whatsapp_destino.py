"""Resolve @lid e outros JIDs para numero enviavel na Evolution API."""
import os
import re
from pathlib import Path

import psycopg2
import psycopg2.extras
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env", override=True)


def jid_para_numero(jid):
    if not jid:
        return None
    jid = str(jid).strip()
    if "@g.us" in jid:
        return None
    return jid.split("@")[0]


def resolver_numero_envio(remote_jid, push_name=None):
    """
    Retorna numero no formato 559984742079 para sendText.
    WhatsApp Business envia @lid; a API exige @s.whatsapp.net.
    """
    if not remote_jid:
        return None

    if remote_jid.endswith("@s.whatsapp.net"):
        return jid_para_numero(remote_jid)

    if remote_jid.endswith("@lid"):
        numero = _buscar_numero_por_lid(remote_jid, push_name)
        if numero:
            return numero
        return None

    return jid_para_numero(remote_jid)


def _buscar_numero_por_lid(lid_jid, push_name=None):
    try:
        db = psycopg2.connect(
            host=os.getenv("PG_HOST", "localhost"),
            port=int(os.getenv("PG_PORT", 5432)),
            user=os.getenv("PG_USER"),
            password=os.getenv("PG_PASSWORD"),
            dbname=os.getenv("PG_DATABASE"),
        )
        cur = db.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

        cur.execute(
            """
            SELECT c2."remoteJid"
            FROM "Contact" c1
            JOIN "Contact" c2 ON c1."pushName" = c2."pushName"
              AND c2."remoteJid" LIKE '%%@s.whatsapp.net'
            WHERE c1."remoteJid" = %s
            LIMIT 1
            """,
            (lid_jid,),
        )
        row = cur.fetchone()
        if row:
            cur.close()
            db.close()
            return jid_para_numero(row["remoteJid"])

        if push_name:
            cur.execute(
                """
                SELECT "remoteJid" FROM "Contact"
                WHERE "pushName" = %s AND "remoteJid" LIKE '%%@s.whatsapp.net'
                ORDER BY "updatedAt" DESC LIMIT 1
                """,
                (push_name,),
            )
            row = cur.fetchone()
            if row:
                cur.close()
                db.close()
                return jid_para_numero(row["remoteJid"])

        cur.close()
        db.close()
    except Exception as e:
        print(f"[whatsapp] erro ao resolver LID: {e}")

    return None


def normalizar_numero(numero):
    """Apenas digitos; valida tamanho minimo BR."""
    if not numero:
        return None
    n = re.sub(r"\D", "", str(numero))
    if len(n) < 10:
        return None
    return n


def numero_whatsapp_valido(numero):
    """Numero BR real (55 + DDD + numero), nao ID @lid."""
    if not numero:
        return False
    n = normalizar_numero(numero)
    if not n:
        return False
    if len(n) > 13 or len(n) < 12:
        return False
    return n.startswith("55")


def resolver_telefone_envio(remote_jid, remote_jid_alt=None, push_name=None, phone_fallback=None):
    """Sempre tenta obter numero BR valido para envio."""
    for jid in (remote_jid_alt, remote_jid):
        if jid and jid.endswith("@s.whatsapp.net"):
            n = normalizar_numero(jid_para_numero(jid))
            if numero_whatsapp_valido(n):
                return n
    n = resolver_numero_envio(remote_jid, push_name)
    if numero_whatsapp_valido(n):
        return n
    n = normalizar_numero(phone_fallback)
    if numero_whatsapp_valido(n):
        return n
    return resolver_numero_envio(remote_jid, push_name)
