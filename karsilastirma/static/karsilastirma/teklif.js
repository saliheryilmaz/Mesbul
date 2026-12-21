(() => {
  'use strict';
  const byId = id => document.getElementById(id);
  const urunler = JSON.parse(byId('teklif-urunleri').textContent);
  const ayar = JSON.parse(byId('teklif-ayar').textContent);
  const dialog = byId('teklif');
  const form = byId('teklif-form');
  const alan = form.elements;
  const durum = byId('t-durum');
  const notlar = byId('not-fab');
  if (notlar) byId('teklif-ac').before(notlar);
  const secilenler = new Map();
  const tutar = new Intl.NumberFormat('tr-TR', {minimumFractionDigits:2, maximumFractionDigits:2});
  const tl = kurus => tutar.format(kurus / 100) + ' ₺';
  const kurus = fiyat => Math.round(Number(fiyat) * 100);
  const etiket = u => [u.ad.includes(u.ebat) ? '' : u.ebat, u.marka, u.ad, u.mevsim, u.dot && u.dot !== '0' ? 'DOT\u00a0' + u.dot : ''].filter(Boolean).join(' · ');
  function eleman(tur, yazi) {
    const el = document.createElement(tur);
    el.textContent = yazi;
    return el;
  }
  for (const [k, v] of Object.entries(ayar || {})) alan[k].value = v;

  const icerik = dialog.querySelector('.t-icerik');
  const secici = byId('t-secici');
  const baslat = byId('teklif-ac');
  let musteriMetni = '';
  function ikon(id) {
    const ns = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('aria-hidden', 'true');
    const use = document.createElementNS(ns, 'use');
    use.setAttribute('href', '#t-' + id);
    svg.append(use);
    return svg;
  }
  function dugme(ad, simge, tikla) {
    const b = document.createElement('button');
    b.type = 'button';
    b.title = ad;
    b.setAttribute('aria-label', ad);
    b.append(ikon(simge));
    b.onclick = tikla;
    return b;
  }
  function butonlar() {
    const sayi = baslat.querySelector('b');
    sayi.textContent = secilenler.size;
    sayi.hidden = !secilenler.size;
    baslat.querySelector('span').textContent = secilenler.size ? 'Teklifim' : 'Teklif hazırla';
    document.querySelectorAll('[data-ekle]').forEach(b => {
      const secili = secilenler.has(b.dataset.ekle);
      if (b.getAttribute('aria-pressed') === String(secili)) return;
      b.setAttribute('aria-pressed', String(secili));
      const yazi = secili ? 'Düzenle' : 'Teklif';
      b.replaceChildren(ikon(secili ? 'tik' : 'belge'), eleman('span', yazi));
    });
  }
  function ekran(mod) {
    const sec = mod === 'sec';
    dialog.dataset.mod = mod;
    secici.hidden = !sec;
    icerik.hidden = sec;
    durum.textContent = '';
    if (!dialog.open) dialog.showModal();
    dialog.scrollTop = 0;
    if (sec) {
      byId('t-ara').value = '';
      byId('t-geri').textContent = secilenler.size ? 'Teklife dön' : 'Sonuçlara dön';
      listele();
    }
    byId('teklif-kapat').focus({preventScroll:true});
  }
  function listele() {
    const liste = byId('t-urunler');
    liste.replaceChildren();
    const sorgu = byId('t-ara').value.trim().toLocaleLowerCase('tr');
    const gorunen = document.querySelectorAll('.data-row:not(.hidden)');
    for (const {dataset:d} of gorunen) {
      const u = urunler[d.no];
      if (!u || u.stok < 1 || secilenler.has(d.no)) continue;
      const baslik = etiket(u);
      if (!(baslik + ' ' + d.toptanci).toLocaleLowerCase('tr').includes(sorgu)) continue;
      const b = document.createElement('button');
      b.type = 'button';
      const bilgi = eleman('span','');
      bilgi.append(eleman('strong',baslik), eleman('small',d.toptanci + ' · Stok ' + u.stok));
      b.append(bilgi, eleman('b',tl(kurus(u.fiyat))), ikon('arti'));
      b.onclick = () => sec(d.no);
      liste.append(b);
    }
    if (!liste.childElementCount) liste.append(eleman('p','Bu filtrelerle eklenebilecek stoklu ürün bulunamadı.'));
  }
  function sec(key) {
    if (!secilenler.has(key)) {
      const urun = urunler[key];
      const adet = Number(byId('adet-filter').value || 1);
      if (!urun || urun.stok < adet) return;
      secilenler.set(key, {urun, adet});
      butonlar();
    }
    secimleriGoster();
    ekran('duzenle');
  }
  function ac() {
    secimleriGoster();
    ekran(secilenler.size ? 'duzenle' : 'sec');
  }
  baslat.onclick = ac;
  byId('t-ekle').onclick = () => ekran('sec');
  byId('t-ara').oninput = listele;
  byId('t-geri').onclick = () => secilenler.size ? ac() : dialog.close();
  byId('teklif-kapat').onclick = () => dialog.close();
  byId('t-goster').onclick = () => { if (form.reportValidity()) ekran('onizle'); };
  byId('t-duzenle').onclick = () => ekran('duzenle');
  document.addEventListener('click', event => {
    const b = event.target.closest('[data-ekle]');
    if (b) sec(b.dataset.ekle);
  });
  function secimleriGoster() {
    const liste = byId('teklif-satir');
    liste.replaceChildren();
    for (const [key, secim] of secilenler) {
      const satir = eleman('div','');
      const bilgi = eleman('div','');
      const u = secim.urun;
      bilgi.append(eleman('strong', [u.ad.includes(u.ebat) ? '' : u.ebat, u.marka, u.ad].filter(Boolean).join(' · ')),
        eleman('small', 'Alış ' + tl(kurus(u.fiyat)) + ' · Stok ' + u.stok));
      satir.append(bilgi);
      const adet = document.createElement('input');
      adet.type = 'number';
      adet.inputMode = 'numeric';
      adet.min = 1;
      adet.max = u.stok;
      adet.required = true;
      adet.value = secim.adet;
      adet.setAttribute('aria-label','Adet · ' + u.ad);
      const sayac = eleman('div','');
      sayac.className = 't-adet';
      function degistir(fark) {
        const yeni = (Number(adet.value) || 0) + fark;
        adet.value = Math.min(+adet.max, Math.max(1, yeni));
        adet.dispatchEvent(new Event('input', {bubbles:true}));
      }
      const azalt = dugme('Adedi azalt','cizgi', () => degistir(-1));
      const artir = dugme('Adedi artır','arti', () => degistir(1));
      adet.oninput = () => {
        secim.adet = adet.value;
        azalt.disabled = +adet.value === 1;
        artir.disabled = +adet.value === +adet.max;
      };
      adet.oninput();
      sayac.append(azalt,adet,artir);
      satir.append(sayac);
      satir.append(dugme('Tekliften çıkar','cop', () => {
        secilenler.delete(key);
        butonlar();
        ac();
      }));
      liste.append(satir);
    }
    guncelle();
  }

  // Metin, baskı ve önizleme aynı satış kalemlerini kullanır.
  function guncelle() {
    durum.textContent = '';
    const metin = byId('t-metin');
    const gecerli = secilenler.size && form.checkValidity();
    dialog.querySelectorAll('.t-islemler button').forEach(b => { b.disabled = !gecerli; });
    const uyarilar = [];
    if (!alan.yuzde.valueAsNumber && !alan.sabit.valueAsNumber) uyarilar.push('Satış fiyatı alış fiyatına eşit.');
    if ([...secilenler.values()].some(s => s.urun.yedek)) {
      uyarilar.push('Yedek katalog ürünü var. Paylaşmadan önce fiyatı ve stoğu doğrulayın.');
    }
    byId('t-uyari').hidden = !gecerli || !uyarilar.length;
    byId('t-uyari').textContent = uyarilar.join(' ');
    metin.replaceChildren();
    musteriMetni = '';
    if (!gecerli) {
      metin.textContent = 'Stok sınırını ve fiyat alanlarını kontrol edin.';
      return;
    }
    const montaj = kurus(alan.montaj.value);
    const bitis = new Date(Date.now() + alan.saat.valueAsNumber * 3600000);
    const satirlar = [];
    function yaz(tur, yazi, hedef = metin) {
      hedef.append(eleman(tur,yazi));
      satirlar.push(yazi);
    }
    yaz('h4',alan.firma.value.trim() || 'Lastik fiyat teklifi');
    if (alan.telefon.value.trim()) yaz('small',alan.telefon.value.trim());
    const musteri = byId('teklif-musteri').value.trim();
    if (musteri) yaz('div','Sayın ' + musteri);
    let sira = 0;
    for (const {urun: u, adet} of secilenler.values()) {
      satirlar.push('');
      const grup = eleman('article','');
      metin.append(grup);
      if (secilenler.size > 1) yaz('b','Seçenek ' + (++sira),grup);
      const birim = Math.round(kurus(u.fiyat) * (10000 + kurus(alan.yuzde.value)) / 10000) + kurus(alan.sabit.value);
      const toplam = montaj + birim * adet;
      yaz('strong', etiket(u), grup);
      yaz('div', adet + ' adet × ' + tl(birim) + ' = ' + tl(birim * adet), grup);
      if (montaj) yaz('div','Montaj · ' + tl(montaj),grup);
      const fiyat = eleman('div','');
      fiyat.className = 't-toplam';
      fiyat.append(eleman('span','Toplam'),eleman('strong',tl(toplam)));
      grup.append(fiyat);
      satirlar.push('Toplam · ' + tl(toplam));
    }
    satirlar.push('');
    yaz('small','Geçerlilik sonu · ' + bitis.toLocaleString('tr-TR',{dateStyle:'short',timeStyle:'short'}));
    yaz('small','Stok teyidine tabidir.');
    musteriMetni = satirlar.join('\n');
  }
  form.addEventListener('input', guncelle);
  form.onsubmit = async event => {
    event.preventDefault();
    if (!form.querySelector('[type=submit]')) return;
    try {
      const yanit = await fetch(form.action, {method:'POST', body:new FormData(form)});
      const json = await yanit.json();
      durum.textContent = json.ok ? 'Ayarlar kaydedildi.' : json.hata;
    } catch { durum.textContent = 'Ayarlar kaydedilemedi. Oturumunuzu kontrol edin.'; }
  };
  const logo = byId('t-kagit').querySelector('img');
  byId('teklif-logo').onchange = event => {
    const file = event.target.files[0];
    if (logo.src) URL.revokeObjectURL(logo.src);
    logo.hidden = true;
    if (!file) return;
    if (!['image/png','image/jpeg'].includes(file.type) || file.size > 5000000) {
      durum.textContent = '5 MB altında bir JPEG veya PNG seçin.';
      return;
    }
    logo.onload = () => { logo.hidden = false; };
    logo.src = URL.createObjectURL(file);
  };
  byId('t-kopya').onclick = async () => {
    try {
      await navigator.clipboard.writeText(musteriMetni);
      durum.textContent = 'Teklif kopyalandı.';
    } catch {
      window.getSelection().selectAllChildren(byId('t-metin'));
      durum.textContent = 'Metin seçildi. Kopyala komutunu kullanın.';
    }
  };
  byId('t-paylas').onclick = () => window.open('https://wa.me/?text=' + encodeURIComponent(musteriMetni), '_blank', 'noopener,noreferrer');
  byId('t-pdf').onclick = async () => {
    // Yazdırma belgesinde sonuç tablosu, hesap ayarları ve alış bilgileri bulunmaz.
    byId('teklif-baski')?.remove();
    const frame = document.createElement('iframe');
    frame.id = 'teklif-baski';
    frame.title = 'Teklif baskısı';
    frame.style.cssText = 'position:fixed;width:1px;height:1px;left:-10px;border:0';
    document.body.append(frame);
    const doc = frame.contentDocument;
    doc.title = 'Lastik fiyat teklifi';
    const sayfa = byId('t-kagit').cloneNode(true);
    doc.head.append(eleman('style', [
      'body{margin:12mm;font:12pt/1.6 Arial;color:#172033;overflow-wrap:anywhere}',
      'img{max-width:160px;max-height:70px} h4{font-size:20pt;margin:0} small,strong{display:block}',
      'article{break-inside:avoid;border-top:1px solid #ccd6e4;margin:18px 0;padding-top:14px}',
      '.t-toplam{display:flex;justify-content:space-between;font-size:15pt;margin-top:12px}'
    ].join('')));
    doc.body.append(sayfa);
    if (!logo.hidden) await sayfa.querySelector('img').decode().catch(() => {});
    frame.contentWindow.print();
  };
})();
