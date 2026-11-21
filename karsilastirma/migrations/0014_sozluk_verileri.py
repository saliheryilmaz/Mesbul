from django.db import migrations


def doldur(apps, schema_editor):
    Terim = apps.get_model("karsilastirma", "LastikTerimi")
    # Binek lastiklerinde sık kullanılan yük endeksleri, 70–125 (kg/lastik).
    kg = (335,345,355,365,375,387,400,412,425,437,450,462,475,487,500,515,530,545,
          560,580,600,615,630,650,670,690,710,730,750,775,800,825,850,875,900,925,
          950,975,1000,1030,1060,1090,1120,1150,1180,1215,1250,1285,1320,1360,
          1400,1450,1500,1550,1600,1650)
    veriler = [
        (str(i), "yuk", f"Lastik başına {agirlik} kg.",
         "Belirtilen basınç ve kullanım koşullarında tek lastiğin taşıyabileceği en yüksek yükü gösterir.")
        for i, agirlik in enumerate(kg, 70)
    ]
    for kod, hiz in zip("LMNPQRSTUHVWY", (120,130,140,150,160,170,180,190,200,210,240,270,300)):
        veriler.append((kod, "hiz", f"Hız sınıfı {hiz} km/sa.",
                        "Uygun yük ve basınçta lastiğin hız sınıfını belirtir. Trafikte yolun hız sınırı geçerlidir."))
    veriler.extend([
        ("R", "ebat", "Radyal yapılı lastik.", "Örneğin 205/55 R16 ölçüsünde 205 genişliği (mm), 55 yanak yüksekliğinin genişliğe oranını (%), 16 jant çapını (inç) gösterir."),
        ("ZR", "ebat", "Yüksek hız için radyal yapı.", "240 km/sa üzerindeki hız sınıfını belirtir. Tam hız kapasitesi için lastiğin hız endeksine bakılır."),
        ("M+S", "mevsim", "Çamur ve kar işareti.", "Üreticinin çamur ve kar için tasarladığı lastiklerde görülür. Tek başına standart kar tutunma testini geçtiğini göstermez."),
        ("3PMSF", "mevsim", "Karda tutunma testini geçmiş lastik.", "Üç tepeli dağın içindeki kar tanesi, lastiğin standart testte gerekli kar tutunma düzeyini karşıladığını gösterir."),
        ("XL", "yapi", "Ekstra yük kapasiteli lastik.", "Aynı ebattaki standart lastiğe göre uygun basınçta daha fazla yük taşıyabilir. Kilogram karşılığı için yük endeksine bakılır."),
    ])
    for kod in ("Run Flat", "RFT", "SSR", "ZP", "ROF"):
        veriler.append((kod, "yapi", "Basınç kaybında sınırlı sürüş.",
                        "Hava kaybından sonra servise ulaşmak için sınırlı mesafe gidilebilir. Hız ve mesafe sınırı lastiğe ve araca göre değişir."))
    for kod, marka in (("MO", "Mercedes-Benz"), ("AO", "Audi"), ("★", "BMW Grubu"), ("N0", "Porsche")):
        veriler.append((kod, "onay", f"{marka} onaylı lastik.",
                        f"{marka} için geliştirilip onaylanan sürümü belirtir. Uygunluk araç modeline ve ebada bağlıdır."))
    Terim.objects.using(schema_editor.connection.alias).bulk_create([
        Terim(kod=k, kategori=c, kisa_aciklama=a, detayli_aciklama=d) for k,c,a,d in veriler
    ])


class Migration(migrations.Migration):
    dependencies = [("karsilastirma", "0013_lastik_sozlugu")]
    operations = [migrations.RunPython(doldur)]
