from django.db import migrations


def continental_terimlerini_ekle(apps, schema_editor):
    terimler = apps.get_model("karsilastirma", "LastikTerimi").objects.using(schema_editor.connection.alias)
    kayitlar = [
        ("yanak", "FR", "Continental’in jant kenarı koruması.",
         "Lastik yanağındaki kauçuk çıkıntı, kaldırıma hafifçe sürtüldüğünde jant kenarının çizilmesini azaltmaya yardımcı olur."),
        ("yapi", "TS 870 P", "WinterContact serisinin performans odaklı kış modeli.",
         "TS 870 P adının sonundaki P, güçlü binek araçlar ve SUV’lar için geliştirilen modeli ayırt eder. "
         "Lastiğin hız sınıfını öğrenmek için yük endeksinden sonraki harfe bakılır."),
    ]
    for kategori, kod, kisa, detay in kayitlar:
        terimler.get_or_create(kategori=kategori, kod=kod, defaults={
            "kisa_aciklama": kisa, "detayli_aciklama": detay,
        })


class Migration(migrations.Migration):
    dependencies = [("karsilastirma", "0017_oe_ve_yanak_terimleri")]
    operations = [migrations.RunPython(continental_terimlerini_ekle)]
