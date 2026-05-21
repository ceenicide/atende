import os
from pathlib import Path

import requests
from dotenv import load_dotenv
from evolutionapi.client import EvolutionClient
from evolutionapi.models.message import TextMessage, MediaMessage
from evolutionapi.exceptions import EvolutionAPIError

from utils.whatsapp_destino import normalizar_numero


class SendSandeco:

    def __init__(self) -> None:
        load_dotenv(Path(__file__).resolve().parent / ".env", override=True)
        self.evo_api_token = os.getenv("EVO_API_TOKEN")
        self.evo_instance_id = os.getenv("EVO_INSTANCE_NAME")
        self.evo_instance_token = os.getenv("EVO_INSTANCE_TOKEN")
        self.evo_base_url = os.getenv("EVO_BASE_URL", "").rstrip("/")

        self.client = EvolutionClient(
            base_url=self.evo_base_url,
            api_token=self.evo_api_token,
        )

    def textMessage(self, number, msg, mentions=None, remote_jid=None):
        mentions = mentions or []
        numero = normalizar_numero(number)
        if not numero:
            raise ValueError(f"Numero invalido para envio: {number!r} (jid={remote_jid})")

        url = f"{self.evo_base_url}/message/sendText/{self.evo_instance_id}"
        headers = {
            "apikey": self.evo_instance_token or self.evo_api_token,
            "Content-Type": "application/json",
        }
        payload = {"number": numero, "text": msg}

        response = requests.post(url, headers=headers, json=payload, timeout=30)
        if not response.ok:
            detalhe = response.text[:300]
            print(f"[evolution] ERRO {response.status_code} envio para {numero}: {detalhe}")
            raise EvolutionAPIError(
                f"Falha ao enviar WhatsApp ({response.status_code}): {detalhe}"
            )

        data = response.json()
        print(f"[evolution] Mensagem enviada para {numero}")
        return data

    def image(self, number, image_file, caption=""):
        if not os.path.exists(image_file):
            raise FileNotFoundError(f"Arquivo '{image_file}' nao encontrado.")
        media_message = MediaMessage(
            number=normalizar_numero(number),
            mediatype="image",
            mimetype="image/jpeg",
            caption=caption,
            fileName=os.path.basename(image_file),
            media="",
        )
        self.client.messages.send_media(
            self.evo_instance_id,
            media_message,
            self.evo_instance_token,
            image_file,
        )
        return "Imagem enviada"

    def audio(self, number, audio_file):
        if not os.path.exists(audio_file):
            raise FileNotFoundError(f"Arquivo '{audio_file}' nao encontrado.")
        audio_message = {
            "number": normalizar_numero(number),
            "mediatype": "audio",
            "mimetype": "audio/mpeg",
            "caption": "",
        }
        self.client.messages.send_whatsapp_audio(
            self.evo_instance_id,
            audio_message,
            self.evo_instance_token,
            audio_file,
        )
        return "Audio enviado"

    def document(self, number, document_file, caption=""):
        if not os.path.exists(document_file):
            raise FileNotFoundError(f"Arquivo '{document_file}' nao encontrado.")
        media_message = MediaMessage(
            number=normalizar_numero(number),
            mediatype="document",
            mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            caption=caption,
            fileName=os.path.basename(document_file),
            media="",
        )
        self.client.messages.send_media(
            self.evo_instance_id,
            media_message,
            self.evo_instance_token,
            document_file,
        )
        return "Documento enviado"
