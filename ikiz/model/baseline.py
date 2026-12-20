"""Baseline modeller: Naive, Tarihsel Profil, LightGBM.

Kullanım:
    python -m ikiz.model.baseline
"""
import json
import time

import lightgbm as lgb
import numpy as np

from ikiz import config
from ikiz.model.veri import GIRDI, UFUK, Veri, degerlendir, yukle

SONUC = config.VERI / "sonuclar.json"


def kaydet(ad: str, metrik: dict, ek: dict | None = None) -> None:
    tum = json.loads(SONUC.read_text(encoding="utf-8")) if SONUC.exists() else {}
    tum[ad] = {"metrik": metrik, **(ek or {})}
    SONUC.write_text(json.dumps(tum, indent=2, ensure_ascii=False), encoding="utf-8")


def naive(v: Veri, t: np.ndarray) -> np.ndarray:
    """Son gözlenen hız sabit kalır."""
    return np.repeat(v.hiz[t - 1][:, None, :], UFUK, axis=1)


def profil(v: Veri, t: np.ndarray) -> np.ndarray:
    """Düğümün o gün-saatteki tipik (medyan) hızı."""
    return v.profil[t[:, None] + np.arange(UFUK)[None, :]]


def ozellikler(v: Veri, t: np.ndarray, q: int, komsu: np.ndarray) -> np.ndarray:
    """(S*N, F) özellik matrisi; satır sırası (örnek, düğüm)."""
    S, N = len(t), v.N
    cols = []
    for k in range(1, GIRDI + 1):                    # kendi gecikmeleri
        cols.append(v.hiz[t - k])
    for k in range(1, 4):                            # komşuların ağırlıklı ortalaması
        cols.append(v.hiz[t - k] @ komsu.T)
    hedef_t = t + q
    cols.append(v.profil[hedef_t])                   # hedef saatin tipik hızı
    cols.append(v.hiz[t - 1] - v.profil[t - 1])      # şu anki sapma
    cols.append(v.hiz[t - 1] @ komsu.T - v.profil[t - 1] @ komsu.T)  # komşu sapması
    cols.append(np.repeat(v.zaman[hedef_t].hour.to_numpy()[:, None], N, 1))
    cols.append(np.repeat(v.zaman[hedef_t].dayofweek.to_numpy()[:, None], N, 1))
    cols.append(np.repeat(np.arange(N)[None, :], S, 0))  # düğüm kimliği (kategorik)
    return np.stack(cols, axis=-1).reshape(S * N, -1).astype(np.float32)


def lightgbm(v: Veri) -> tuple[np.ndarray, dict]:
    komsu = v.adj - np.eye(v.N, dtype=np.float32)
    komsu = komsu / komsu.sum(1, keepdims=True)
    te = v.ornekler("test")
    tahmin = np.zeros((len(te), UFUK, v.N), dtype=np.float32)
    bilgi = {}
    for q in range(UFUK):
        Xs, ys = {}, {}
        for ad in ("egitim", "dogrulama"):
            t = v.ornekler(ad)
            X = ozellikler(v, t, q, komsu)
            hedef = (v.hiz[t + q] - v.profil[t + q]).reshape(-1)   # profilden sapmayı öğren
            m = v.maske[t + q].reshape(-1)
            Xs[ad], ys[ad] = X[m], hedef[m]
        kat = [Xs["egitim"].shape[1] - 1]
        model = lgb.LGBMRegressor(
            objective="l1", n_estimators=2000, learning_rate=0.05, num_leaves=127,
            min_child_samples=100, subsample=0.8, subsample_freq=1, colsample_bytree=0.8,
            verbose=-1,
        )
        model.fit(
            Xs["egitim"], ys["egitim"], eval_set=[(Xs["dogrulama"], ys["dogrulama"])],
            categorical_feature=kat, callbacks=[lgb.early_stopping(50, verbose=False)],
        )
        Xt = ozellikler(v, te, q, komsu)
        tahmin[:, q] = model.predict(Xt).reshape(len(te), v.N) + v.profil[te + q]
        bilgi[f"agac_{q + 1}s"] = int(model.best_iteration_)
    return tahmin, bilgi


def main() -> None:
    v = yukle()
    t = v.ornekler("test")
    gercek, maske = v.hedef(t)
    print(f"Test: {len(t)} örnek × {v.N} düğüm  ({v.zaman[t[0]]:%d.%m.%Y} → {v.zaman[t[-1]]:%d.%m.%Y})")

    for ad, f in [("Naive", naive), ("Tarihsel profil", profil)]:
        m = degerlendir(f(v, t), gercek, maske)
        kaydet(ad, m)
        print(f"{ad:16s}", {k: d["MAE"] for k, d in m.items()})

    bas = time.time()
    tahmin, bilgi = lightgbm(v)
    m = degerlendir(tahmin, gercek, maske)
    kaydet("LightGBM", m, {"sure_sn": round(time.time() - bas), **bilgi})
    print(f"{'LightGBM':16s}", {k: d["MAE"] for k, d in m.items()}, f"({time.time() - bas:.0f}s)")


if __name__ == "__main__":
    main()
