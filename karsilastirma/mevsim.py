"""Tedarikçi etiketlerini sonuç filtresindeki mevsim adlarına çevir."""
import re
from html import unescape

_HARFLER = str.maketrans("İıŞşÖöÜüÇçĞğ", "iissoouuccgg")
_DORT = re.compile(
    r"\b(?:(?:4|dort|her)\s*mevsim|(?:4|four|all)\s*seasons?|"
    r"all\s*weather|cross\s*climate|multi\s*season|multi\s*ways(?:\s*2)?\b)"
)
_KIS = re.compile(
    r"\b(?:kis(?:lik)?\b|winter|snow|ultra\s*grip|blizzak|polarmaxx|"
    r"alpin\d*\b|ice\s*contact|wintrac|dw\s*510\s*e\b)"
)
_YAZ = re.compile(r"\b(?:yaz(?:lik)?|summer|revola|turanza\s*6)\b")


def mevsim_bul(*kaynaklar: str | None) -> str:
    """Alan ve model çelişirse veya ipucu yoksa etiketi boş bırak."""
    bulunan = set()
    for kaynak in kaynaklar:
        if not kaynak:
            continue
        metin = unescape(str(kaynak)).translate(_HARFLER).lower()
        metin = re.sub(r"[^a-z0-9]+", " ", metin)
        if _DORT.search(metin):
            bulunan.add("4 Mevsim")
        if _KIS.search(metin):
            bulunan.add("Kış")
        if _YAZ.search(metin):
            bulunan.add("Yaz")
    return bulunan.pop() if len(bulunan) == 1 else ""
