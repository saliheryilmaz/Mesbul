from unittest.mock import Mock, patch

from django.core.cache import cache
from django.template.loader import render_to_string
from django.test import SimpleTestCase, override_settings

from . import views
from .mevsim import mevsim_bul
from .uspa_servis import LastikUrun


@override_settings(CACHES={"default": {
    "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
    "LOCATION": "mevsim-test",
}})
class MevsimTestleri(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def test_etiketler(self):
        for beklenen, metinler in {
            "Kış": ["KIŞLIK", "KIS", "Kış", "WİNTERCONTACT", "Polarmaxx", "Snowmaster 2"],
            "4 Mevsim": ["DÖRTMEVSİM", "Dört Mevsim", "All-Season", "4Seasons", "4MEVSİM"],
            "Yaz": ["Yazlık", "YAZ", "Summer"],
            "": ["", "94W XL", "ALL-TERRAIN", "M+S 3PMSF", "TBR", "4x4", "2026"],
        }.items():
            for metin in metinler:
                with self.subTest(metin=metin):
                    self.assertEqual(mevsim_bul(metin), beklenen)
        self.assertEqual(mevsim_bul("Yaz", "225/40R18 WINTER"), "")

    def sorgula(self, ad, xml="", veri=None):
        yanit = Mock(content=xml.encode())
        yanit.json.return_value = veri
        ara = views.TOPTANCI_ARAMALARI[ad]
        with (
            patch(ara.__module__ + ".tedarikci_ayari", return_value="test"),
            patch("requests.get", return_value=yanit),
        ):
            return ara("205/55R16")

    def test_halil_yilmaz_bos_mevsim_ve_filtreler(self):
        modeller = {
            "Kış": ["91H DW510E", "91H SNOWAYS 5", "91H BLIZZAK 6"],
            "4 Mevsim": ["91V MULTIWAYS 2"],
            "Yaz": ["91V REVOLA", "91V REVOLA", "91V TURANZA 6"],
        }
        xml = "<Urunler>" + "".join(
            f"<Urun><UrunAdi>205/55R16 {model}</UrunAdi><Mevsim/>"
            "<Miktar>20</Miktar><Fiyat>3500</Fiyat></Urun>"
            for grup in modeller.values() for model in grup
        ) + "</Urunler>"
        self.assertEqual(len(self.sorgula("Halil Yılmaz", xml)), 7)
        ara = views.TOPTANCI_ARAMALARI["Halil Yılmaz"]
        for mevsim, grup in modeller.items():
            self.assertCountEqual(
                [u.urun_adi for u in ara("205/55R16", "", mevsim)],
                [f"205/55R16 {model}" for model in grup],
            )
        self.assertEqual(mevsim_bul("TURANZA ALL SEASON 6"), "4 Mevsim")

    def test_sayisal_kodlar(self):
        xml = "<ProductList>" + "".join(
            f"<ProductShared><Season>{kod}</Season><Price>3200</Price>"
            "<ProductName>205/55 R16</ProductName><StockNumberSort>4</StockNumberSort></ProductShared>"
            for kod in ("0", "1", "2", "9")
        ) + "</ProductList>"
        for ad in ("Yılkarlas", "Mollaoğlu"):
            with self.subTest(ad=ad):
                self.assertCountEqual([u.mevsim for u in self.sorgula(ad, xml)], ["Yaz", "Kış", "4 Mevsim", ""])

    def test_oltay_hiz_harfi_ve_ebat(self):
        xml = """<Stoklar><Stok><Urun_Adi>205/55 ZR16 94W XL</Urun_Adi>
            <Adet>2,00</Adet><Fiyat>3800,00</Fiyat></Stok></Stoklar>"""
        urun, = self.sorgula("Oltay", xml)
        self.assertEqual((urun.mevsim, urun.fiyat, urun.miktar), ("", 3800, 2))

    def test_otosemih(self):
        xml = """<urunler><urun><urunismi>STARMAXX 205/55 R16 TL 91H KIS</urunismi>
            <stokadedi>5</stokadedi><kdvdahilfiyati>2000</kdvdahilfiyati></urun></urunler>"""
        urun, = self.sorgula("OtoSemih", xml)
        self.assertEqual(urun.mevsim, "Kış")

    def test_xml_mevsim(self):
        xml = """<Urunler><Urun><UrunAdi>205/55R16</UrunAdi><Mevsim>KIŞ</Mevsim>
            <Miktar>5</Miktar><Fiyat>3000</Fiyat></Urun></Urunler>"""
        for ad in ("Çakıroğlu", "Halil Yılmaz"):
            with self.subTest(ad=ad):
                urun, = self.sorgula(ad, xml)
                self.assertEqual(urun.mevsim, "Kış")

    def test_keskin(self):
        xml = """<Stoklar><Stok><MEVSIM>4 MEVSİM</MEVSIM><ACIKLAMA>205/55R16</ACIKLAMA>
            <SEARCHKEYWORDS>205/55R16</SEARCHKEYWORDS><ADET>4</ADET><BAYI>3000</BAYI></Stok></Stoklar>"""
        urun, = self.sorgula("Keskin Lastik", xml)
        self.assertEqual(urun.mevsim, "4 Mevsim")

    def test_netlastik(self):
        urun, = self.sorgula("NetLastik", veri={"products": [
            dict(name="205/55R16", seasonType="Winter", price=3000, stock=4),
        ]})
        self.assertEqual(urun.mevsim, "Kış")

    def test_masaustu_ve_mobil_bayi_linkleri_ve_belirsiz_mevsim(self):
        adresler = {
            "Simetri": "https://b2b.continentaldas.com/#!/login",
            "Yılkarlas": "https://b2b.medlastik.com/tr",
            "Dinçbay": "https://bayi.dincbay.com.tr/tr",
            "Ayko": "https://b2b.ayko.com.tr/Default.asp#orta",
            "Art4": "https://b2b.lastikjantavm.com/",
            "Çakıroğlu": "https://b2b.cakirogluotomotiv.com/B2B_Stoklar.asp",
            "Halil Yılmaz": "https://b2b.halilyilmazotomotiv.com/index.asp?r=1",
            "OtoSemih": "https://portal.otosemih.com/giris",
        }
        self.assertNotIn("Degeras", views.TOPTANCI_ARAMALARI)
        self.assertTrue(views.TOPTANCI_ARAMALARI.keys() <= views.B2B_LINKLER.keys())
        urunler = [LastikUrun(ad, "1", "Marka", "Model", 2500, 4, "2026", "") for ad in adresler]
        html = render_to_string("karsilastirma/sonuclar.html", {
            "sonuclar": urunler, "b2b_linkler": views.B2B_LINKLER, "ebat": "205/55R16",
        })
        for ad, adres in adresler.items():
            self.assertEqual(views.B2B_LINKLER[ad]["url"], adres)
            self.assertEqual(html.count(f'href="{adres}"'), 2)
        self.assertNotIn('class="mevsim-badge mv-yaz"', html)
        self.assertNotIn('class="mb mb-season"', html)

    def test_kis_simgesi_her_iki_gorunumde_de_gosterilir(self):
        urun = LastikUrun("OtoSemih", "1", "Marka", "Model", 2500, 4, "2026", "Kış")
        html = render_to_string("karsilastirma/sonuclar.html", {
            "sonuclar": [urun], "b2b_linkler": views.B2B_LINKLER, "ebat": "205/55R16",
        })
        self.assertEqual(html.count('data-mevsim="Kış"'), 2)
        self.assertIn('class="mevsim-badge mv-kis">❄️ Kış', html)
        self.assertIn('class="mb mb-season">❄️ Kış', html)
