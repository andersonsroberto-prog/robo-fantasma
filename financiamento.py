"""Financiamento: comprar a moeda à vista, vender a mesma quantia no contrato e receber a taxa que os comprados pagam.

O Anderson aprovou o teste em 31/12/2026. Escrito antes de ver qualquer resultado. Não tenta adivinhar o preço: se a moeda sobe,
o que se ganha à vista se perde no contrato, e o contrário. O lucro é a taxa de financiamento, paga a cada 8 horas (ou menos).

Dados: arquivo público da Binance (data.binance.vision), candles de 8 horas do contrato e do à vista e todos os pagamentos.
Para não escolher só quem sobreviveu, as moedas são todas as que já tinham contrato em janeiro de 2021, inclusive as que morreram.
Conta: de cada $100, $66,67 viram moeda à vista e $33,33 ficam de garantia do contrato (alavancagem de 2 vezes nele).
  A garantia é conferida em toda máxima de 8 horas. Se cair a 2,5% da posição, o contrato é liquidado e a garantia se perde.
  Abaixo de 25% ou acima de 100% da posição, vende ou compra um pouco dos dois lados para voltar aos 50%, pagando taxa.
Custos por ponta: 0,10% à vista e 0,055% no contrato, mais escorregão de 0,01% (BTC e ETH) ou 0,05% (as outras).
Dinheiro parado não rende nada. O rival é a renda fixa: o título de 3 meses dos Estados Unidos (^IRX), porque o risco só vale se pagar mais.

Três regras, uma versão de cada. A média é a dos últimos 7 dias, em taxa ao ano:
  sempre   metade em BTC, metade em ETH, o tempo todo
  paga     BTC e ETH, cada um só enquanto a média paga: entra com 10% ao ano ou mais, sai abaixo de 3%
  varre    até 5 moedas de uma vez, as que mais pagam: entra com 20% ou mais, sai abaixo de 5%. Só contrato que gira US$ 50 milhões por dia
Os cortes vêm da taxa, não do resultado: entrar e sair custa uns 0,4% da posição, ou 15 dias a 10% ao ano.
Régua, com estudo de 2021 a 2023 e conferência em 2024 e 2025:
  1. render mais que a renda fixa nos dois períodos, já com custos
  2. certeza de 95% no estudo e 80% na conferência de que essa sobra não é sorte, sorteando trechos de 12 semanas seguidas
  3. pior queda de 10% nos dois períodos
  Quem passa vai para a prova final em 2026, com a mesma régua da conferência, uma vez só. "Aprovada" só com a prova final e
  98,3% de certeza nos 5 anos juntos (5% dividido por 3).
O que eu já sabia pela web antes de escrever: a taxa caiu para perto de 4% ao ano no fim de 2025 e, na queda de 10/10/2025, corretoras
fecharam à força contratos vendidos de quem fazia isto. Esse fechamento forçado não aparece nestes dados: é risco que o teste não mede.
"""
import csv
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor

import numpy as np

AQUI, H8, DIA = os.path.dirname(os.path.abspath(__file__)), 8 * 3600000, 86400000
VISAO, LISTA = "https://data.binance.vision/data/", "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
ALAV, MANTEM, BAIXA, ALTA = 2, .025, .25, 1.0
TX_VISTA, TX_CONTRATO = .0010, .00055
GRANDES = ("BTCUSDT", "ETHUSDT")
ANO = 365 / 7
REGRAS = {"sempre": dict(nome="Sempre ligado, BTC e ETH", vagas=2, entra=None, sai=None, todas=False),
          "paga": dict(nome="Só quando paga, BTC e ETH", vagas=2, entra=.10, sai=.03, todas=False),
          "varre": dict(nome="As 5 que mais pagam", vagas=5, entra=.20, sai=.05, todas=True)}
GIRO, TENTATIVAS, JANELA = 5e7, 3, 21
ms = lambda a, m=1: int(np.datetime64(f"{a}-{m:02d}-01").astype("datetime64[ms]").astype(np.int64))
PERIODOS = [("estudo", ms(2021), ms(2024)), ("conferencia", ms(2024), ms(2026))]
FINAL = ("final", ms(2026), ms(2026, 12))


