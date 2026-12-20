"""Eğitilmiş model ve gold veri gerektiren entegrasyon testleri (yoksa atlanır)."""
import json

import pytest

from ikiz import config

pytestmark = pytest.mark.skipif(
    not (config.VERI / "modeller" / "stgnn.pt").exists(), reason="eğitilmiş model yok"
)
TS = "2025-01-15T08:00"


@pytest.fixture(scope="module")
def istemci():
    from fastapi.testclient import TestClient
    from ikiz.api.app import app

    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def araclar():
    from ikiz.ajan.asistan import araclar as yap
    from ikiz.model.senaryo import IkizMotoru

    return {a.name: a for a in yap(IkizMotoru())}


def test_saglik(istemci):
    assert istemci.get("/saglik").json() == {"durum": "ok", "model_yuklu": True}


def test_durum_boyutlari(istemci):
    r = istemci.get("/durum", params={"ts": TS}).json()
    n = len(istemci.get("/dugumler").json())
    assert len(r["gercek_simdi"]) == n
    assert len(r["tahmin"]) == 3 and len(r["tahmin"][0]) == n
    assert all(0 < h < 200 for h in r["tahmin"][0])


def test_aralik_disi_zaman_422(istemci):
    assert istemci.get("/durum", params={"ts": "2030-01-01T00:00"}).status_code == 422


def test_senaryo_kapali_bolgeyi_yavaslatir(istemci):
    r = istemci.post("/senaryo", json={"ts": TS, "lat": 41.045, "lon": 29.034, "dugum_sayisi": 5}).json()
    assert len(r["kapali"]) == 5
    # kapatılan hücrelerin tahmini temelden yavaş olmalı
    for i in r["kapali"]:
        assert min(r["fark"][q][i] for q in range(3)) < 0


def test_ajan_araclari(araclar):
    assert json.loads(araclar["yer_bul"].call({"ad": "Kadıköy"}))["lat"] == pytest.approx(40.99)
    assert "hata" in json.loads(araclar["yer_bul"].call({"ad": "Atlantis"}))
    p = json.loads(araclar["gun_profili"].call({"gun": "Pazartesi", "lat": 41.08, "lon": 29.01}))
    assert len(p["tipik_hiz_km_s"]) == 19
    a = json.loads(araclar["gun_profili"].call({"gun": "Pazartesi", "lat": 41.08, "lon": 29.01,
                                                 "baslangic_saat": 6, "bitis_saat": 10}))
    assert list(a["tipik_hiz_km_s"]) == ["06:00", "07:00", "08:00", "09:00", "10:00"]
    assert a["en_iyi_saat_hizi"] == max(a["tipik_hiz_km_s"].values())   # en iyi = en hızlı
    t = json.loads(araclar["bolge_tahmini"].call({"ts": TS, "lat": 41.08, "lon": 29.01}))
    assert set(t["tahmin"]) == {"+1 saat", "+2 saat", "+3 saat"}


def test_yerel_asistan_dongusu(monkeypatch):
    """Sahte LLM: önce yer_bul + bolge_tahmini çağırır, sonra cevap verir. Döngü araçları çalıştırmalı."""
    from ikiz.ajan import asistan as mod
    from ikiz.model.senaryo import IkizMotoru

    cevaplar = iter([
        {"tool_calls": [{"id": "1", "function": {"name": "yer_bul", "arguments": '{"ad": "Levent"}'}}]},
        {"tool_calls": [{"id": "2", "function": {"name": "bolge_tahmini",
                                                  "arguments": json.dumps({"ts": TS, "lat": 41.082, "lon": 29.011})}},
                        {"id": "3", "function": {"name": "yok_boyle_arac", "arguments": "{}"}}]},
        {"content": "Levent'te 1 saat sonra hız artacak."},
    ])
    gorulen = []

    class Yanit:
        def __init__(self, m): self.m = m
        def raise_for_status(self): pass
        def json(self): return {"choices": [{"message": self.m}], "usage": {"prompt_tokens": 10, "completion_tokens": 2}}

    def sahte_post(url, json, timeout):
        gorulen.append([m for m in json["messages"] if m["role"] == "tool"])
        return Yanit(next(cevaplar))

    monkeypatch.setattr(mod.requests, "post", sahte_post)
    s = mod.YerelAsistan(IkizMotoru()).sor("Levent'te trafik nasıl olacak?")
    assert [a["arac"] for a in s["araclar"]] == ["yer_bul", "bolge_tahmini", "yok_boyle_arac"]
    assert s["cevap"].startswith("Levent") and s["token"] == {"girdi": 30, "cikti": 6}
    son_arac_sonuclari = gorulen[-1]
    assert "tahmin" in son_arac_sonuclari[1]["content"]          # gerçek araç çalıştı
    assert "bilinmeyen araç" in son_arac_sonuclari[2]["content"]  # hata modele geri verildi
