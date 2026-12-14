import os

from .katalog_onbellek import ToptanciAramaHatasi


def tedarikci_ayari(anahtar):
    deger = os.getenv(anahtar, "").strip()
    if not deger:
        raise ToptanciAramaHatasi(f"Eksik tedarikçi ayarı: {anahtar}")
    return deger
