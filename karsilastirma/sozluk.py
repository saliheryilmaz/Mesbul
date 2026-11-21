import re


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
