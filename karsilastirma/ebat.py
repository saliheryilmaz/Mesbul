"""Aynı binek ebadının klavye ve katalog yazımları."""
import re
from functools import lru_cache

BOYUT = re.compile(r"(\d{3})[ /-]*(\d{2})[ /-]*(?:Z?RF?)?[ /-]*(\d{2})(C|LT)?", re.I)


def standart_ebat(deger):
    deger = deger.strip().upper()
    m = BOYUT.fullmatch(deger)
    if not m:
        return deger
    return f"{m[1]}/{m[2]}R{m[3]}{m[4] or ''}"


@lru_cache(maxsize=512)
def urun_kalibi(ebat):
    m = BOYUT.fullmatch(ebat)
    if not m:
        return None
    ek = m[4] or r"(?!C\b|LT\b)"
    return re.compile(
        rf"(?<!\d){m[1]}[ /-]*{m[2]}[ /-]*(?:Z?RF?)?[ /-]*{m[3]}{ek}(?!\d|[.,]\d)", re.I
    )


def ebat_eslesir(ebat, ad):
    kalip = urun_kalibi(ebat)
    if kalip:
        return bool(kalip.search(ad))
    return ebat in ad.upper().replace(" ", "")


def ebat_gecerli(ebat):
    # Kısa sayıları katalogdaki fiyat, stok kodu veya DOT ile eşleştirme.
    return bool(BOYUT.fullmatch(ebat) or re.fullmatch(
        r"(?:LT|P|T)?(?:\d{3}(?:/\d{2})?|\d{1,2}(?:[.,]\d{1,2})?(?:X\d{1,2}(?:[.,]\d{1,2})?)?)"
        r"\s*Z?R\s*\d{2}(?:[.,]5)?(?:C|LT|CP)?", ebat
    ))
