"""Eğitilmiş STGNN'i ONNX'e çevirir ve PyTorch ile birebir aynı sonucu verdiğini doğrular.

Kullanım:
    python -m ikiz.model.disa_aktar

Sunucu imajı torch (~1 GB) yerine onnxruntime (~50 MB) ile çalışır.
"""
import json

import numpy as np
import onnxruntime as ort
import torch

from ikiz.model.senaryo import MODEL_DIZIN, TorchCalistirici
from ikiz.model.veri import ozellik_dizisi, pencere, yukle


def main() -> None:
    v = yukle()
    kayit = torch.load(MODEL_DIZIN / "stgnn.pt", weights_only=False)
    v.ort, v.std = kayit["ort"], kayit["std"]
    oz = ozellik_dizisi(v)
    tc = TorchCalistirici(MODEL_DIZIN / "stgnn.pt", v.adj, oz.shape[1])

    t = v.ornekler("test")[:16]
    x, _ = pencere(v, oz, t)
    yol = MODEL_DIZIN / "stgnn.onnx"
    torch.onnx.export(
        tc.model, (torch.from_numpy(x),), str(yol),
        input_names=["x"], output_names=["y"],
        dynamic_axes={"x": {0: "batch"}, "y": {0: "batch"}}, opset_version=18, dynamo=False,
    )
    (MODEL_DIZIN / "normalizasyon.json").write_text(json.dumps({"ort": v.ort, "std": v.std}))

    beklenen = tc(x)
    oturum = ort.InferenceSession(str(yol), providers=["CPUExecutionProvider"])
    for b in (1, 16):
        y = oturum.run(None, {"x": x[:b]})[0]
        fark = float(np.abs(y - beklenen[:b]).max() * v.std)
        print(f"batch={b:2d}: torch ile en büyük fark {fark:.2e} km/s")
        assert fark < 1e-2, "ONNX çıktısı PyTorch'tan farklı!"
    print(f"✓ {yol.name}: {yol.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