# ---- leitura
def pegar(url):
    for k in range(5):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=40).read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
        except Exception:
            pass
        time.sleep(1 + 2 * k)
    raise RuntimeError("não respondeu: " + url)


def contratos_de(mes):
    """Todos os contratos em USDT com financiamento pago naquele mês, vivos hoje ou não."""
    achados, marca = set(), ""
    while True:
        b = pegar(f"{LISTA}?prefix=data/futures/um/monthly/fundingRate/&marker={marca}").decode()
        chaves = re.findall(r"<Key>([^<]+)</Key>", b)
        achados |= {k.split("/")[-2] for k in chaves if k.endswith(f"-fundingRate-{mes}.zip")}
        if "<IsTruncated>true" not in b or not chaves:
            return sorted(s for s in achados if s.endswith("USDT"))
        marca = chaves[-1]


def linhas(url):
    b = pegar(url)
    if not b:
        return []
    z = zipfile.ZipFile(io.BytesIO(b))
    return [r for r in csv.reader(io.TextIOWrapper(z.open(z.namelist()[0]))) if r and r[0][:1].isdigit()]


def tempo(x):
    t = int(x)
    return t // 1000 if t > 10 ** 14 else t                              # os arquivos à vista de 2025 em diante vêm em microssegundos


def baixar(simbolo, meses):
    c = {}
    for tipo, pasta in (("vista", "spot/monthly/klines/{0}/8h/{0}-8h-{1}.zip"), ("contrato", "futures/um/monthly/klines/{0}/8h/{0}-8h-{1}.zip"), ("taxa", "futures/um/monthly/fundingRate/{0}/{0}-fundingRate-{1}.zip")):
        c[tipo] = [r for m in meses for r in linhas(VISAO + pasta.format(simbolo, m))]
    return c


def montar(dados, de, ate):
    """Matrizes [moeda, instante de 8 horas]. O pagamento feito no instante k+1 entra no trecho k, que é quem estava posicionado."""
    nomes, n = list(dados), (ate - de) // H8
    M = {k: np.full((len(nomes), n), np.nan) for k in ("so", "sc", "fo", "fh", "fc", "giro")}
    M["taxa"] = np.zeros((len(nomes), n))
    for i, s in enumerate(nomes):
        for r in dados[s]["vista"]:
            k = (tempo(r[0]) - de) // H8
            if 0 <= k < n and float(r[4]) > 0:
                M["so"][i, k], M["sc"][i, k] = float(r[1]), float(r[4])
        for r in dados[s]["contrato"]:
            k = (tempo(r[0]) - de) // H8
            if 0 <= k < n and float(r[4]) > 0:
                M["fo"][i, k], M["fh"][i, k], M["fc"][i, k], M["giro"][i, k] = float(r[1]), float(r[2]), float(r[4]), float(r[7])
        for r in dados[s]["taxa"]:
            k = (tempo(r[0]) - 60000 - de) // H8
            if 0 <= k < n:
                M["taxa"][i, k] += float(r[2])
    ok = ~np.isnan(M["so"]) & ~np.isnan(M["fo"])
    for k in ("so", "sc", "fo", "fh", "fc"):
        M[k][~ok] = np.nan
    return nomes, M, ok


# ---- a conta
class Posicao:
    def __init__(self, i, k, valor, s, f, grande):
        self.i, self.k, self.inicio, self.recebido, self.custos, self.ajustes = i, k, valor, 0.0, 0.0, 0
        self.esc = .0001 if grande else .0005
        self.q = valor / (1 + 1 / ALAV) / s
        c = self.custo(self.q, s, f)
        self.e = valor - self.q * s - c
        self.custos += c
        self.f = f

    def custo(self, q, s, f):
        return q * (s * (TX_VISTA + self.esc) + f * (TX_CONTRATO + self.esc))

    def trecho(self, alta, s, f, taxa):
        """Passa um trecho de 8 horas. Devolve False se o contrato foi liquidado (sobra só a moeda à vista)."""
        if self.e - self.q * (alta - self.f) < MANTEM * self.q * alta:
            self.e = 0.0
            return False
        self.e -= self.q * (f - self.f)
        self.e += taxa * self.q * f
        self.recebido += taxa * self.q * f
        self.f = f
        return True

    def valor(self, s):
        return self.q * s + self.e

    def ajustar(self, s):
        m = self.e / (self.q * self.f)
        if BAIXA <= m <= ALTA:
            return
        novo = max(0.0, self.valor(s)) / (1 + 1 / ALAV) / s
        c = self.custo(abs(novo - self.q), s, self.f)
        self.e += (self.q - novo) * s - c
        self.custos += c
        self.q, self.ajustes = novo, self.ajustes + 1


