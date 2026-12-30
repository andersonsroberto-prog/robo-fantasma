"""Cenários ao vivo para o Caçador: Kronos e replay olham os ativos que estão mais perto de uma entrada.

`python cenarios_vivo.py ver` diz se há varredura nova. `prever pasta` roda o modelo (só leitura). `publicar pasta` registra, uma vez só,
o que cada analista achou de cada entrada confirmada. O desenho vai para o ramo `cenarios` (um commit só, trocado a cada vez).
"""
import json
import os
import sys
import time
import urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
RAMO = "https://raw.githubusercontent.com/andersonsroberto-prog/robo-fantasma/cenarios/cenarios.json"
SEMPRE, MAXIMO, DESENHO = ("XAU", "XAG", "BTC"), 14, 60
PERTO = ("confirmou", "encostou", "chegando", "tendencia")


def ler_cacador():
    return json.load(open(os.path.join(AQUI, "docs", "cacador.json"), encoding="utf-8"))


def ver():
    try:
        feito = json.load(urllib.request.urlopen(f"{RAMO}?{int(time.time())}", timeout=20))["fechou"]
    except Exception:
        feito = 0
    print("novo=" + ("sim" if ler_cacador()["fechou"] > feito else "nao"))


def escolher(d):
    """Os confirmados primeiro, depois quem tem posição aberta, os fixos e os que estão mais perto."""
    abertas = {t["ativo"] for t in d["ops"] if t["aberta"]}
    peso = lambda x: 0 if x["estagio"] == "confirmou" else 1 if x["ativo"] in abertas else 2 if x["nome"] in SEMPRE else 3
    serve = [x for x in d["ativos"] if x["estagio"] in PERTO or x["ativo"] in abertas or x["nome"] in SEMPRE]
    return sorted(serve, key=peso)[:MAXIMO]


def desenhar(k, preco, lado, dist):
    """Os primeiros futuros, cada um cortado no candle em que bateu no alvo (1) ou no stop (-1)."""
    import cenarios as S
    alvo, stop, onde = S.batidas(k[:DESENHO], preco, lado, dist)
    fim = [1 if a else -1 if b else 0 for a, b in zip(alvo, stop)]
    return [[round(float(p) / preco * 1e4 - 1e4) for p in c[:n, 3]] for c, n in zip(k[:DESENHO], onde)], fim


def prever(pasta):
    import numpy as np
    import cacador as C
    import cacador_vivo as V
    import cenarios as S
    import kronos_motor as K
    import okx
    from motor import DIA
    d = ler_cacador()
    modelo, tok = K.carregar()
    out, H1 = [], S.H1
    for n, x in enumerate(escolher(d)):
        fim = x["fechou"]
        s = [v for v in okx.candles(x["ativo"], fim - fim % DIA - 82 * DIA, None, okx.ler, "1H", volume=True) if v[0] < fim]
        e = S.contexto(s, len(s) - 1)
        if not e or s[-1][0] + H1 != fim:
            print(x["nome"], "histórico curto")
            continue
        if not n:
            dif = K.conferir(modelo, tok, *e)
            print("diferença para o programa original:", dif)
            assert dif < 1e-3
        m, i = C.Mapa(s, V.custo_de(x["nome"])), len(s) - 1
        topo = next((t for k, y, t in m.sinais[-3:] if k == i and y == x["lado"]), None)
        preco, dist, sem = s[i][4], m.risco(i, x["lado"], topo), fim // H1 % 10 ** 8
        k = K.futuros(modelo, tok, *e, S.FUTUROS, sem)[:, :, :4]
        r = S.replay(e[0], S.FUTUROS, np.random.default_rng(sem))
        (ck, fk), (cr, fr) = (desenhar(z, preco, x["lado"], dist) for z in (k, r))
        out.append(dict(ativo=x["ativo"], lado=x["lado"], preco=preco, dist=dist, nota=x["nota"], confirmou=x["estagio"] == "confirmou", sinal=s[i][0], kronos=S.desfecho(k, preco, x["lado"], dist), replay=S.desfecho(r, preco, x["lado"], dist),
                        leques=dict(kronos=dict(caminhos=ck, fim=fk), replay=dict(caminhos=cr, fim=fr))))
        print(x["nome"], "kronos", out[-1]["kronos"], "replay", out[-1]["replay"], flush=True)
    os.makedirs(pasta, exist_ok=True)
    json.dump(dict(fechou=d["fechou"], futuros=S.FUTUROS, ativos=out), open(os.path.join(pasta, "cenarios.json"), "w"), separators=(",", ":"))


def registrar(lista, novos):
    ja = {(x["ativo"], x["sinal"]) for x in lista}
    return lista + [{k: x[k] for k in ("ativo", "sinal", "lado", "nota", "kronos", "replay")} for x in novos if x["confirmou"] and (x["ativo"], x["sinal"]) not in ja]


def publicar(pasta):
    d = json.load(open(os.path.join(pasta, "cenarios.json")))
    arq = os.path.join(AQUI, "docs", "cenarios_vivo.json")
    lista = json.load(open(arq))["registros"] if os.path.exists(arq) else []
    nova = registrar(lista, d["ativos"])
    if len(nova) != len(lista) or not os.path.exists(arq):
        json.dump(dict(registros=nova), open(arq, "w"), separators=(",", ":"))
    print("registros:", len(nova))


if __name__ == "__main__":
    {"ver": ver, "prever": prever, "publicar": publicar}[sys.argv[1]](*sys.argv[2:])
