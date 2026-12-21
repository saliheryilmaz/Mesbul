"""
OtoSemih XML Servisi

XML yapısı:
    <urun>
        <ureticistokkodu><![CDATA[ DAYTON 11015 ]]></ureticistokkodu>
        <urunismi><![CDATA[ DAYTON 185/65R15 88H TOURING2 YAZLIK ]]></urunismi>
        <stokadedi><![CDATA[ 16 ]]></stokadedi>
        <kdvdahilfiyati><![CDATA[ 2664.00 ]]></kdvdahilfiyati>
        <urunaciklamasi><![CDATA[ ...Mevsim: Yaz... ]]></urunaciklamasi>
        <urununbulundugudepobilgisi>SAKARYA</urununbulundugudepobilgisi>
        <dottarihi><![CDATA[ ]]></dottarihi>
    </urun>

NOTLAR:
  - Marka ayrı alan yok → urunismi'nin ilk kelimesi marka
  - Mevsim ayrı alan yok → urunismi'nde YAZLIK/KISLIK veya urunaciklamasi'nda
  - Fiyat KDV dahil (kdvdahilfiyati)
"""

import re
import html
import requests
import xml.etree.ElementTree as ET
from dataclasses import dataclass


from .mevsim import mevsim_bul
from .tedarikci_ayarlari import tedarikci_ayari
from .ebat import ebat_eslesir, standart_ebat
from .degerler import atla, fiyat_oku, stok_oku
from .katalog_onbellek import ToptanciAramaHatasi, katalog_kaydet, katalog_onbellek

CACHE_KEY        = "otosemih_tum_urunler_m1"
CACHE_KEY_STALE = f"{CACHE_KEY}_stale"
CACHE_TTL        = 55 * 60
CACHE_TTL_STALE  = 24 * 60 * 60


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
    depo:      str = ""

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


# ── Yardımcı fonksiyonlar ──────────────────────────────────────────────────

def _cdata_temizle(metin: str) -> str:
    if not metin:
        return ""
    temiz = html.unescape(metin)
    temiz = re.sub(r'<[^>]+>', ' ', temiz)
    return temiz.strip()


def _marka_cikar(urun_adi: str) -> str:
    """
    Önce bilinen markalar listesinde ara, sonra ebat öncesi kelimeler.
    'DAYTON 185/65R15...' → 'Dayton'
    '195/75R16C ... DAYTON VAN' → 'Dayton'
    """
    markalar = [
        "Continental", "Michelin", "Pirelli", "Bridgestone", "Goodyear",
        "Lassa", "Petlas", "Hankook", "Dunlop", "Yokohama", "Nokian",
        "Starmaxx", "Nexen", "Kumho", "Falken", "Firestone", "Maxxis",
        "Linglong", "Triangle", "Kormoran", "BFGoodrich", "Debica", "Tigar",
        "Accelera", "Nankang", "Toyo", "Sailun", "Uniroyal", "Barum",
        "Sava", "Matador", "Semperit", "Riken", "Giti", "Leao",
        "Westlake", "Goodride", "Gripmax", "Milestone", "Minerva", "Apollo",
        "Dayton", "Fulda", "Kleber", "Vredestein", "General", "Cooper",
        "Windforce", "Wintech", "Doublestar", "Comforser",
        "Roadstone", "Zeetex", "Mazzini", "Torque", "Haida",
        "Austone", "Aplus", "Cachland", "Wanli", "Nitto", "Radar",
    ]
    low = urun_adi.lower()
    found = next((m for m in markalar if m.lower() in low), None)
    if found:
        return found

    # Fallback: ebat öncesi kelimeler
    kelimeler = urun_adi.split()
    marka_kelimeleri = []
    for kelime in kelimeler:
        if re.match(r'^\d', kelime):
            break
        marka_kelimeleri.append(kelime)
    return " ".join(marka_kelimeleri).title() if marka_kelimeleri else "Diğer"


@katalog_onbellek(CACHE_KEY, CACHE_KEY_STALE)
def otosemih_verileri_getir() -> list[LastikUrun]:
    """OtoSemih XML'ini çekip tüm ürün listesini döner. Django DB cache kullanır."""
    try:
        resp = requests.get(tedarikci_ayari("OTOSEMIH_XML_URL"), timeout=20)
        resp.raise_for_status()
        root = ET.fromstring(resp.content)
    except requests.RequestException as e:
        raise ToptanciAramaHatasi("Bağlantı hatası") from e
    except ET.ParseError as e:
        raise ToptanciAramaHatasi("XML parse hatası") from e

    urunler = []
    for urun in root.findall("urun"):
        try:
            fiyat_str = _cdata_temizle(urun.findtext("kdvdahilfiyati", "0"))
            fiyat     = fiyat_oku(fiyat_str or "0")
            if fiyat == 0:
                atla("fiyat")
                continue

            miktar_str = _cdata_temizle(urun.findtext("stokadedi", "0"))
            miktar     = stok_oku(miktar_str or "0")

            urun_adi  = _cdata_temizle(urun.findtext("urunismi",          ""))
            aciklama  = _cdata_temizle(urun.findtext("urunaciklamasi",     ""))
            dot       = _cdata_temizle(urun.findtext("dottarihi",          ""))
            stok_kodu = _cdata_temizle(urun.findtext("ureticistokkodu",    ""))
            depo      = (urun.findtext("urununbulundugudepobilgisi") or "").strip()

            urunler.append(LastikUrun(
                toptanci  = "OtoSemih",
                stok_kodu = stok_kodu,
                marka     = _marka_cikar(urun_adi),
                urun_adi  = urun_adi,
                fiyat     = fiyat,
                miktar    = miktar,
                dot       = dot,
                mevsim    = mevsim_bul(urun.findtext("mevsim"), aciklama, urun_adi),
                depo      = depo,
            ))
        except (ValueError, TypeError):
            continue

    katalog_kaydet(urunler, CACHE_KEY, CACHE_TTL, CACHE_KEY_STALE, CACHE_TTL_STALE)
    print(f"[OtoSemih] {len(urunler)} ürün DB cache'e yazıldı ({CACHE_TTL // 60} dk)")
    return urunler


def otosemih_ara(ebat: str, marka: str = "", mevsim: str = "") -> list[LastikUrun]:
    """
    OtoSemih verilerini filtreler.
    ebat:   "205/55R16" → urunismi içinde arar
    marka:  "Continental" → marka alanında arar
    mevsim: "Yaz" / "Kış" / "4 Mevsim"
    """
    tum_urunler = otosemih_verileri_getir()

    ebat_temiz = standart_ebat(ebat)
    marka_upper  = marka.strip().upper()
    mevsim_temiz = mevsim.strip().lower()

    sonuclar = []
    for u in tum_urunler:

        # Ebat eşleşmesi
        if ebat_temiz and not ebat_eslesir(ebat_temiz, u.urun_adi):
            continue

        # Marka filtresi — marka alanında VEYA ürün adında ara
        if marka_upper and (marka_upper not in u.marka.upper() and marka_upper not in u.urun_adi.upper()):
            continue

        # Mevsim filtresi
        if mevsim_temiz and mevsim_temiz not in u.mevsim.lower():
            continue

        sonuclar.append(u)

    sonuclar.sort(key=lambda x: x.fiyat)
    return sonuclar
