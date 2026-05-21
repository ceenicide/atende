import os
from datetime import datetime
from apscheduler.schedulers.background import BackgroundScheduler

from services import agenda
from send_sandeco import SendSandeco

sender = SendSandeco()
scheduler = BackgroundScheduler()


def enviar_lembretes_24h():
    for c in agenda.consultas_para_lembrete_24h():
        try:
            inicio = c["inicio"]
            if isinstance(inicio, str):
                inicio_fmt = inicio
            else:
                inicio_fmt = inicio.strftime("%d/%m/%Y as %H:%M")
            msg = (
                f"Ola {c['nome']}! Lembrete da Clinica Sorriso+:\n\n"
                f"Consulta: {c.get('procedimento', 'odontologica')}\n"
                f"Data: {inicio_fmt}\n"
                f"Dentista: {c.get('dentista', '')}\n\n"
                f"Responda *CONFIRMAR {c['id']}* para confirmar presenca."
            )
            sender.textMessage(number=c["telefone"], msg=msg)
            agenda.marcar_lembrete_24h(c["id"])
            print(f"[lembrete] 24h enviado consulta #{c['id']}")
        except Exception as e:
            print(f"[lembrete] erro consulta #{c.get('id')}: {e}")


def enviar_lembretes_retorno():
    for c in agenda.consultas_retorno_6_meses():
        try:
            msg = (
                f"Ola {c['nome']}! Da Clinica Sorriso+:\n\n"
                f"Ja se passaram 6 meses desde sua ultima consulta. "
                f"Que tal agendar seu retorno preventivo?\n\n"
                f"Responda *agendar* que eu ajudo!"
            )
            sender.textMessage(number=c["telefone"], msg=msg)
            agenda.marcar_lembrete_retorno(c["id"])
            print(f"[lembrete] retorno 6m consulta #{c['id']}")
        except Exception as e:
            print(f"[lembrete] retorno erro: {e}")


def iniciar_scheduler():
    if scheduler.running:
        return
    scheduler.add_job(enviar_lembretes_24h, "interval", minutes=30, id="lembrete_24h")
    scheduler.add_job(enviar_lembretes_retorno, "cron", hour=9, minute=0, id="lembrete_retorno")
    scheduler.start()
    print("[scheduler] Lembretes automaticos ativos.")
