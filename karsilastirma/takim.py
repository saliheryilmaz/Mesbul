"""Ön ve arka için aynı desenin stoklu tekliflerine grup anahtarı verir."""
import re

from .ebat import BOYUT


def desen(urun):
    if not urun.mevsim or urun.marka in ("", "—", "Diğer", "Diger"):
        return None
    ad = BOYUT.sub(" ", urun.urun_adi.upper().replace("İ", "I"))
    marka = urun.marka.upper().replace("İ", "I")
    ad = re.sub(r"(?<!\w)" + re.escape(marka) + r"(?!\w)", " ", ad)
    ad = re.sub(r"\b(?:(?:[6-9]\d|1\d{2})(?:/\d{2,3})?\s?[A-Z]|TL|DOT\s*20\d\d)\b", " ", ad)
    # XL, run-flat ve üretici onaylarını silme.
    if not re.search(r"\b(?!XL\b|RFT\b|MO\b|AO\b)[A-Z0-9]*[A-Z][A-Z0-9]+", ad):
        return None
    return marka, " ".join(ad.split()), urun.mevsim
