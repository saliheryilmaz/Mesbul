import re


# Kodları ayrı sözcük olarak ara. Örneğin NRFTGEN ve PORSCHE eşleşmemeli.
_RUN_FLAT = re.compile(
    r"(?<!\w)(?:"
    r"RFT|SSR|RSC|CSR|ZP(?:SR|S)?|HRS|ROF|DSST|SST|EMT(?:FP)?|XRP|TRF|MOE|FEXM|"
    r"R[.-]F(?:[.-]?T)?|Z[.-]P|R[.-]O[.-]F|S[.-]S[.-]R|H[.-]R[.-]S|"
    r"RUN\s*(?:ON\s*)?FLAT|FLAT\s*RUN|ZERO\s*PRESSURE|DRIVE\s*GUARD|"
    r"EXTENDED\s+MOBILITY\s+TECHNOLOGY|SELF\s+SUPPORTING\s+RUNFLAT"
    r")(?!\w)"
)
# RF tek başına güçlendirilmiş yanak anlamına da gelir. Ebat içindeki RF ayrıdır.
_RF_EBAT = re.compile(r"(?<!\d)\d{3}\s*/?\s*\d{2}\s*Z?RF\s*\d{2}(?!\d)")
_RFT_OLMAYAN = re.compile(
    r"\b(?:NON|NO|NOT|WITHOUT)\s*(?:RFT|RUN\s*(?:ON\s*)?FLAT)\b|"
    r"\b(?:RFT|RUN\s*(?:ON\s*)?FLAT)\s*(?:YOK|DEGIL|HAYIR|FALSE|0)\b"
)
_MARKA_RFT = {
    "HANKOOK": re.compile(r"\b[KWH]\d{3}B\b"),
    "NOKIAN": re.compile(r"\bFRT\b"),
    "DUNLOP": re.compile(r"\bCTT\b"),
    "FALKEN": re.compile(r"\bFEX\b"),
}


def run_flat_mi(ad, marka=""):
    metin = (ad or "").upper().replace("İ", "I").replace("Ğ", "G")
    metin = re.sub(r"[‐‑–—]", "-", metin)
    metin = re.sub(r"[_:=]", " ", metin)
    metin = re.sub(r"(?<=\w)-(?=\w{2,})", " ", metin)
    if _RFT_OLMAYAN.search(metin):
        return False
    if _RUN_FLAT.search(metin) or _RF_EBAT.search(metin):
        return True
    firma = (marka or "").upper().replace("İ", "I").strip()
    if firma in _MARKA_RFT:
        return bool(_MARKA_RFT[firma].search(metin))
    return any(_MARKA_RFT[isim].search(metin) for isim in metin.split() if isim in _MARKA_RFT)


class LastikKodlari:
    def __init__(self, terimler):
        self.kodlar = {(t.kategori, t.kod.upper()): t.pk for t in terimler}
        isaretler = [re.escape(t.kod).replace(r"\ ", r"\s*") for t in terimler
                     if t.kategori not in {"ebat", "yuk", "hiz"}]
        self.isaretler = {re.sub(r"\s+", "", t.kod.upper()).replace("İ", "I"): t.pk for t in terimler
                          if t.kategori not in {"ebat", "yuk", "hiz"}}
        kaliplar = [
            r"(?P<ebat>(?P<hl>HL)?(?P<en>\d{3})\s*/\s*(?P<oran>\d{2})\s*(?P<yapi>ZR|R)\s*(?P<jant>\d{2})(?:C|LT)?)",
            r"(?P<endeks>(?P<yuk>\d{2,3})(?:/(?P<cift>\d{2,3}))?\s*(?P<hiz>[A-Z]))",
        ]
        if isaretler:
            kaliplar.append("(?P<isaret>" + "|".join(sorted(isaretler, key=len, reverse=True)) + ")")
        self.kalip = re.compile(r"(?<!\w)(?:" + "|".join(kaliplar) + r")(?!\w)", re.I)

    def parcala(self, metin):
        """Özgün ürün adını koruyarak açıklanabilen parçaları işaretler."""
        parcalar = []
        son = 0
        for m in self.kalip.finditer(metin):
            olcu = ""
            if m["ebat"]:
                ids = [self.kodlar.get(("ebat", m["yapi"].upper()))]
                if m["hl"] and ("yapi", "HL") in self.kodlar:
                    ids.append(self.kodlar[("yapi", "HL")])
                olcu = (f'{m["en"]} mm genişlik · %{m["oran"]} yanak oranı · '
                        f'{m["jant"]} inç jant')
            elif m["endeks"]:
                ids = [self.kodlar.get(("yuk", m["yuk"]))]
                if m["cift"]:
                    ids.append(self.kodlar.get(("yuk", m["cift"])))
                ids.append(self.kodlar.get(("hiz", m["hiz"].upper())))
                if not all(ids):
                    continue
            else:
                anahtar = re.sub(r"\s+", "", m[0].upper()).replace("İ", "I")
                ids = [self.isaretler.get(anahtar)]
            if not all(ids):
                continue
            if m.start() > son:
                parcalar.append({"metin": metin[son:m.start()]})
            parcalar.append({"metin": m[0], "ids": ",".join(map(str, ids)), "olcu": olcu})
            son = m.end()
        if son < len(metin):
            parcalar.append({"metin": metin[son:]})
        return parcalar
