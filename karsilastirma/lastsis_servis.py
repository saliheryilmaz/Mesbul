"""Yocar XML servisi. Eski Lastsis bağlantı ayarı da desteklenir."""

from math import isfinite
import requests
import xml.etree.ElementTree as ET
from dataclasses import dataclass


from .mevsim import mevsim_bul
from .tedarikci_ayarlari import tedarikci_ayari
from .ebat import ebat_eslesir, standart_ebat
from .degerler import atla, fiyat_oku, stok_oku
from .katalog_onbellek import ToptanciAramaHatasi, katalog_kaydet, katalog_onbellek

CACHE_KEY        = "yocar_tum_urunler_v1_m1"
CACHE_KEY_STALE = f"{CACHE_KEY}_stale"
CACHE_TTL        = 55 * 60       # 55 dakika
CACHE_TTL_STALE  = 24 * 60 * 60  # 24 saat fallback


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
    kategori:  str = ""
    ebat: str = ""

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


@katalog_onbellek(CACHE_KEY, CACHE_KEY_STALE)
def lastsis_verileri_getir() -> list[LastikUrun]:
    """
    Yocar XML'ini çekip tüm ürün listesini döner.
    Django DB cache'e yazar — tüm worker'lar aynı cache'i paylaşır.
    """
    try:
        resp = requests.get(tedarikci_ayari("LASTSIS_XML_URL"), timeout=20)
        resp.raise_for_status()
        root = ET.fromstring(resp.content)
    except requests.RequestException as e:
        raise ToptanciAramaHatasi(f"Yocar bağlantı hatası: {type(e).__name__}") from None
    except ET.ParseError as e:
        raise ToptanciAramaHatasi("XML parse hatası") from e

    yocar = root.tag == "Urunler"
    satirlar = root.findall("Urun" if yocar else "product")
    if not satirlar or (yocar and not any(u.find("KdvDahilFiyat") is not None for u in satirlar)):
        raise ToptanciAramaHatasi("Yocar yanıtında ürün bulunamadı")

    urunler = []
    for urun in satirlar:
        try:
            if yocar and urun.findtext("ParaBirimi", "").strip().upper() not in ("TRY", "TL"):
                continue
            fiyat_raw = urun.findtext("KdvDahilFiyat" if yocar else "price", "0")
            fiyat = fiyat_oku(fiyat_raw)
            if not isfinite(fiyat) or fiyat <= 0:
                atla("fiyat")
                continue

            miktar = stok_oku(urun.findtext("Stok" if yocar else "quantity", "0") or "0")
            if miktar <= 0:
                atla("stoksuz")
                continue
            title = urun.findtext("UrunAdi" if yocar else "title", "").strip()
            brand = urun.findtext("Marka" if yocar else "brand", "").strip().title()
            ebat = urun.findtext("Ebat", "").strip()
            mevsim = urun.findtext("Mevsim", "").strip()
            urunler.append(LastikUrun(
                toptanci="Yocar",
                stok_kodu=urun.findtext("StokNo" if yocar else "reference_code", "") or urun.findtext("UrunKodu", ""),
                marka=brand,
                urun_adi=title or ebat,
                fiyat=fiyat,
                miktar=miktar,
                dot=urun.findtext("DOT" if yocar else "dot", "").strip(),
                mevsim=mevsim_bul(mevsim, title),
                kategori=urun.findtext("category_name", ""),
                ebat=ebat,
            ))
        except (ValueError, TypeError):
            continue

    katalog_kaydet(urunler, CACHE_KEY, CACHE_TTL, CACHE_KEY_STALE, CACHE_TTL_STALE)
    print(f"[Yocar] {len(urunler)} ürün DB cache'e yazıldı ({CACHE_TTL // 60} dk)")
    return urunler


def lastsis_ara(ebat: str, marka: str = "", mevsim: str = "") -> list[LastikUrun]:
    """
    Yocar verilerini filtreler.
    ebat:   "205/55R16" → Ebat alanında, yoksa ürün adında arar
    marka:  "Continental" → brand alanında arar
    mevsim: "Yaz" / "Kış" / "4 Mevsim"
    """
    tum_urunler = lastsis_verileri_getir()

    ebat_temiz = standart_ebat(ebat)
    marka_upper  = marka.strip().upper()
    mevsim_temiz = mevsim.strip().lower()

    sonuclar = []
    for u in tum_urunler:

        # Ebat eşleşmesi
        if ebat_temiz and not ebat_eslesir(ebat_temiz, u.ebat or u.urun_adi):
            continue

        # Marka filtresi
        if marka_upper and (marka_upper not in u.marka.upper() and marka_upper not in u.urun_adi.upper()):
            continue

        # Mevsim filtresi
        if mevsim_temiz and mevsim_temiz not in u.mevsim.lower():
            continue

        sonuclar.append(u)

    sonuclar.sort(key=lambda x: x.fiyat)
    return sonuclar
