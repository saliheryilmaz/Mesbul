from django.db import migrations


def terimleri_ekle(apps, schema_editor):
    terimler = apps.get_model("karsilastirma", "LastikTerimi").objects.using(schema_editor.connection.alias)

    # Üreticilerin yayımladığı OE tabloları:
    # https://www.michelin.co.uk/auto/advice/choose-tyres/marked-tyres
    # https://www.continental-tires.com/sg/en/about-us/why-continental/original-equipment/
    markalar = {
        "Volvo": ("VOL",),
        "Polestar": ("POL",),
        "Tesla": ("T0", "T1", "T2"),
        "Volkswagen": ("(+)", "⊕"),
        "Audi": ("AO1", "AO2", "RO1", "RO2"),
        "Mercedes-Benz": ("MO1",),
        "Mercedes-AMG": ("MO1 A", "MO1 B", "MO2"),
        "BMW ve Mercedes-Benz": ("★MO",),
        "Porsche": ("N1", "N2", "N3", "N4", "NA0", "NC0", "ND0", "NF0"),
        "Ferrari": ("K1", "K2", "K3"),
        "Alfa Romeo": ("AR",),
        "Aston Martin": ("AML",),
        "Maserati": ("MGT",),
        "Jaguar ve Land Rover": ("J LR",),
        "Land Rover": ("LR",),
        "Hyundai": ("HN",),
        "Genesis": ("GOE",),
        "Honda": ("H0",),
        "Lotus": ("LTS",),
        "Lucid": ("LM1",),
        "Alpine": ("A11", "A29", "A39"),
        "General Motors (Cadillac, Chevrolet, GMC)": ("TPC",),
    }
    kayitlar = [
        (kod, "onay", f"{marka} için orijinal ekipman işareti.",
         f"Lastik yanağında üretici onayı olarak kullanıldığında {marka} için geliştirilen sürümü belirtir. "
         "Uygunluğu aracın modeli, ebadı ve istenen tam kodla kontrol edin.")
        for marka, kodlar in markalar.items() for kod in kodlar
    ]
    kayitlar.extend([
        ("OE", "onay", "Orijinal ekipman.", "Aracın ilk donanımında kullanılan lastiği anlatır. VOL veya AO gibi özel kodlar hangi üreticinin onay verdiğini gösterir."),
        ("MOE", "onay", "Mercedes-Benz onaylı run-flat lastik.", "Mercedes Original Extended sürümüdür. Basınç kaybında sınırlı sürüş imkânı sağlar. Hız ve mesafe sınırları için araç kılavuzuna bakın."),
        ("★MOE", "onay", "BMW ve Mercedes-Benz onaylı run-flat sürüm.", "Yıldız ile MOE birlikte iki üreticinin onayını ve basınç kaybında sınırlı sürüş özelliğini belirtir."),
        ("MO-S", "onay", "Mercedes-Benz için sessiz sürüm.", "Kabin içindeki lastik sesini azaltmaya yönelik Mercedes-Benz onaylı sürümü belirtir."),
        ("FP", "yanak", "Anlamı markaya ve kullanım yerine bağlıdır.", "Goodyear kataloğunda jant kenarını koruyan çıkıntıyı belirtir. Michelin’in orijinal ekipman tablosunda ise Ford Performance onayıdır."),
        ("DOT", "yanak", "Lastik kimlik ve üretim tarihi işareti.", "Tam DOT dizisinin son dört rakamı üretim haftasını ve yılı gösterir. Örneğin 2324, 2024 yılının 23. haftasıdır."),
        ("TWI", "yanak", "Diş aşınma göstergesinin yeri.", "Yanak üzerindeki işaret, sırt kanalındaki küçük aşınma çıkıntısının hizasını gösterir."),
        ("Rotation", "yanak", "Dönüş yönü.", "Yönlü lastik araç ileri giderken yanaktaki okun gösterdiği yönde dönmelidir."),
        ("Outside", "yanak", "Montajda dışa bakacak yanak.", "Asimetrik lastikte bu yazının olduğu yüz aracın dışına bakar."),
        ("Inside", "yanak", "Montajda içe bakacak yanak.", "Asimetrik lastikte bu yazının olduğu yüz aracın içine bakar."),
        ("Tubeless", "yanak", "İç lastiksiz yapı.", "Hava, lastik ile uyumlu jantın arasında tutulur."),
        ("TL", "yanak", "Tubeless: iç lastiksiz.", "Ürün listelerinde iç lastiksiz yapıyı belirten kısaltmadır."),
        ("HL", "yapi", "Yüksek yük kapasiteli lastik.", "Ebatın başında görülebilir. Aynı ebattaki XL sürümden daha yüksek yük taşıyabilir. Kesin kapasite yük endeksinden okunur."),
        ("Reinforced", "yapi", "Güçlendirilmiş, ekstra yük kapasiteli lastik.", "XL gibi, aynı ebattaki standart lastiğe göre daha yüksek yük kapasitesini anlatır. Taşıma değerini yük endeksi verir."),
        ("SealTech", "yapi", "Goodyear’ın seallı lastik teknolojisi.", "Sırt bölgesindeki küçük deliklerde iç katman hava kaçağını sınırlamaya yardımcı olur. Delinme sonrası lastiği kontrol ettirin."),
        ("SoundComfort", "yapi", "Goodyear’ın süngerli lastik teknolojisi.", "İç yüzeydeki köpük kabine ulaşan uğultuyu azaltır. Katalogda SCT kısaltması da kullanılır."),
        ("SCT", "yapi", "Goodyear SoundComfort Technology.", "Lastiğin içindeki ses emici köpüğü belirtir."),
        ("RunOnFlat", "yapi", "Goodyear’ın run-flat teknolojisi.", "Basınç düştüğünde güçlendirilmiş yanaklar sınırlı sürüşe imkân verir. Araç ve lastik üreticisinin sınırlarına uyun."),
        ("DriveGuard", "yapi", "Bridgestone’un run-flat lastik ailesi.", "Basınç kaybı sonrasında sınırlı sürüş için tasarlanmıştır. Yanakta RFT işareti de görülebilir."),
    ])
    for kod, kategori, kisa, detay in kayitlar:
        terimler.get_or_create(kod=kod, kategori=kategori, defaults={
            "kisa_aciklama": kisa, "detayli_aciklama": detay,
        })


class Migration(migrations.Migration):
    dependencies = [("karsilastirma", "0016_yanak_isaretleri")]
    operations = [migrations.RunPython(terimleri_ekle)]
