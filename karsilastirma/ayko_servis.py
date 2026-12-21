"""
Ayko XML Servisi

XML yapısı:
    <Urunler>
      <Urun>
        <StokKodu>212028-24</StokKodu>
        <Marka>LASSA</Marka>
        <Miktar>8</Miktar>
        <Aciklama/>
        <UrunAdi>175/70R14 84T ICEWAYS 2</UrunAdi>
        <Fiyat>3555.00</Fiyat>
        <Dot>2024</Dot>
        <Mevsim>Kış</Mevsim>
      </Urun>
      ...
    </Urunler>

Ebat bilgisi UrunAdi alanının başında yer alır.
Django DB cache kullanılır.
"""

import re
import requests
import xml.etree.ElementTree as ET
from dataclasses import dataclass


from .mevsim import mevsim_bul
from .tedarikci_ayarlari import tedarikci_ayari
from .ebat import ebat_eslesir, standart_ebat
from .degerler import atla, fiyat_oku, stok_oku
from .katalog_onbellek import ToptanciAramaHatasi, katalog_kaydet, katalog_onbellek

CACHE_KEY       = "ayko_tum_urunler_m1"
CACHE_KEY_STALE = f"{CACHE_KEY}_stale"
CACHE_TTL       = 55 * 60        # 55 dakika
CACHE_TTL_STALE = 24 * 60 * 60   # 24 saat fallback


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


@katalog_onbellek(CACHE_KEY, CACHE_KEY_STALE)
def ayko_verileri_getir() -> list[LastikUrun]:
    """
    Ayko XML'ini çekip tüm ürün listesini döner.
    Django DB cache'e yazar — tüm worker'lar aynı cache'i paylaşır.
    """
    try:
        resp = requests.get(tedarikci_ayari("AYKO_XML_URL"), timeout=20)
        resp.raise_for_status()
        root = ET.fromstring(resp.content)
    except requests.RequestException as e:
        raise ToptanciAramaHatasi("Bağlantı hatası") from e
    except ET.ParseError as e:
        raise ToptanciAramaHatasi("XML parse hatası") from e

    urunler = []
    for urun in root.findall("Urun"):
        try:
            miktar = stok_oku(urun.findtext("Miktar", "0") or "0")
            if miktar <= 0:
                atla("stoksuz")
                continue

            fiyat = fiyat_oku(urun.findtext("Fiyat", "0") or "0")
            if fiyat < 100:
                atla("fiyat")
                continue

            mevsim_raw = (urun.findtext("Mevsim", "") or "").strip()
            dot_raw    = (urun.findtext("Dot", "") or "").strip()

            dot = dot_raw if re.fullmatch(r"20\d{2}", dot_raw) else ""

            urunler.append(LastikUrun(
                toptanci  = "Ayko",
                stok_kodu = (urun.findtext("StokKodu", "") or "").strip(),
                marka     = (urun.findtext("Marka", "") or "").strip(),
                urun_adi  = (urun.findtext("UrunAdi", "") or "").strip(),
                fiyat     = fiyat,
                miktar    = miktar,
                dot       = dot,
                mevsim    = mevsim_bul(mevsim_raw, urun.findtext("UrunAdi")),
            ))
        except (ValueError, TypeError):
            continue

    katalog_kaydet(urunler, CACHE_KEY, CACHE_TTL, CACHE_KEY_STALE, CACHE_TTL_STALE)
    print(f"[Ayko] {len(urunler)} ürün DB cache'e yazıldı ({CACHE_TTL // 60} dk)")
    return urunler


def ayko_ara(ebat: str, marka: str = "", mevsim: str = "") -> list[LastikUrun]:
    """
    Ayko verilerini filtreler.

    ebat:   "205/55R16"  → UrunAdi içinde arar
    marka:  "Lassa"      → Marka alanında arar
    mevsim: "Yaz" / "Kış" / "4 Mevsim" → boşsa hepsi gelir
    """
    tum_urunler = ayko_verileri_getir()

    ebat_temiz = standart_ebat(ebat)
    marka_temiz  = marka.strip().upper()
    mevsim_temiz = mevsim.strip()

    sonuclar = []
    for u in tum_urunler:

        if ebat_temiz and not ebat_eslesir(ebat_temiz, u.urun_adi):
            continue

        if marka_temiz and (marka_temiz not in u.marka.upper() and marka_temiz not in u.urun_adi.upper()):
            continue

        if mevsim_temiz and mevsim_temiz.lower() not in u.mevsim.lower():
            continue

        sonuclar.append(u)

    sonuclar.sort(key=lambda x: x.fiyat)
    return sonuclar