def simular(nomes, M, ok, regra, k0, k1, taxas=True):
    """Curva do capital (começa em 1) em cada instante de k0 a k1 e a lista de operações."""
    r, n = REGRAS[regra], M["so"].shape[1]
    soma = np.cumsum(np.concatenate([np.zeros((len(nomes), 1)), M["taxa"]], 1), 1)
    ultimo = np.array([np.max(np.nonzero(o)[0]) if o.any() else -1 for o in ok])
    caixa, pos, curva, ops, usado = 1.0, {}, [1.0], [], 0
    cand = range(len(nomes)) if r["todas"] else [nomes.index(s) for s in GRANDES if s in nomes]

    def fechar(p, k, s, f, motivo):
        nonlocal caixa
        c = p.custo(p.q, s, f) if motivo != "liquidada" else p.q * s * (TX_VISTA + p.esc)
        p.custos += c
        v = p.valor(s) - c
        caixa += v
        ops.append(dict(moeda=nomes[p.i][:-4], de=p.k, ate=k, r=v / p.inicio - 1, recebido=p.recebido / p.inicio, custos=p.custos / p.inicio, ajustes=p.ajustes, motivo=motivo))
        del pos[p.i]

    for k in range(k0, k1):
        # decide na abertura do trecho k, com os pagamentos já feitos até ali
        media = (soma[:, k] - soma[:, max(0, k - JANELA)]) * ANO if k >= JANELA else np.zeros(len(nomes))
        for p in list(pos.values()):
            if ok[p.i, k] and r["sai"] is not None and media[p.i] < r["sai"]:
                fechar(p, k, M["so"][p.i, k], M["fo"][p.i, k], "parou de pagar")
        livres = [i for i in cand if i not in pos and ok[i, k] and k < ultimo[i]]
        if r["entra"] is not None:
            livres = [i for i in livres if k >= JANELA and ok[i, k - JANELA:k].all() and media[i] >= r["entra"]]
        if r["todas"]:
            livres = [i for i in livres if np.nansum(M["giro"][i, k - JANELA:k]) / 7 >= GIRO]
        for i in sorted(livres, key=lambda i: -media[i])[:r["vagas"] - len(pos)]:
            total = caixa + sum(p.valor(M["so"][p.i, k] if ok[p.i, k] else M["so"][p.i, :k + 1][ok[p.i, :k + 1]][-1]) for p in pos.values())
            v = min(caixa, total / r["vagas"])
            if v < .01 * total:
                continue
            caixa -= v
            pos[i] = Posicao(i, k, v, M["so"][i, k], M["fo"][i, k], nomes[i] in GRANDES)
        usado += len(pos) / r["vagas"]
        total = caixa
        for p in list(pos.values()):
            i = p.i
            if not ok[i, k]:                                             # sem negócio neste trecho: a posição espera
                total += p.valor(M["so"][i, :k][ok[i, :k]][-1])
                continue
            acabou = k >= ultimo[i] or k + 1 >= n
            s, f = (M["sc"][i, k], M["fc"][i, k]) if acabou or not ok[i, k + 1] else (M["so"][i, k + 1], M["fo"][i, k + 1])
            if not p.trecho(M["fh"][i, k], s, f, M["taxa"][i, k]):
                antes = caixa
                fechar(p, k + 1, s, f, "liquidada")
                total += caixa - antes
            elif acabou or k == k1 - 1:
                antes = caixa
                fechar(p, k + 1, s, f, "fim")
                total += caixa - antes
            else:
                p.ajustar(s)
                total += p.valor(s)
        curva.append(total)
    return np.array(curva), ops, usado / max(1, k1 - k0)


