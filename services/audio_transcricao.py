"""Transcreve audio do WhatsApp via OpenAI Whisper (quando base64 vem no webhook)."""
import io
import os
import tempfile
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv(Path(__file__).resolve().parent.parent / ".env", override=True)


def transcrever_mensagem(msg):
    """
    Retorna texto transcrito ou None.
    Precisa de base64 no payload (webhookBase64=true na Evolution)
    ou evolucao futura com download de midia.
    """
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key or api_key.startswith("sk-xxxx"):
        return None

    audio_bytes = None
    if getattr(msg, "audio_base64_bytes", None):
        import base64

        try:
            raw = msg.audio_base64_bytes
            audio_bytes = base64.b64decode(raw) if isinstance(raw, str) else raw
        except Exception:
            pass

    if not audio_bytes:
        return None

    try:
        client = OpenAI(api_key=api_key)
        with tempfile.NamedTemporaryFile(suffix=".ogg", delete=False) as tmp:
            tmp.write(audio_bytes)
            path = tmp.name
        with open(path, "rb") as f:
            r = client.audio.transcriptions.create(
                model="whisper-1",
                file=f,
                language="pt",
            )
        os.unlink(path)
        texto = (r.text or "").strip()
        return texto if texto else None
    except Exception as e:
        print(f"[audio] erro transcricao: {e}")
        return None
