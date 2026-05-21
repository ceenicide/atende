import os
from pathlib import Path

from flask import Flask, request, jsonify
from dotenv import load_dotenv

from database import init_db
from message_sandeco import MessageSandeco
from send_sandeco import SendSandeco
from bot_assistant import responder, validar_openai
from reminders import iniciar_scheduler
from services import pacientes, dashboard
from services.audio_transcricao import transcrever_mensagem
from utils.whatsapp_destino import resolver_telefone_envio, numero_whatsapp_valido
from utils.dedup import ja_processada

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env", override=True)

app = Flask(__name__)
sender = SendSandeco()


def salvar_mensagem(telefone, direcao, conteudo):
    try:
        from database import get_db

        db = get_db()
        cur = db.cursor()
        cur.execute(
            "INSERT INTO clinica_mensagens (telefone, direcao, conteudo) VALUES (%s, %s, %s)",
            (telefone, direcao, conteudo),
        )
        db.commit()
        cur.close()
        db.close()
    except Exception as e:
        print(f"Erro ao salvar mensagem: {e}")


def _obter_texto_mensagem(msg):
    if msg.message_type in (
        MessageSandeco.TYPE_TEXT,
        MessageSandeco.TYPE_EXTENDED_TEXT,
    ):
        return msg.text_message

    if msg.message_type == MessageSandeco.TYPE_AUDIO:
        texto = transcrever_mensagem(msg)
        if texto:
            print(f"[audio] transcrito: {texto[:80]}...")
            return texto
        return None

    return None


@app.route("/messages-upsert", methods=["POST"])
def webhook():
    telefone = None
    texto = None
    try:
        data = request.get_json()
        if not data:
            return "", 200

        msg = MessageSandeco(data)
        if msg.from_me:
            return "", 200

        telefone = resolver_telefone_envio(
            msg.remote_jid,
            msg.remote_jid_alt,
            msg.push_name,
            msg.phone_envio or msg.phone,
        )

        texto = _obter_texto_mensagem(msg)

        if ja_processada(msg.message_id, telefone, texto or ""):
            return "", 200

        if not telefone or not numero_whatsapp_valido(telefone):
            print(f"[webhook] Numero invalido jid={msg.remote_jid} push={msg.push_name}")
            return "", 200

        if not texto:
            if msg.message_type == MessageSandeco.TYPE_AUDIO:
                sender.textMessage(
                    number=telefone,
                    msg=(
                        "Recebi seu audio!\n\n"
                        "Por enquanto entendo melhor *texto*. "
                        "Pode digitar ou mandar *menu*.\n\n"
                        "_(Audio automatico em breve — precisa ativar base64 no webhook da Evolution)_"
                    ),
                )
            return "", 200

        print(f"[{telefone}] ({msg.remote_jid}): {texto}")

        salvar_mensagem(telefone, "recebida", texto)
        resposta = responder(telefone, texto, msg.push_name)
        print(f"[bot]: {resposta[:120]}...")

        salvar_mensagem(telefone, "enviada", resposta)
        sender.textMessage(number=telefone, msg=resposta, remote_jid=msg.remote_jid)

    except Exception as e:
        print(f"Erro no webhook: {e}")
        import traceback

        traceback.print_exc()
        try:
            if telefone and numero_whatsapp_valido(telefone) and texto:
                sender.textMessage(
                    number=telefone,
                    msg="Ops, deu um erro aqui. Digite *menu* de novo.",
                )
        except Exception as err_envio:
            print(f"Erro ao enviar fallback WhatsApp: {err_envio}")

    return "", 200


@app.route("/", methods=["GET"])
def health():
    return {
        "status": "ok",
        "bot": "Clinica Sorriso+ - Odontologia",
        "modulos": ["agenda", "pacientes", "prontuario", "financeiro", "estoque"],
        "audio": "transcricao se base64 no webhook",
    }, 200


@app.route("/dashboard", methods=["GET"])
def api_dashboard():
    return jsonify(dashboard.indicadores())


@app.route("/api/paciente/<telefone>", methods=["GET"])
def api_paciente(telefone):
    p = pacientes.get_por_telefone(telefone)
    if not p:
        return jsonify({"erro": "nao encontrado"}), 404
    for k, v in list(p.items()):
        if hasattr(v, "isoformat"):
            p[k] = v.isoformat()
    return jsonify(p)


if __name__ == "__main__":
    init_db()
    ok, msg = validar_openai()
    print(f"[openai] {msg}" if ok else f"[openai] AVISO: {msg}")
    iniciar_scheduler()
    port = int(os.getenv("FLASK_PORT", 5000))
    print(f"Bot Clinica Sorriso+ na porta {port}")
    print(f".env carregado de: {BASE_DIR / '.env'}")
    print("Endpoints: / | /dashboard | /messages-upsert")
    app.run(host="0.0.0.0", port=port, debug=False)
