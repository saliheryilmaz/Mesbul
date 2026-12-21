"""
NetLastik Partner API Servisi

Kimlik doğrulama: EKS header'ı
Endpoint: GET /api/v1/partner/products
  - tireSize: "205/55R16"
  - brand: "Continental"
  - season: "Summer" | "Winter" | "AllSeason"
  - pageSize: max 500
  - pageNumber: 1, 2, ...

Yanıt alanları:
  sku, name, brandName, modelName, tireSize, seasonType,
  dotYear, price, stock, currency, tax
"""

import logging
import requests
from dataclasses import dataclass
from dotenv import load_dotenv

from .kaynak import olc
from .mevsim import mevsim_bul
from .tedarikci_ayarlari import tedarikci_ayari
from .degerler import atla, fiyat_oku, stok_oku
from .katalog_onbellek import ToptanciAramaHatasi

load_dotenv()

logger = logging.getLogger(__name__)


# Mevsim dönüşüm tabloları
_MEVSIM_TO_API = {
    "yaz":      "Summer",
    "summer":   "Summer",
    "kış":      "Winter",
    "kis":      "Winter",
    "winter":   "Winter",
    "4 mevsim": "AllSeason",
    "allseason":"AllSeason",
    "all season":"AllSeason",
}


@dataclass
class LastikUrun:
    toptanci:  str
    stok_kodu: str
    marka:     str
    urun_adi:  str
    fiyat:     float
    miktar:    int
    dot:       str
    mevsim:    str

    @property
    def fiyat_str(self) -> str:
        return f"{self.fiyat:,.2f} ₺"

    @property
    def stok_str(self) -> str:
        if self.miktar <= 0:
            return "Yok"
        if self.miktar <= 4:
            return f"Son {self.miktar} adet"
        return f"{self.miktar} adet"


def _mevsim_api_kodu(mevsim: str) -> str | None:
    """Kullanıcı mevsim değerini API koduna çevirir. Boşsa None döner."""
    if not mevsim:
        return None
    return _MEVSIM_TO_API.get(mevsim.strip().lower())


def netlastik_ara(ebat: str, marka: str = "", mevsim: str = "") -> list[LastikUrun]:
    return olc(_sorgula, ebat, marka, mevsim, ebat=ebat)


def _sorgula(ebat, marka, mevsim):
    """
    NetLastik API'sinden ürün arar.
    ebat:   "205/55R16"
    marka:  "Continental"
    mevsim: "Yaz" / "Kış" / "4 Mevsim"
    """
    season_api = _mevsim_api_kodu(mevsim)

    params = {
        "tireSize": ebat.strip(),
        "pageSize": 500,
        "pageNumber": 1,
        "sortBy": "price_asc",
    }
    if marka:
        params["brand"] = marka.strip()
    if season_api:
        params["season"] = season_api

    headers = {"EKS": tedarikci_ayari("NETLASTIK_API_KEY")}

    tum_urunler: list[LastikUrun] = []

    try:
        while True:
            resp = requests.get(tedarikci_ayari("NETLASTIK_API_URL"), params=params, headers=headers, timeout=20)

            resp.raise_for_status()

            data = resp.json()
            urunler = data.get("products", [])

            for u in urunler:
                try:
                    fiyat  = fiyat_oku(u.get("price", 0) or 0)
                    miktar = stok_oku(u.get("stock", 0) or 0)
                    if fiyat < 100:
                        atla("fiyat")
                        continue

                    mevsim_api = u.get("seasonType", "")
                    mevsim_tr  = mevsim_bul(mevsim_api, u.get("name"))

                    dot = str(u.get("dotYear", "") or "")
                    if dot == "0":
                        dot = ""

                    tum_urunler.append(LastikUrun(
                        toptanci  = "NetLastik",
                        stok_kodu = u.get("sku", "") or "",
                        marka     = u.get("brandName", "") or "",
                        urun_adi  = u.get("name", "") or "",
                        fiyat     = fiyat,
                        miktar    = miktar,
                        dot       = dot,
                        mevsim    = mevsim_tr,
                    ))
                except (ValueError, TypeError):
                    continue

            # Sayfalama
            if data.get("hasNextPage"):
                params["pageNumber"] += 1
            else:
                break

    except requests.RequestException as e:
        raise ToptanciAramaHatasi("NetLastik API isteği başarısız") from e

    tum_urunler.sort(key=lambda x: x.fiyat)
    logger.info(f"[NetLastik] {len(tum_urunler)} ürün döndürüldü (ebat={ebat})")

    return tum_urunler
