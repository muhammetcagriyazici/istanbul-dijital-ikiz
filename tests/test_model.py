import numpy as np
import torch

from ikiz.model.stgnn import STGNN
from ikiz.model.veri import UFUK, degerlendir


def test_stgnn_cikti_boyutu_ve_gradyan():
    N, F, P, B = 20, 5, 12, 4
    adj = torch.rand(N, N)
    adj = (adj + adj.T) / 2 + torch.eye(N)
    m = STGNN(adj, f_in=F, ufuk=UFUK, c=8, skip=16)
    y = m(torch.randn(B, F, N, P))
    assert y.shape == (B, UFUK, N)
    y.abs().mean().backward()
    assert m.E1.grad is not None and m.E1.grad.abs().sum() > 0   # uyarlanabilir graf öğreniyor


def test_stgnn_kisa_girdi_dolgulanir():
    N = 10
    m = STGNN(torch.eye(N), f_in=3, ufuk=2, c=8, skip=8)
    assert m(torch.randn(2, 3, N, 4)).shape == (2, 2, N)


def test_degerlendir_sadece_gercek_olcumleri_sayar():
    gercek = np.full((2, UFUK, 3), 50.0, dtype=np.float32)
    tahmin = gercek.copy()
    tahmin[:, :, 0] = 1000          # bu düğüm maskeli → hesaba girmemeli
    maske = np.ones_like(gercek, dtype=bool)
    maske[:, :, 0] = False
    sonuc = degerlendir(tahmin, gercek, maske)
    assert all(d["MAE"] == 0 for d in sonuc.values())
