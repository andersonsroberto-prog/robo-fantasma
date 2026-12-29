"""Sala de Previsão: o leque de futuros do Kronos, a cada 4 horas, para as 10 moedas.

`python kronos_vivo.py prever pasta` roda o modelo (só leitura). `python kronos_vivo.py publicar pasta` prepara os leques, que vão
para o ramo `previsoes` (um commit só, trocado a cada vez, para o repositório não crescer), e confere as previsões antigas. O placar só conta a previsão da abertura do dia (UTC), uma por dia, como no teste.
"""
import glob
import json
import os
import sys
import time

import okx
from motor import DIA

AQUI = os.path.dirname(os.path.abspath(__file__))
H1 = 3600 * 1000
FUTUROS, DESENHO, VELAS = 1000, 500, 60


def prever(pasta):
    import numpy as np
    import kronos_motor as K
    import kronos_prever as V
    agora = int(time.time() * 1000)
    modelo, tok = K.carregar()
    os.makedirs(pasta, exist_ok=True)
    for j, m in enumerate(okx.MOEDAS):
        s1 = okx.candles(m, agora - 530 * H1, None, okx.ler, "1H", volume=True)
        s4 = okx.candles(m, agora - 520 * DIA, None, okx.ler, "4H", volume=True)
        fim, visoes = {v[0]: v[4] for v in s1}, {}
        for i, (nome, (h, n, p)) in enumerate(V.VISOES.items()):
            v = s1 if h == 1 else V.juntar(s4, h, 4)
            quando = agora - agora % (max(h, 4) * H1)
            e = V.entrada(dict(v=v, onde={x[0]: k for k, x in enumerate(v)}), h * H1, n, p, quando)
            if not e:
                print(m, nome, "histórico incompleto")
                continue
            if not j and not i:
                print("diferença para o original:", K.conferir(modelo, tok, *e))
            if j < 3 and nome == "7 dias":
                print("sorteio contra o original, em erros-padrão:", round(K.conferir_sorteio(modelo, tok, *e), 2))
            fech = np.array([x[3] for x in e[0]])
            sem = quando // H1 * 100 + j * 10 + i
            c = K.futuros(modelo, tok, *e, FUTUROS, sem)[:, :, 3] / fech[-1] - 1
            rep = V.replay(fech, p, FUTUROS * 2, np.random.default_rng(sem))
            visoes[nome] = dict(quando=quando, horas=h, passos=p, preco=float(fech[-1]), kronos=V.resumo((c[:, -1] + 1) * fech[-1], fech[-1]), replay=V.resumo(rep, fech[-1]),
                                faixa=[[round(float(x) * 1e4) for x in np.percentile(c[:, k], (10, 25, 50, 75, 90))] for k in range(p)],
                                caminhos=[[round(float(x) * 1e4) for x in l] for l in c[:DESENHO]],
                                velas=[[quando - (VELAS - k) * h * H1] + [round((x - fech[-1]) / fech[-1] * 1e4) for x in l[:4]] for k, l in enumerate(e[0][-VELAS:])])
        json.dump(dict(moeda=m, gerado=agora, visoes=visoes), open(os.path.join(pasta, m + ".json"), "w"), separators=(",", ":"))
        print(m, {n: v["kronos"][0] for n, v in visoes.items()}, flush=True)


def conferir(lista, precos, agora):
    """Preenche o que aconteceu de verdade em cada previsão vencida."""
    for x in lista:
        if x.get("real") is None and x["quando"] + x["horas"] * x["passos"] * H1 <= agora:
            p = precos.get(x["moeda"], {}).get(x["quando"] + x["horas"] * x["passos"] * H1 - H1)
            if p:
                x["real"] = round(p / x["preco"] - 1, 5)
    return lista


def resumo_placar(lista):
    out = {}
    for x in lista:
        if x.get("real") is None:
            continue
        o = out.setdefault(x["prazo"], dict(n=0, certo=0, faixa=0))
        o["n"] += 1
        o["certo"] += (x["p"] > .5) == (x["real"] > 0)
        o["faixa"] += x["baixo"] <= x["real"] <= x["alto"]
    return out


def publicar(pasta):
    novas = [json.load(open(f)) for f in sorted(glob.glob(os.path.join(pasta, "**", "*.json"), recursive=True))]
    ordem = {m: i for i, m in enumerate(okx.MOEDAS)}
    novas.sort(key=lambda d: ordem[d["moeda"]])
    capa = [dict(moeda=d["moeda"], **{n: dict(p=v["kronos"][0], r=v["replay"][0]) for n, v in d["visoes"].items()}) for d in novas]
    json.dump(dict(gerado=max(d["gerado"] for d in novas), moedas=capa), open(os.path.join(pasta, "capa.json"), "w"), separators=(",", ":"))
    arq = os.path.join(AQUI, "docs", "previsao", "placar.json")
    os.makedirs(os.path.dirname(arq), exist_ok=True)
    lista = json.load(open(arq))["previsoes"] if os.path.exists(arq) else []
    ja = {(x["moeda"], x["prazo"], x["quando"]) for x in lista}
    for d in novas:
        for n, v in d["visoes"].items():
            if v["quando"] % DIA == 0 and (d["moeda"], n, v["quando"]) not in ja:
                lista.append(dict(moeda=d["moeda"], prazo=n, quando=v["quando"], horas=v["horas"], passos=v["passos"], preco=v["preco"], p=v["kronos"][0], replay=v["replay"][0], baixo=v["kronos"][1], alto=v["kronos"][5], real=None))
    agora = int(time.time() * 1000)
    vencidas = [x for x in lista if x["real"] is None and x["quando"] + x["horas"] * x["passos"] * H1 <= agora]
    precos = {m: {v[0]: v[4] for v in okx.candles(m, min(x["quando"] for x in vencidas if x["moeda"] == m), None, okx.ler, "1H")} for m in {x["moeda"] for x in vencidas}}
    conferir(lista, precos, agora)
    json.dump(dict(placar=resumo_placar(lista), previsoes=lista[-3000:]), open(arq, "w"), separators=(",", ":"))
    print("previsões guardadas:", len(lista), "conferidas:", resumo_placar(lista))


if __name__ == "__main__":
    {"prever": prever, "publicar": publicar}[sys.argv[1]](sys.argv[2])
