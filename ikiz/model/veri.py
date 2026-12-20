"""Gold katmanından modele hazır veri: zamansal bölme, profil, normalizasyon, pencereler.

Tüm modeller (baseline'lar ve GNN) bu modülü kullanır; böylece bölme ve
değerlendirme herkes için birebir aynıdır.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from ikiz import config

GIRDI = 12      # P: geçmiş saat
UFUK = 3        # Q: tahmin edilen saat (1, 2, 3 saat sonrası)
ORAN = (0.7, 0.1)  # eğitim, doğrulama; kalan test


@dataclass
class Veri:
    hiz: np.ndarray        # (T, N)
    maske: np.ndarray      # (T, N) gerçek ölçüm mü
    zaman: pd.DatetimeIndex
    adj: np.ndarray        # (N, N)
    dugumler: pd.DataFrame
    profil: np.ndarray     # (T, N) eğitimden öğrenilen hafta-saati medyanı, her t için
    hafta_saat: np.ndarray # (T,) 0..167
    bolum: dict            # {"egitim": (bas, son), ...} — hedefin ilk saati t için aralık
    ort: float
    std: float

    @property
    def N(self) -> int:
        return self.hiz.shape[1]

    def ornekler(self, ad: str) -> np.ndarray:
        """Bölümdeki örnek başlangıçları: girdi [t-P, t), hedef [t, t+Q)."""
        bas, son = self.bolum[ad]
        return np.arange(bas, son)

    def hedef(self, t: np.ndarray):
        """(S, Q, N) gerçek değerler ve maske."""
        idx = t[:, None] + np.arange(UFUK)[None, :]
        return self.hiz[idx], self.maske[idx]


def yukle() -> Veri:
    g = config.GOLD
    hiz = np.load(g / "hiz.npy")
    maske = np.load(g / "maske.npy")
    zaman = pd.DatetimeIndex(pd.read_parquet(g / "zaman.parquet").ts)
    T = len(zaman)

    e_son = int(T * ORAN[0])
    v_son = int(T * (ORAN[0] + ORAN[1]))
    bolum = {
        "egitim": (GIRDI, e_son - UFUK + 1),
        "dogrulama": (e_son, v_son - UFUK + 1),
        "test": (v_son, T - UFUK + 1),
    }

    hs = (zaman.dayofweek * 24 + zaman.hour).to_numpy()
    # Profil sadece eğitim döneminin gerçek ölçümlerinden — test'e sızıntı yok
    egitim_hiz = np.where(maske[:e_son], hiz[:e_son], np.nan)
    tablo = pd.DataFrame(egitim_hiz).groupby(hs[:e_son]).median()
    tablo = tablo.reindex(range(168)).interpolate(limit_direction="both")
    profil = tablo.to_numpy(np.float32)[hs]

    egitim_gercek = hiz[:e_son][maske[:e_son]]
    return Veri(
        hiz=hiz, maske=maske, zaman=zaman,
        adj=np.load(g / "adj.npy"), dugumler=pd.read_parquet(g / "dugumler.parquet"),
        profil=profil, hafta_saat=hs, bolum=bolum,
        ort=float(egitim_gercek.mean()), std=float(egitim_gercek.std()),
    )


def degerlendir(tahmin: np.ndarray, gercek: np.ndarray, maske: np.ndarray) -> dict:
    """(S, Q, N) diziler → ufuk başına MAE/RMSE/MAPE, sadece gerçek ölçümlerde."""
    sonuc = {}
    for q in range(tahmin.shape[1]):
        m = maske[:, q]
        hata = tahmin[:, q][m] - gercek[:, q][m]
        sonuc[f"{q + 1}s"] = {
            "MAE": round(float(np.abs(hata).mean()), 3),
            "RMSE": round(float(np.sqrt((hata ** 2).mean())), 3),
            "MAPE": round(float((np.abs(hata) / np.maximum(gercek[:, q][m], 1)).mean() * 100), 2),
        }
    return sonuc


def ozellik_dizisi(v: Veri) -> np.ndarray:
    """(T, F, N): normalize hız, normalize profil, saat sin/cos, hafta sonu."""
    N = v.hiz.shape[1]
    saat = v.zaman.hour.to_numpy()
    zaman_oz = np.stack([
        np.sin(2 * np.pi * saat / 24), np.cos(2 * np.pi * saat / 24),
        (v.zaman.dayofweek.to_numpy() >= 5).astype(float),
    ], axis=1)                                                     # (T, 3)
    return np.concatenate([
        ((v.hiz - v.ort) / v.std)[:, None, :],
        ((v.profil - v.ort) / v.std)[:, None, :],
        np.repeat(zaman_oz[:, :, None], N, axis=2),
    ], axis=1).astype(np.float32)


def pencere(v: Veri, oz: np.ndarray, t: np.ndarray):
    """Model girdisi x (B, F, N, P) ve gelecek saatlerin profili (B, Q, N) — numpy, torch'suz."""
    gecmis = t[:, None] + np.arange(-GIRDI, 0)[None, :]
    gelecek = t[:, None] + np.arange(UFUK)[None, :]
    return np.ascontiguousarray(oz[gecmis].transpose(0, 2, 3, 1)), v.profil[gelecek]
