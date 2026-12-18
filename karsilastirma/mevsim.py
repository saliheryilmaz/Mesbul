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


_MODEL_KURALLARI = {
    "4 Mevsim": re.compile(
        r"\b(?:navigator\s*3|grabber\s*(?:at[23]|x3)|all\s*terrain t a ko[23]|"
        r"all\s*terrain ko[23]|trail terrain bfgoodrich)\b"
    ),
    "Kış": re.compile(
        r"\b(?:frigo|wint(?:210|240|270)?|ug\s*(?:perf\w*|[89]|ice)|i\s*cept|i\s*fit\s*lw31|"
        r"lw31|w462b?|w320|eskimo)\b"
    ),
    "Yaz": re.compile(
        r"\b(?:primacy\s*(?:[345]|r)|pilot sport\s*(?:[345]|ev)|ps ev ac pol|"
        r"ultra\s*contact|(?:conti)?(?:premium|sport|eco)contact\s*\d*|"
        r"ventus\s*(?:prime\s*\d*|s1|evo)|intensa\s*(?:u?hp|suv)\s*2?|"
        r"effi(?:cient)?grip\s*(?:perf\w*|compact|suv)\s*2?|ecowing es31|"
        r"eag(?:le)? f1 (?:asym\w*|supersport)|eagle sport 2|turanza t005|"
        r"ecsta (?:sport )?(?:ps71|ps72|hs52)|s fit(?:2| eq)|"
        r"latitude sport|ion (?:evo|gt)|cinturato p7|p\s*zero)\b"
    ),
}


_ETIKETLER = {"4 Mevsim": _DORT, "Kış": _KIS, "Yaz": _YAZ}


def mevsim_bul(*kaynaklar: str | None, model: str = "") -> str:
    """Alan ve model çelişirse veya ipucu yoksa etiketi boş bırak."""
    bulunan = set()
    for kaynak in (*kaynaklar, model):
        if not kaynak:
            continue
        metin = unescape(str(kaynak)).translate(_HARFLER).lower()
        metin = re.sub(r"[^a-z0-9]+", " ", metin)
        etiketler = {ad for ad, desen in _ETIKETLER.items() if desen.search(metin)}
        # Örneğin P Zero Winter için açık mevsim ifadesi önceliklidir.
        if kaynak == model and not etiketler:
            etiketler = {ad for ad, desen in _MODEL_KURALLARI.items() if desen.search(metin)}
        bulunan.update(etiketler)
    return bulunan.pop() if len(bulunan) == 1 else ""
