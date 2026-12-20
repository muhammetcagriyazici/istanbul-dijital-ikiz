"""Dijital İkiz API.

Çalıştır:
    uvicorn ikiz.api.app:app --reload
Belgeler: http://localhost:8000/docs
"""
import time
from contextlib import asynccontextmanager
from datetime import datetime

import duckdb
import numpy as np
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field

from ikiz import config
from ikiz.model.senaryo import IkizMotoru
from ikiz.model.veri import GIRDI, UFUK

motor: IkizMotoru | None = None


@asynccontextmanager
async def omur(app: FastAPI):
    global motor
    motor = IkizMotoru()
    yield


app = FastAPI(title="İstanbul Trafik Dijital İkizi", version="0.1.0", lifespan=omur)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

ISTEK = Counter("ikiz_istek_toplam", "HTTP istekleri", ["yol", "durum"])
SURE = Histogram("ikiz_istek_sure_saniye", "HTTP istek süresi", ["yol"],
                 buckets=(.005, .01, .025, .05, .1, .25, .5, 1, 2.5, 5, 15, 60, 120))
ASISTAN_ARAC = Counter("ikiz_asistan_arac_toplam", "Asistanın çağırdığı araçlar", ["arac"])


@app.middleware("http")
async def olc(request: Request, sonraki):
    bas = time.perf_counter()
    yanit = await sonraki(request)
    yol = request.scope.get("route").path if request.scope.get("route") else "diger"
    ISTEK.labels(yol, yanit.status_code).inc()
    SURE.labels(yol).observe(time.perf_counter() - bas)
    return yanit


@app.get("/metrics", include_in_schema=False)
def metrikler():
    """Prometheus formatında metrikler (istek sayısı, gecikme, asistan araç kullanımı)."""
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


def _indeks(ts: datetime) -> int:
    v = motor.v
    t = int(v.zaman.get_indexer([ts.replace(minute=0, second=0, microsecond=0)])[0])
    if t < GIRDI or t > len(v.zaman) - UFUK:
        bas, son = v.zaman[GIRDI], v.zaman[len(v.zaman) - UFUK]
        raise HTTPException(422, f"Zaman {bas} ile {son} arasında olmalı")
    return t


def _yuvarla(a: np.ndarray) -> list:
    return np.round(a, 1).tolist()


WEB = config.KOK / "web"


@app.get("/", include_in_schema=False)
def arayuz():
    return FileResponse(WEB / "index.html")


@app.get("/saglik")
def saglik():
    return {"durum": "ok", "model_yuklu": motor is not None}


@app.get("/dugumler")
def dugumler():
    d = motor.v.dugumler
    return [
        {"id": i, "geohash": r.geohash, "lat": round(r.lat, 5), "lon": round(r.lon, 5),
         "ort_hiz": round(r.ort_hiz, 1), "ort_arac": round(r.ort_arac, 1)}
        for i, r in enumerate(d.itertuples())
    ]


@app.get("/kenarlar")
def kenarlar():
    a = motor.v.adj
    i, j = np.where(np.triu(a, 1) > 0)
    return [{"kaynak": int(x), "hedef": int(y), "agirlik": round(float(a[x, y]), 3)} for x, y in zip(i, j)]


@app.get("/zaman-araligi")
def zaman_araligi():
    v = motor.v
    bas, _ = v.bolum["test"]
    return {"baslangic": v.zaman[GIRDI], "bitis": v.zaman[len(v.zaman) - UFUK],
            "test_baslangic": v.zaman[bas], "ufuk_saat": UFUK}


@app.get("/durum")
def durum(ts: datetime = Query(..., description="ISO saat, ör. 2025-01-15T08:00")):
    """O saatteki gerçek hızlar + 1..Q saat sonrası tahmin ve (varsa) gerçekleşen."""
    v, t = motor.v, _indeks(ts)
    gelecek = t + np.arange(UFUK)
    return {
        "ts": v.zaman[t],
        "gercek_simdi": _yuvarla(v.hiz[t - 1]),
        "tipik_simdi": _yuvarla(v.profil[t - 1]),
        "tahmin": _yuvarla(motor.tahmin(t)),
        "gerceklesen": _yuvarla(v.hiz[gelecek]),
        "olculdu": v.maske[gelecek].tolist(),
    }


