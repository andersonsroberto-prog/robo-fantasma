"""Diz ao agendamento se há candle novo para processar. Assim ele pode tentar de 10 em 10 minutos sem repetir trabalho."""
import json
import os
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
H1 = 3600 * 1000


def precisa(arquivo, campo, passo, agora):
    try:
        with open(os.path.join(AQUI, "docs", arquivo), encoding="utf-8") as f:
            return json.load(f)[campo] < agora - agora % passo
    except (OSError, KeyError, ValueError):
        return True


if __name__ == "__main__":
    agora, manual = int(time.time() * 1000), os.environ.get("EVENTO") != "schedule"
    print("robo=" + ("sim" if manual or precisa("dados.json", "atualizado", 4 * H1, agora) else "nao"))
    print("orbita=" + ("sim" if manual or precisa("orbita.json", "fechou", H1, agora) else "nao"))
