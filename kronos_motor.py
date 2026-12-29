"""Amostrador rápido do Kronos (github.com/shiyu-coder/Kronos, licença MIT).

O programa original refaz o contexto inteiro a cada passo e devolve só a média dos futuros. Aqui o contexto
é lido uma vez, cada futuro continua dele, e todos os futuros voltam. `conferir` prova que os números são
os mesmos do original. Precisa da pasta do Kronos no PYTHONPATH.
"""
import math

import numpy as np
import torch
import torch.nn.functional as F

CONTEXTO = 512
COMMIT = "67b630e67f6a18c9e9be918d9b4337c960db1e9a"
PESOS = ("NeoQuasar/Kronos-small", "901c26c1332695a2a8f243eb2f37243a37bea320")
TOKENS = ("NeoQuasar/Kronos-Tokenizer-base", "0e0117387f39004a9016484a186a908917e22426")


def carregar():
    from model import Kronos, KronosTokenizer
    return Kronos.from_pretrained(PESOS[0], revision=PESOS[1]).eval(), KronosTokenizer.from_pretrained(TOKENS[0], revision=TOKENS[1]).eval()


def _giro(dim, de, n):
    f = 1.0 / (10000 ** (torch.arange(0, dim, 2).float() / dim))
    e = torch.einsum("i,j->ij", torch.arange(de, de + n).float(), f)
    e = torch.cat((e, e), -1)
    return e.cos(), e.sin()


def _gira(x, cs):
    a, b = x.chunk(2, -1)
    return x * cs[0] + torch.cat((-b, a), -1) * cs[1]


def _cabecas(at, x):
    b, n, _ = x.shape
    return [p(x).view(b, n, at.n_heads, at.head_dim).transpose(1, 2) for p in (at.q_proj, at.k_proj, at.v_proj)]


class Pilha:
    """Camadas causais com o contexto guardado uma vez só e um caderno próprio para cada futuro."""

    def __init__(self, camadas):
        self.camadas = camadas

    def ler(self, x):
        self.k, self.v, n = [], [], x.shape[1]
        for c in self.camadas:
            at = c.self_attn
            q, k, v = _cabecas(at, c.norm1(x))
            cs = _giro(at.head_dim, 0, n)
            q, k = _gira(q, cs), _gira(k, cs)
            y = F.scaled_dot_product_attention(q, k, v, is_causal=True).transpose(1, 2).reshape(1, n, -1)
            x = x + at.out_proj(y)
            x = x + c.ffn(c.norm2(x))
            self.k.append(k[0])
            self.v.append(v[0])
        self.n = n
        self.novo()
        return x

    def novo(self):
        self.pk, self.pv, self.g = [None] * len(self.camadas), [None] * len(self.camadas), 0

    def seguir(self, x):
        s, p, _ = x.shape
        for i, c in enumerate(self.camadas):
            at = c.self_attn
            q, k, v = _cabecas(at, c.norm1(x))
            cs = _giro(at.head_dim, self.n + self.g, p)
            q, k = _gira(q, cs), _gira(k, cs)
            if self.pk[i] is not None:
                k, v = torch.cat((self.pk[i], k), 2), torch.cat((self.pv[i], v), 2)
            self.pk[i], self.pv[i] = k, v
            h, d, g = at.n_heads, at.head_dim, k.shape[2]
            a = torch.matmul(q.transpose(0, 1).reshape(h, s * p, d), self.k[i].transpose(1, 2)).view(h, s, p, self.n)
            b = torch.matmul(q, k.transpose(2, 3)).transpose(0, 1)
            if p > 1:
                b = b.masked_fill(torch.ones(p, g, dtype=torch.bool).triu(g - p + 1), -math.inf)
            w = F.softmax(torch.cat((a, b), -1) / math.sqrt(d), -1)
            y = torch.matmul(w[..., :self.n].reshape(h, s * p, self.n), self.v[i]).view(h, s, p, d) + torch.matmul(w[..., self.n:], v.transpose(0, 1))
            x = x + at.out_proj(y.permute(1, 2, 0, 3).reshape(s, p, h * d))
            x = x + c.ffn(c.norm2(x))
        self.g += p
        return x


def _sorteia(l, top_p, guloso, g):
    if guloso:
        return l.argmax(-1)
    p, i = F.softmax(l, -1).sort(-1, descending=True)
    p = p * ((p.cumsum(-1) - p) <= top_p)                        # núcleo: mantém também quem cruza o limite
    return i.gather(1, torch.multinomial(p, 1, generator=g))[:, 0]