# ---- a régua
def renda_fixa(irx, de, ate):
    """Rendimento de cada dia do título de 3 meses. `irx`: [ts, ..., taxa em %]."""
    d, out, j, v = [(x[0], x[4] / 100 / 365) for x in irx], [], 0, 0.0
    for t in range(de, ate, DIA):
        while j < len(d) and d[j][0] <= t:
            v, j = d[j][1], j + 1
        out.append(v)
    return np.array(out)


def certeza(sobra, vezes=20000, bloco=84):
    """Chance de a sobra média ser positiva, sorteando com repetição trechos de 12 semanas seguidas (em círculo)."""
    g, n = np.random.default_rng(7), len(sobra)
    c = np.cumsum(np.concatenate([[0], sobra, sobra[:bloco]]))
    ini = g.integers(0, n, (vezes, max(1, round(n / bloco))))
    m = (c[ini + bloco] - c[ini]).sum(1)
    return float((m > 0).mean())


def medir(curva, ops, usado, fixa):
    dia = curva[::3]
    r = dia[1:] / dia[:-1] - 1
    f = fixa[:len(r)]
    anos = len(r) / 365
    pico = np.maximum.accumulate(curva)
    return dict(ao_ano=round(float((dia[-1] / dia[0]) ** (1 / anos) - 1), 4), fixa_ao_ano=round(float(np.prod(1 + f) ** (1 / anos) - 1), 4), certeza=round(certeza(r - f), 4), queda=round(float(1 - (curva / pico).min()), 4),
                operacoes=len(ops), usado=round(usado, 3), liquidadas=sum(o["motivo"] == "liquidada" for o in ops), dias_negativos=round(float((r < 0).mean()), 3)), r - f


def rodar_periodo(nomes, M, ok, regra, de, a, b, irx):
    k0, k1 = (a - de) // H8, min((b - de) // H8, M["so"].shape[1])
    curva, ops, usado = simular(nomes, M, ok, regra, k0, k1)
    z, sobra = medir(curva, ops, usado, renda_fixa(irx, a, b))
    z["anos"] = {}
    for y in range(2021, 2027):
        i, j = (ms(y) - a) // H8, (ms(y + 1) - a) // H8
        if 0 <= i < len(curva) - 1:
            j = min(j, len(curva) - 1)
            z["anos"][y] = round(float(curva[j] / curva[i] - 1), 4)
    return z, sobra, curva, ops


def passa(z, minimo):
    return z["ao_ano"] > z["fixa_ao_ano"] and z["certeza"] >= minimo and z["queda"] <= .10


def carregar(meses, de, ate):
    nomes = contratos_de("2021-01")
    with ThreadPoolExecutor(24) as ex:
        d = dict(zip(nomes, ex.map(lambda s: baixar(s, meses), nomes)))
    fora = [s for s in nomes if len(d[s]["vista"]) < 100 or len(d[s]["contrato"]) < 100]
    d = {s: x for s, x in d.items() if s not in fora}
    nomes, M, ok = montar(d, de, ate)
    estranho = [s for i, s in enumerate(nomes) if np.nanmedian(np.abs(M["fo"][i] / M["so"][i] - 1)) > .02]
    print(len(nomes), "moedas com contrato em 01/2021; sem à vista:", fora, "| preço não casa:", estranho, flush=True)
    fica = [i for i, s in enumerate(nomes) if s not in estranho]
    print("morreram no caminho:", [nomes[i] for i in fica if np.max(np.nonzero(ok[i])[0]) < ok.shape[1] - 30], flush=True)
    return [nomes[i] for i in fica], {k: v[fica] for k, v in M.items()}, ok[fica]


