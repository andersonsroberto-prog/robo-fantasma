"""Os cenários de uma entrada: em quantos futuros o preço bate no alvo antes do stop.

Dois analistas olham a mesma entrada, com candles de 4 horas fechando na hora do sinal e 7 dias à frente:
  Kronos  o modelo desenha cada futuro candle a candle
  Replay  cada futuro é montado com pedaços de 1 dia dos últimos 78 dias do próprio ativo
A nota de cada um é o ganho médio dos seus futuros, em riscos: alvo vale 2, stop vale −1, e quem não bate em nenhum sai no preço do fim.
"""
import numpy as np

import kronos_prever as V

H1 = V.H1
LIDOS, PASSOS, FUTUROS, BLOCO = 470, 42, 300, 6


def contexto(s, i):
    """470 candles de 4 h que terminam no fechamento do candle i de 1 h. s: [ts, o, h, l, c, volume]."""
    n = LIDOS * 4
    x = s[i - n + 1:i + 1] if i + 1 >= n else []
    if len(x) != n or x[-1][0] - x[0][0] != (n - 1) * H1:
        return None
    q = [x[k:k + 4] for k in range(0, n, 4)]
    c = [[g[0][0], g[0][1], max(v[2] for v in g), min(v[3] for v in g), g[-1][4], sum(v[5] for v in g)] for g in q]
    fim = s[i][0] + H1
    return [v[1:6] + [v[5] * sum(v[1:5]) / 4] for v in c], [V.selo(v[0]) for v in c], [V.selo(fim + k * 4 * H1) for k in range(PASSOS)]


def replay(velas, quantos, g):
    """Futuros feitos de blocos de 6 candles seguidos do passado, com máxima e mínima."""
    v = np.asarray(velas, dtype=float)[:, :4]
    r = v[1:] / v[:-1, 3:4]                                         # abertura, máxima, mínima e fechamento sobre o fechamento anterior
    ini = g.integers(0, len(r) - BLOCO + 1, (quantos, -(-PASSOS // BLOCO)))
    k = (ini[:, :, None] + np.arange(BLOCO)).reshape(quantos, -1)[:, :PASSOS]
    x = r[k]
    antes = np.concatenate((np.ones((quantos, 1)), np.cumprod(x[:, :, 3], 1)[:, :-1]), 1)
    return x * antes[:, :, None] * v[-1, 3]


def batidas(cam, preco, lado, dist, razao=2):
    """Para cada futuro: bateu no alvo, bateu no stop e em que passo (o número de passos, se em nenhum)."""
    cam = np.asarray(cam, dtype=float)
    alta, baixa = cam.max(2), cam.min(2)
    pior, melhor = (baixa, alta) if lado > 0 else (alta, baixa)
    st, al = lado * (pior - (preco - lado * dist)) <= 0, lado * (melhor - (preco + lado * razao * dist)) >= 0
    fim = cam.shape[1]
    ks, ka = np.where(st.any(1), st.argmax(1), fim), np.where(al.any(1), al.argmax(1), fim)
    alvo, stop = ka < ks, (ks <= ka) & (ks < fim)                   # os dois no mesmo candle: conta como stop
    return alvo, stop, np.minimum(ks, ka)


def desfecho(cam, preco, lado, dist, razao=2):
    """cam: [futuros, passos, 4] em preço. Devolve parte no alvo, parte no stop e ganho médio em riscos."""
    cam = np.asarray(cam, dtype=float)
    alvo, stop, _ = batidas(cam, preco, lado, dist, razao)
    resto = lado * (cam[:, -1, 3] - preco) / dist
    return round(float(alvo.mean()), 4), round(float(stop.mean()), 4), round(float(np.where(alvo, razao, np.where(stop, -1, resto)).mean()), 4)
