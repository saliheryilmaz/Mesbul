"""Tedarikçi kataloglarındaki fiyat ve adet alanları."""
import re
from contextvars import ContextVar
from math import isfinite

# Her katalog isteğinin atlanan satırları kendi ölçümüne yazılır.
atlanan = ContextVar("atlanan", default=None)


def atla(neden):
    sayac = atlanan.get()
    if sayac is not None:
        sayac[neden] += 1


def sayi(raw, *, binlik=False):
    s = str(raw or "0").strip().replace("\u00a0", "").replace(" ", "")
    if "." in s and "," in s:
        ayrac = "." if s.rfind(",") > s.rfind(".") else ","
        ondalik = "," if ayrac == "." else "."
        tam, kesir = s.rsplit(ondalik, 1)
        if not kesir.isdigit() or not re.fullmatch(r"[+-]?\d{1,3}(?:" + re.escape(ayrac) + r"\d{3})+", tam):
            raise ValueError("Geçersiz basamak grubu")
        s = s.replace(ayrac, "")
    elif binlik and re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", s):
        s = s.replace(".", "").replace(",", "")
    sonuc = float(s.replace(",", "."))
    if not isfinite(sonuc):
        raise ValueError("Geçersiz sayı")
    return sonuc


def fiyat_oku(raw, *, binlik=False):
    try:
        return sayi(raw, binlik=binlik)
    except ValueError:
        atla("fiyat")
        raise


def stok_oku(raw):
    try:
        return max(0, int(sayi(str(raw or "0").strip().rstrip("+"))))
    except ValueError:
        atla("stoksuz")
        raise
