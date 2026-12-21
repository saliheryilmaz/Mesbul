"""
Art4 XML Servisi (xmlbankasi.com)

XML yapısı:
    <Products>
      <Product>
        <Product_code><![CDATA[ 2323700-24 ]]></Product_code>
        <Brand><![CDATA[ Pirelli ]]></Brand>
        <Name><![CDATA[ Pirelli Cinturato P7 215/55R17 ... Yaz Lastiği (Üretim Yılı: 2024) ]]></Name>
        <urun_stok>1</urun_stok>
        <mevsim>Yaz</mevsim>          ← bazen boş
        <üretim_tarihi>2024</üretim_tarihi>  ← bazen boş
        <Fiyat>5000.00</Fiyat>
      </Product>
      ...
    </Products>

NOT: mevsim ve üretim_tarihi boşsa Name alanından çıkarılır.
     urun_stok = 0 olanlar atlanır.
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

CACHE_KEY       = "art4_tum_urunler_m1"
CACHE_KEY_STALE = f"{CACHE_KEY}_stale"
CACHE_TTL       = 55 * 60        # 55 dakika
CACHE_TTL_STALE = 24 * 60 * 60   # 24 saat fallback

# Name alanındaki üretim yılı pattern'i: "(Üretim Yılı: 2024)" veya "(Üretim Yılı:2024)"
_DOT_RE     = re.compile(r'[Üü]retim\s*[Yy]ıl[ıi]\s*:?\s*(20\d{2})', re.IGNORECASE)
# Ebat pattern: 205/55R16 veya 205/55R16C tarzı
_EBAT_RE    = re.compile(r'\d{3}/\d{2}R\d{2}[A-Z]?', re.IGNORECASE)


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


def _dot_cikar(tarihi_alan: str, name: str) -> str:
    """
    Önce üretim_tarihi alanına bak, boşsa Name içindeki '(Üretim Yılı: 2024)' pattern'ini çek.
    """
    if tarihi_alan and tarihi_alan.strip():
        m = re.search(r'20\d{2}', tarihi_alan)
        if m:
            return m.group()

    m = _DOT_RE.search(name)
    return m.group(1) if m else ""


@katalog_onbellek(CACHE_KEY, CACHE_KEY_STALE)
def art4_verileri_getir() -> list[LastikUrun]:
    """
    Art4 XML'ini çekip tüm ürün listesini döner.
    Django DB cache'e yazar.
    """
    try:
        resp = requests.get(tedarikci_ayari("ART4_XML_URL"), timeout=20)
        resp.raise_for_status()
        # XML encoding sorunu olmaması için bytes üzerinden parse
        root = ET.fromstring(resp.content)
    except requests.RequestException as e:
        raise ToptanciAramaHatasi("Bağlantı hatası") from e
    except ET.ParseError as e:
        raise ToptanciAramaHatasi("XML parse hatası") from e

    urunler = []
    for urun in root.findall("Product"):
        try:
            miktar = stok_oku(urun.findtext("urun_stok", "0") or "0")
            if miktar <= 0:
                atla("stoksuz")
                continue

            fiyat = fiyat_oku(urun.findtext("Fiyat", "0") or "0")
            if fiyat < 100:
                atla("fiyat")
                continue

            name          = (urun.findtext("Name", "") or "").strip()
            mevsim_alan   = (urun.findtext("mevsim", "") or "").strip()
            tarih_alan    = (urun.findtext("üretim_tarihi", "") or "").strip()

            urunler.append(LastikUrun(
                toptanci  = "Art4",
                stok_kodu = (urun.findtext("Product_code", "") or "").strip(),
                marka     = (urun.findtext("Brand", "") or "").strip(),
                urun_adi  = name,
                fiyat     = fiyat,
                miktar    = miktar,
                dot       = _dot_cikar(tarih_alan, name),
                mevsim    = mevsim_bul(mevsim_alan, name),
            ))
        except (ValueError, TypeError):
            continue

    katalog_kaydet(urunler, CACHE_KEY, CACHE_TTL, CACHE_KEY_STALE, CACHE_TTL_STALE)
    print(f"[Art4] {len(urunler)} ürün DB cache'e yazıldı ({CACHE_TTL // 60} dk)")
    return urunler


def art4_ara(ebat: str, marka: str = "", mevsim: str = "") -> list[LastikUrun]:
    """
    Art4 verilerini filtreler.

    ebat:   "205/55R16"  → Name içinde arar
    marka:  "Continental" → Brand alanında arar
    mevsim: "Yaz" / "Kış" / "4 Mevsim" → boşsa hepsi gelir
    """
    tum_urunler = art4_verileri_getir()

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
