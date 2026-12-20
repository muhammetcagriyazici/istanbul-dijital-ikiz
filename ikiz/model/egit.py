"""STGNN eğitimi — MLflow ile deney takibi.

Kullanım:
    python -m ikiz.model.egit --epoch 40
    mlflow ui --backend-store-uri sqlite:///data/mlflow.db   # deneyleri incele
"""
import argparse
import os
import time

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

import mlflow
import numpy as np
import torch

from ikiz import config
from ikiz.model.baseline import kaydet
from ikiz.model.stgnn import STGNN
from ikiz.model.veri import GIRDI, UFUK, Veri, degerlendir, ozellik_dizisi, yukle

MODEL_DIZIN = config.VERI / "modeller"
MODEL_DIZIN.mkdir(exist_ok=True)


class Yukleyici:
    """Bellekteki dizilerden hızlı batch üretimi (kopya yok, indeksleme ile)."""

    def __init__(self, v: Veri, oz: np.ndarray):
        self.v, self.oz = v, torch.from_numpy(oz)
        self.hiz = torch.from_numpy(v.hiz)
        self.maske = torch.from_numpy(v.maske)
        self.profil = torch.from_numpy(v.profil)

    def batch(self, t: np.ndarray):
        t = torch.from_numpy(t)
        gecmis = t[:, None] + torch.arange(-GIRDI, 0)[None, :]      # (B, P)
        gelecek = t[:, None] + torch.arange(UFUK)[None, :]          # (B, Q)
        x = self.oz[gecmis].permute(0, 2, 3, 1)                      # (B, F, N, P)
        return x, self.hiz[gelecek], self.maske[gelecek], self.profil[gelecek]


def tahmin_et(model, yk: Yukleyici, t: np.ndarray, v: Veri, bs: int = 64) -> np.ndarray:
    model.eval()
    cikti = []
    with torch.no_grad():
        for i in range(0, len(t), bs):
            x, _, _, prof = yk.batch(t[i : i + bs])
            cikti.append((prof + model(x) * v.std).numpy())
    return np.concatenate(cikti)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--epoch", type=int, default=40)
    ap.add_argument("--bs", type=int, default=32)
    ap.add_argument("--lr", type=float, default=2e-3)
    ap.add_argument("--kanal", type=int, default=32)
    ap.add_argument("--sabir", type=int, default=6)
    ap.add_argument("--tohum", type=int, default=42)
    a = ap.parse_args()

    torch.manual_seed(a.tohum)
    np.random.seed(a.tohum)
    v = yukle()
    yk = Yukleyici(v, ozellik_dizisi(v))
    model = STGNN(torch.from_numpy(v.adj), f_in=yk.oz.shape[1], ufuk=UFUK, c=a.kanal)
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.ReduceLROnPlateau(opt, factor=0.5, patience=2)
    n_param = sum(p.numel() for p in model.parameters())
    print(f"STGNN: {n_param:,} parametre, {v.N} düğüm")

    egitim, dogrulama, test = (v.ornekler(k) for k in ("egitim", "dogrulama", "test"))
    v_gercek, v_maske = v.hedef(dogrulama)
    yol = MODEL_DIZIN / "stgnn.pt"

    mlflow.set_tracking_uri(f"sqlite:///{(config.VERI / 'mlflow.db').as_posix()}")
    mlflow.set_experiment("istanbul-trafik")
    with mlflow.start_run(run_name="stgnn"):
        mlflow.log_params({**vars(a), "parametre": n_param, "dugum": v.N, "girdi": GIRDI, "ufuk": UFUK})
        en_iyi, sayac = float("inf"), 0
        for ep in range(1, a.epoch + 1):
            model.train()
            bas, kayip_top = time.time(), 0.0
            sira = np.random.permutation(egitim)
            for i in range(0, len(sira), a.bs):
                x, y, m, prof = yk.batch(sira[i : i + a.bs])
                hedef = (y - prof) / v.std
                kayip = (model(x) - hedef).abs()[m].mean()          # sadece gerçek ölçümler
                opt.zero_grad()
                kayip.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
                opt.step()
                kayip_top += kayip.item() * len(x)
            e_mae = kayip_top / len(sira) * v.std
            v_mae = np.abs(tahmin_et(model, yk, dogrulama, v) - v_gercek)[v_maske].mean()
            sched.step(v_mae)
            mlflow.log_metrics({"egitim_mae": e_mae, "dogrulama_mae": v_mae,
                                "lr": opt.param_groups[0]["lr"]}, step=ep)
            isaret = ""
            if v_mae < en_iyi - 1e-3:
                en_iyi, sayac, isaret = v_mae, 0, " ★"
                torch.save({"durum": model.state_dict(), "ayar": vars(a), "ort": v.ort, "std": v.std}, yol)
            else:
                sayac += 1
            print(f"ep {ep:2d} | eğitim {e_mae:.3f} | doğrulama {v_mae:.3f} | {time.time() - bas:.0f}s{isaret}", flush=True)
            if sayac >= a.sabir:
                print("Erken durdurma.")
                break

        model.load_state_dict(torch.load(yol)["durum"])
        t_gercek, t_maske = v.hedef(test)
        tahmin = tahmin_et(model, yk, test, v)
        np.save(MODEL_DIZIN / "stgnn_test_tahmin.npy", tahmin)
        metrik = degerlendir(tahmin, t_gercek, t_maske)
        for q, d in metrik.items():
            mlflow.log_metrics({f"test_{k}_{q}": val for k, val in d.items()})
        mlflow.log_artifact(str(yol))
        kaydet("STGNN", metrik, {"parametre": n_param, "en_iyi_dogrulama": round(float(en_iyi), 3)})
        print("TEST:", {k: d["MAE"] for k, d in metrik.items()})


if __name__ == "__main__":
    main()
