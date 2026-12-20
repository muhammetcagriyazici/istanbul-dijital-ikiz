"""Projenin tek ayar noktası. Yollar ve sabitler buradan okunur."""
from pathlib import Path
import os
import tempfile

KOK = Path(__file__).resolve().parent.parent
VERI = KOK / "data"
GOL = VERI / "lake"                      # Parquet "lakehouse"
BRONZE = GOL / "bronze" / "trafik"       # ham, aylık parquet
SILVER = GOL / "silver"                  # temizlenmiş, düğüm seçilmiş
GOLD = GOL / "gold"                      # modele hazır tensörler, graf
DB = VERI / "ikiz.duckdb"

# Ham CSV'ler OneDrive'a senkron olmasın diye sistem temp'ine iner
HAM_CSV = Path(os.environ.get("IKIZ_HAM", Path(tempfile.gettempdir()) / "ikiz_ham"))

CKAN = "https://data.ibb.gov.tr/api/3/action/package_show"
TRAFIK_PAKET = "hourly-traffic-density-data-set"
CANLI_INDEKS = "https://api.ibb.gov.tr/tkmservices/api/TrafficData/v1/TrafficIndexHistory/1/5M"

# İstanbul sınırları (dış noktaları ayıklamak için)
ENLEM = (40.80, 41.35)
BOYLAM = (28.00, 29.95)

for p in (BRONZE, SILVER, GOLD, HAM_CSV):
    p.mkdir(parents=True, exist_ok=True)
