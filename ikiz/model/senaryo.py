"""İkiz motoru: tahmin + senaryo ("Bu bölgeler kapanırsa trafik nasıl yayılır?").

Senaryo: seçilen düğümlerin son `sure` saatteki hızı `kapali_hiz` seviyesine çekilir ve
eğitilmiş GNN yeniden çalıştırılır. Temel tahminle fark, etkinin graf üzerinden komşulara
nasıl yayıldığını gösterir.

Not: Bu, modelin geçmiş veriden öğrendiği ilişkilere dayanan bir karşı-olgusal (counterfactual)
tahmindir; fiziksel bir trafik simülasyonu değildir.

Çalıştırıcı: `stgnn.onnx` varsa onnxruntime (sunucuda — küçük imaj, torch gerekmez),
yoksa PyTorch (geliştirme ortamı).
"""
import json
from dataclasses import dataclass

import numpy as np

from ikiz import config
from ikiz.model.veri import GIRDI, UFUK, Veri, ozellik_dizisi, pencere, yukle

MODEL_DIZIN = config.VERI / "modeller"


@dataclass
class SenaryoSonucu:
    t: int
    temel: np.ndarray      # (Q, N) km/s
    senaryo: np.ndarray    # (Q, N) km/s
    kapali: list[int]

    @property
    def fark(self) -> np.ndarray:
        return self.senaryo - self.temel

    def etkilenen(self, esik: float = 0.5) -> np.ndarray:
        """Herhangi bir ufukta esik km/s'den fazla yavaşlayan (kapalı olmayan) düğümler."""
        m = (self.fark.min(0) < -esik)
        m[self.kapali] = False
        return np.where(m)[0]


class OnnxCalistirici:
    ad = "onnx"

    def __init__(self, yol):
        import onnxruntime as ort
        self.oturum = ort.InferenceSession(str(yol), providers=["CPUExecutionProvider"])

    def __call__(self, x: np.ndarray) -> np.ndarray:
        return self.oturum.run(None, {"x": x.astype(np.float32)})[0]


class TorchCalistirici:
    ad = "torch"

    def __init__(self, yol, adj: np.ndarray, f_in: int):
        import torch
        from ikiz.model.stgnn import STGNN
        kayit = torch.load(yol, weights_only=False)
        self.model = STGNN(torch.from_numpy(adj), f_in=f_in, ufuk=UFUK, c=kayit["ayar"]["kanal"])
        self.model.load_state_dict(kayit["durum"])
        self.model.eval()
        self.torch = torch

    def __call__(self, x: np.ndarray) -> np.ndarray:
        with self.torch.no_grad():
            return self.model(self.torch.from_numpy(x)).numpy()


def calistirici_sec(v: Veri, f_in: int):
    onnx_yol, pt_yol = MODEL_DIZIN / "stgnn.onnx", MODEL_DIZIN / "stgnn.pt"
    if onnx_yol.exists():
        try:
            return OnnxCalistirici(onnx_yol)
        except ImportError:
            pass
    if pt_yol.exists():
        return TorchCalistirici(pt_yol, v.adj, f_in)
    raise FileNotFoundError(f"Model yok: {onnx_yol} veya {pt_yol}")


class IkizMotoru:
    """Model + veriyi bir kez yükler; API, ajan ve CLI bunu kullanır."""

    def __init__(self, v: Veri | None = None):
        self.v = v or yukle()
        meta = MODEL_DIZIN / "normalizasyon.json"
        if meta.exists():                     # eğitimdeki ort/std ile birebir aynı ölçek
            m = json.loads(meta.read_text())
            self.v.ort, self.v.std = m["ort"], m["std"]
        self.oz = ozellik_dizisi(self.v)
        self.calistir = calistirici_sec(self.v, self.oz.shape[1])

    def _tahmin(self, x: np.ndarray, prof: np.ndarray) -> np.ndarray:
        return prof + self.calistir(x) * self.v.std

    def tahmin(self, t: int) -> np.ndarray:
        """(Q, N): t saatinden itibaren 1..Q saat sonrası tahmini."""
        x, prof = pencere(self.v, self.oz, np.array([t]))
        return self._tahmin(x, prof)[0]

    def senaryo(self, t: int, kapali: list[int], kapali_hiz: float = 5.0, sure: int = 2) -> SenaryoSonucu:
        x, prof = pencere(self.v, self.oz, np.array([t]))
        temel = self._tahmin(x, prof)[0]
        x2 = x.copy()
        x2[0, 0, kapali, GIRDI - sure:] = (kapali_hiz - self.v.ort) / self.v.std  # kanal 0 = hız
        return SenaryoSonucu(t=t, temel=temel, senaryo=self._tahmin(x2, prof)[0], kapali=list(kapali))

    def en_yakin_dugumler(self, lat: float, lon: float, k: int = 1) -> list[int]:
        d = self.v.dugumler
        mesafe = (d.lat - lat) ** 2 + ((d.lon - lon) * np.cos(np.radians(lat))) ** 2
        return mesafe.nsmallest(k).index.tolist()
