"""Evita processar a mesma mensagem do webhook mais de uma vez."""
import time

_cache = {}
TTL_SEGUNDOS = 90


def _limpar():
    agora = time.time()
    expirados = [k for k, v in _cache.items() if agora - v > TTL_SEGUNDOS]
    for k in expirados:
        del _cache[k]


def ja_processada(message_id, telefone=None, texto=None):
    _limpar()
    if message_id:
        if message_id in _cache:
            return True
        _cache[message_id] = time.time()
        return False

    if telefone and texto:
        chave = f"{telefone}:{texto.strip().lower()}"
        agora = time.time()
        if chave in _cache and agora - _cache[chave] < 3:
            return True
        _cache[chave] = agora
    return False