@torch.inference_mode()
def futuros(modelo, tok, velas, selos, selos_fut, quantos, semente=0, top_p=.9, guloso=False):
    """velas: [n, 6] abertura, máx, mín, fech, volume, valor. Devolve [quantos, passos, 6] em preço."""
    x = np.asarray(velas, dtype=np.float32)
    passos = len(selos_fut)
    assert len(x) == len(selos) and len(x) + passos <= CONTEXTO
    med, dp = x.mean(0), x.std(0) + 1e-5
    z = torch.from_numpy(np.clip((x - med) / dp, -5, 5))[None]
    g = torch.Generator().manual_seed(semente)
    a, b = tok.encode(z, half=True)
    selo = lambda s: modelo.time_emb(torch.as_tensor(np.asarray(s, dtype=np.int64)))
    pil = Pilha(modelo.transformer)
    ctx = modelo.norm(pil.ler(modelo.embedding([a, b]) + selo([selos])))
    cz = modelo.dep_layer.cross_attn
    h, d = cz.n_heads, cz.head_dim
    kv = lambda c: [p(c).view(c.shape[0], c.shape[1], h, d).transpose(1, 2) for p in (cz.k_proj, cz.v_proj)]
    ck, cv = (t[0] for t in kv(ctx))
    ult, proprio = ctx[:, -1].expand(quantos, -1), None
    s1, s2 = [], []
    for i in range(passos):
        t1 = _sorteia(modelo.head(ult), top_p, guloso, g)
        q = cz.q_proj(modelo.embedding.emb_s1(t1)).view(quantos, h, d)      # uma pergunta só: o giro da posição 0 não muda nada
        w = torch.matmul(q.transpose(0, 1), ck.transpose(1, 2))
        if proprio:
            w = torch.cat((w, torch.einsum("shd,shgd->hsg", q, proprio[0])), -1)
        w = F.softmax(w / math.sqrt(d), -1)
        n = ck.shape[1]
        y = torch.matmul(w[..., :n], cv)
        if proprio:
            y = y + torch.einsum("hsg,shgd->hsd", w[..., n:], proprio[1])
        t2 = _sorteia(modelo.head.cond_forward(modelo.dep_layer.norm(ult + cz.out_proj(y.transpose(0, 1).reshape(quantos, -1)))), top_p, guloso, g)
        s1.append(t1)
        s2.append(t2)
        if i < passos - 1:
            c = modelo.norm(pil.seguir(modelo.embedding([t1[:, None], t2[:, None]]) + selo([[selos_fut[i]]])))
            ult, novo = c[:, 0], kv(c)
            proprio = [torch.cat((o, n_), 2) for o, n_ in zip(proprio, novo)] if proprio else novo
    dec = Pilha(tok.decoder)
    dec.ler(tok.post_quant_embed(tok.indices_to_bits([a, b], True)))
    y = tok.head(dec.seguir(tok.post_quant_embed(tok.indices_to_bits([torch.stack(s1, 1), torch.stack(s2, 1)], True))))
    return y.numpy() * dp + med


def conferir(modelo, tok, velas, selos, selos_fut):
    """Maior diferença relativa para o programa original, no caminho mais provável."""
    import pandas as pd
    from model.kronos import auto_regressive_inference
    x = np.asarray(velas, dtype=np.float32)
    med, dp = x.mean(0), x.std(0) + 1e-5
    z = torch.from_numpy(np.clip((x - med) / dp, -5, 5))[None]
    s = [torch.tensor(np.asarray(v, dtype=np.float32))[None] for v in (selos, selos_fut)]
    o = auto_regressive_inference(tok, modelo, z, *s, CONTEXTO, len(selos_fut), T=1.0, top_k=1, top_p=1.0, sample_count=1)[0, -len(selos_fut):]
    m = futuros(modelo, tok, velas, selos, selos_fut, 3, guloso=True)
    return float(np.abs((m - (o * dp + med)) / dp).max())


def conferir_sorteio(modelo, tok, velas, selos, selos_fut, quantos=40):
    """Distância entre a média sorteada pelo programa original e a nossa, em erros-padrão. Perto de 0 a 2 é o esperado."""
    from model.kronos import auto_regressive_inference
    x = np.asarray(velas, dtype=np.float32)
    med, dp = x.mean(0), x.std(0) + 1e-5
    z = torch.from_numpy(np.clip((x - med) / dp, -5, 5))[None]
    s = [torch.tensor(np.asarray(v, dtype=np.float32))[None] for v in (selos, selos_fut)]
    torch.manual_seed(7)
    o = auto_regressive_inference(tok, modelo, z, *s, CONTEXTO, len(selos_fut), T=1.0, top_k=0, top_p=.9, sample_count=quantos)[0, -1, 3] * dp[3] + med[3]
    m = futuros(modelo, tok, velas, selos, selos_fut, 1000, 7)[:, -1, 3]
    return float((o - m.mean()) / (m.std() / math.sqrt(quantos)))
