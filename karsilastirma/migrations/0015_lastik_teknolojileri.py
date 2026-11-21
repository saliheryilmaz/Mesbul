from django.db import migrations


def teknolojileri_ekle(apps, schema_editor):
    terimler = apps.get_model("karsilastirma", "LastikTerimi").objects.using(schema_editor.connection.alias)

    seal = ("Lastiğin içindeki sızdırmaz tabaka, sırt bölgesindeki küçük deliklerden hava kaçışını "
            "azaltır. Delinmeden sonra lastiği serviste kontrol ettirin.")
    sunger = ("Lastiğin iç yüzeyindeki ses emici köpük, içerideki havanın titreşiminden doğan "
              "uğultuyu azaltır. Böylece araç kabinine daha az ses ulaşır.")
    runflat = ("Güçlendirilmiş yanaklar basınç kaybından sonra lastiği sınırlı süre taşır. "
               "Servise giderken araç ve lastik üreticisinin hız ve mesafe sınırlarına uyun.")

    kayitlar = [
        ("Seal", "Seallı lastik: sırt bölgesinde sızdırmazlık.", seal),
        ("Selfseal", "Michelin’in seallı lastik teknolojisi.", seal),
        ("Seal Inside", "Pirelli’nin seallı lastik teknolojisi.", seal),
        ("ContiSeal", "Continental’in seallı lastik teknolojisi.", seal),
        ("Sealguard", "Hankook’un seallı lastik teknolojisi.", seal),
        ("SEG", "Hankook Sealguard katalog kodu.", seal),
        ("ZP", "Michelin Zero Pressure: run-flat lastik.", runflat),
        ("SSR", "Continental’in run-flat lastik kodu.", runflat),
        ("HRS", "Hankook Runflat System: run-flat lastik.",
         "Hankook kataloğunda bu kod HRS olarak yazılır. " + runflat),
        ("PNCS", "Pirelli’nin ses emici süngerli lastiği.", sunger),
        ("ContiSilent", "Continental’in ses emici süngerli lastiği.", sunger),
        ("Acoustic", "Michelin’in ses emici süngerli lastiği.", sunger),
        ("Sound Absorber", "Hankook’un ses emici süngerli lastiği.", sunger),
        ("SOA", "Hankook Sound Absorber katalog kodu.", sunger),
        ("Silent", "Sessiz sürüşü anlatan ifade.",
         "Süngerli yapıyı doğrulamak için ürünün teknoloji işaretine bakın. "
         "Pirelli PNCS, Continental ContiSilent, Michelin Acoustic, Hankook Sound Absorber adını kullanır."),
    ]
    for kod, kisa, detay in kayitlar:
        terim, yeni = terimler.get_or_create(
            kategori="yapi", kod=kod, defaults={"kisa_aciklama": kisa, "detayli_aciklama": detay}
        )
        # 0014 ile gelen genel açıklamayı güncelle; yöneticinin düzenlediği metni koru.
        if not yeni and kod in {"ZP", "SSR"}:
            terimler.filter(
                pk=terim.pk, kisa_aciklama="Basınç kaybında sınırlı sürüş.",
                detayli_aciklama="Hava kaybından sonra servise ulaşmak için sınırlı mesafe gidilebilir. "
                                 "Hız ve mesafe sınırı lastiğe ve araca göre değişir.",
            ).update(kisa_aciklama=kisa, detayli_aciklama=detay)


class Migration(migrations.Migration):
    dependencies = [("karsilastirma", "0014_sozluk_verileri")]
    operations = [migrations.RunPython(teknolojileri_ekle)]
