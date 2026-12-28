"""Gera docs/dados.json de exemplo, com preços aleatórios. A primeira rodada real apaga isto."""
import os, sys, time
sys.path[:0] = [os.path.dirname(__file__), os.path.dirname(os.path.dirname(__file__))]
import okx, rodada
from motor import H4, rodar
from precos import serie
PRECO = dict(BTC=48000, ETH=1900, SOL=90, XRP=1.2, DOGE=.11, ADA=.4, LINK=11, LTC=70, AVAX=12, BCH=380)
fim = int(time.time() * 1000); fim -= fim % (24 * 3600 * 1000)
n = 210 + 47 * 6
s = {m: serie(n, 2026 + k, vol=.013, preco=PRECO[m], t0=fim - n * H4) for k, m in enumerate(okx.MOEDAS)}
ini = s["BTC"][210][0]
d = rodada.pacote(rodar(s, rodada.C, ini), s, ini, "teste", [])
d["demo"] = dict(ligada=False, parada=False, relato=[])
rodada.gravar("dados.json", d)
print({k: d[k] for k in ("sorte",)}, d["tendencia"]["valor"], d["acaso"]["valor"], d["tendencia"]["operacoes"], len(d["tendencia"]["abertas"]), d["tendencia"]["recusas"])