def principal():
    import mercados
    t0, de, ate = time.time(), ms(2020, 12), PERIODOS[-1][2]
    meses = [f"{y}-{m:02d}" for y in range(2020, 2026) for m in range(1, 13) if ms(y, m) >= de]
    nomes, M, ok = carregar(meses, de, ate)
    irx = mercados.yahoo("^IRX", ms(2020, 11), ate)
    print(f"{(time.time() - t0) / 60:.1f} min; renda fixa hoje na série: {irx[-1][4]}%", flush=True)
    out = {}
    for regra in REGRAS:
        z, sobras, curvas, todas = {}, [], [], []
        for nome, a, b in PERIODOS:
            z[nome], s, c, o = rodar_periodo(nomes, M, ok, regra, de, a, b, irx)
            sobras.append(s), curvas.append(c), todas.extend(o)
        z["certeza_5_anos"] = round(certeza(np.concatenate(sobras)), 4)
        ok_ = passa(z["estudo"], .95) and passa(z["conferencia"], .80)
        z["veredito"] = "candidata" if ok_ else "reprovada"
        z["curva"] = [round(float(x), 4) for x in np.concatenate([curvas[0][::21], curvas[0][-1] * curvas[1][::21]])]
        z["moedas"] = {}
        for o in todas:
            m = z["moedas"].setdefault(o["moeda"], [0, 0.0])
            m[0], m[1] = m[0] + 1, round(m[1] + o["r"], 4)
        z["media_op"] = {k: round(float(np.mean([o[k] for o in todas])), 4) for k in ("r", "recebido", "custos", "ajustes")}
        z["piores"] = [dict(o, r=round(o["r"], 4), recebido=round(o["recebido"], 4), custos=round(o["custos"], 4)) for o in sorted(todas, key=lambda o: o["r"])[:5]]
        out[regra] = z
        print("\n" + regra, z["veredito"], "| 5 anos:", z["certeza_5_anos"], flush=True)
        for k in ("estudo", "conferencia"):
            print("  ", k, z[k], flush=True)
        print("   por operação", z["media_op"], "| piores", [(o["moeda"], o["r"], o["motivo"]) for o in z["piores"]], flush=True)
    # quanto a taxa pagou, em média ao ano, em cada ano: BTC, ETH e a moeda do meio
    paga = {}
    for y in range(2021, 2026):
        i, j = (ms(y) - de) // H8, (ms(y + 1) - de) // H8
        x = [float(M["taxa"][m, i:j].sum()) for m in range(len(nomes)) if ok[m, i:j].mean() > .9]
        paga[y] = dict(BTC=round(float(M["taxa"][nomes.index("BTCUSDT"), i:j].sum()), 4), ETH=round(float(M["taxa"][nomes.index("ETHUSDT"), i:j].sum()), 4), mediana=round(float(np.median(x)), 4))
    print("\ntaxa paga por ano", paga, flush=True)
    with open(os.path.join(AQUI, "docs", "financiamento.json"), "w", encoding="utf-8") as f:
        json.dump(dict(feito=int(time.time() * 1000), regras={k: v["nome"] for k, v in REGRAS.items()}, resultado=out, paga=paga, moedas=len(nomes), tentativas=TENTATIVAS), f, ensure_ascii=False)


def prova_final():
    """2026, uma vez só, e apenas para quem passou."""
    import mercados
    with open(os.path.join(AQUI, "docs", "financiamento.json"), encoding="utf-8") as f:
        d = json.load(f)
    quem = [k for k, z in d["resultado"].items() if z["veredito"] == "candidata"]
    if not quem:
        print("PROVA FINAL: ninguém passou, 2026 continua guardado", flush=True)
        return
    de, (nome, a, b) = ms(2025, 12), FINAL
    nomes, M, ok = carregar(["2025-12"] + [f"2026-{m:02d}" for m in range(1, 12)], de, b)
    irx = mercados.yahoo("^IRX", ms(2025, 11), b)
    d["final"] = {}
    for k in quem:
        z, _, curva, ops = rodar_periodo(nomes, M, ok, k, de, a, b, irx)
        z["passou"] = passa(z, .80)
        z["aprovada"] = z["passou"] and d["resultado"][k]["certeza_5_anos"] >= 1 - .05 / TENTATIVAS
        z["curva"] = [round(float(x), 4) for x in curva[::21]]
        d["final"][k] = z
        print("PROVA FINAL", k, {x: y for x, y in z.items() if x != "curva"}, flush=True)
    with open(os.path.join(AQUI, "docs", "financiamento.json"), "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)


if __name__ == "__main__":
    prova_final() if sys.argv[1:] == ["final"] else principal()