class SenaryoIstek(BaseModel):
    ts: datetime
    lat: float = Field(..., ge=config.ENLEM[0], le=config.ENLEM[1])
    lon: float = Field(..., ge=config.BOYLAM[0], le=config.BOYLAM[1])
    dugum_sayisi: int = Field(3, ge=1, le=20, description="Kapatılacak en yakın hücre sayısı")
    kapali_hiz: float = Field(5.0, ge=0, le=30)
    sure: int = Field(2, ge=1, le=GIRDI, description="Kaç saattir kapalı")


@app.post("/senaryo")
def senaryo(istek: SenaryoIstek):
    t = _indeks(istek.ts)
    kapali = motor.en_yakin_dugumler(istek.lat, istek.lon, istek.dugum_sayisi)
    s = motor.senaryo(t, kapali, istek.kapali_hiz, istek.sure)
    etk = s.etkilenen()
    return {
        "kapali": kapali,
        "temel": _yuvarla(s.temel),
        "senaryo": _yuvarla(s.senaryo),
        "fark": _yuvarla(s.fark),
        "etkilenen": etk.tolist(),
        "ozet": {
            "etkilenen_hucre": int(len(etk)),
            "en_buyuk_yavaslama": round(float(-s.fark.min()), 1),
            "ortalama_yavaslama_etkilenen": round(float(-s.fark[:, etk].min(0).mean()), 1) if len(etk) else 0.0,
        },
    }


class Soru(BaseModel):
    soru: str = Field(..., min_length=3, max_length=1000)


_asistan = None


@app.post("/sor")
def sor(istek: Soru):
    """LLM asistanına doğal dilde soru sor; asistan ikizin araçlarını kendisi çağırır."""
    global _asistan
    import anthropic
    import requests
    from ikiz.ajan.asistan import asistan_olustur

    try:
        if _asistan is None:
            _asistan = asistan_olustur(motor)
        sonuc = _asistan.sor(istek.soru)
        for a in sonuc.get("araclar", []):
            ASISTAN_ARAC.labels(a["arac"]).inc()
        return sonuc
    except requests.ConnectionError:
        raise HTTPException(503, "Yerel LLM sunucusu çalışmıyor: scripts/yerel_llm.ps1 ile başlatın")
    except requests.HTTPError as e:
        raise HTTPException(502, f"Yerel LLM hatası: {e}")
    except anthropic.AuthenticationError:
        raise HTTPException(503, "Claude kimlik bilgisi geçersiz: `ant auth login` veya ANTHROPIC_API_KEY")
    except anthropic.RateLimitError:
        raise HTTPException(429, "Claude API hız sınırı, biraz sonra tekrar deneyin")
    except anthropic.APIConnectionError:
        raise HTTPException(502, "Claude API'ye bağlanılamadı")
    except anthropic.APIStatusError as e:
        raise HTTPException(502, f"Claude API hatası: {e.message}")
    except TypeError as e:  # kimlik bilgisi hiç yoksa SDK istemciyi kuramaz
        raise HTTPException(503, f"Claude kimlik bilgisi bulunamadı: {e}")


@app.get("/canli")
def canli(saat: int = Query(24, ge=1, le=168)):
    """İBB şehir geneli canlı trafik indeksi (5 dk).

    Yerelde toplayıcının veritabanından okur; veritabanı yoksa (ör. Cloud Run) İBB'den doğrudan çeker.
    """
    db = config.VERI / "canli.duckdb"
    if db.exists():
        con = duckdb.connect(str(db), read_only=True)
        satir = con.execute(
            f"SELECT ts, indeks FROM trafik_indeks WHERE ts >= (SELECT max(ts) FROM trafik_indeks) - INTERVAL {saat} HOUR ORDER BY ts"
        ).fetchall()
        con.close()
    else:
        from ikiz.ingest.canli import cek
        try:
            df = cek().sort_values("ts")
        except Exception as e:
            raise HTTPException(502, f"İBB canlı servisine ulaşılamadı: {e}")
        df = df[df.ts >= df.ts.max() - np.timedelta64(saat, "h")]
        satir = list(zip(df.ts.dt.to_pydatetime(), df.indeks.astype(int)))
    return {"son": {"ts": satir[-1][0], "indeks": satir[-1][1]} if satir else None,
            "seri": [{"ts": a, "indeks": b} for a, b in satir]}
