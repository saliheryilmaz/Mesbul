from unittest.mock import Mock, patch

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings

from .karaoglu_servis import karaoglu_ara
from .oltay_servis import oltay_ara


@override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}})
class TedarikciMevsimTestleri(SimpleTestCase):
    def setUp(self):
        cache.clear()

    @patch("karsilastirma.oltay_servis.tedarikci_ayari", return_value="test")
    def test_oltay_onbellekten_filtreleme(self, ayar):
        xml = "<Stoklar>" + "".join(
            f"<Stok><Urun_Adi>205/55 ZR17 95V {model}</Urun_Adi>"
            "<Adet>2,00</Adet><Fiyat>3800,00</Fiyat></Stok>"
            for model in ("PRIMACY 5", "PILOT SPORT 4 S", "ALPIN A4", "GRABBER AT3", "M+S")
        ) + "</Stoklar>"
        with patch("requests.get", return_value=Mock(content=xml.encode())) as getir:
            urunler = oltay_ara("205/55R17")
            self.assertEqual([u.mevsim for u in urunler], ["Yaz", "Yaz", "Kış", "4 Mevsim", ""])
            self.assertEqual(len(oltay_ara("205/55R17", mevsim="Yaz")), 2)
            getir.assert_called_once()

    @patch("karsilastirma.karaoglu_servis.tedarikci_ayari", return_value="test")
    def test_karaoglu_model_ve_mevsim(self, ayar):
        xml = "<Products>" + "".join(
            f"<Product><Description>205/55/16 {model}</Description><Season>{etiket}</Season>"
            "<InitialStockAmount>4</InitialStockAmount><Price>3000</Price></Product>"
            for model, etiket in [
                ("I FİT+ LW31 M+S", ""), ("FRIGO 2", ""), ("NAVIGATOR 3", ""),
                ("EFFIGRIP PERF", ""), ("P ZERO WINTER", ""), ("ULTRACONTACT", "Kış"),
                ("INTENSA HP2", ""), ("VENTUS PRIME4", ""), ("ECOWING ES31", ""),
            ]
        ) + "</Products>"
        with patch("requests.get", return_value=Mock(content=xml.encode())):
            urunler = karaoglu_ara("205/55R16")
            self.assertEqual([u.mevsim for u in urunler], [
                "Kış", "Kış", "4 Mevsim", "Yaz", "Kış", "", "Yaz", "Yaz", "Yaz",
            ])
            self.assertEqual(len(karaoglu_ara("205/55R16", mevsim="Kış")), 3)
