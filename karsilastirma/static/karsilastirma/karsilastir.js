(() => {
  const byId = id => document.getElementById(id);
  const dialog = byId('comparison');
  const tray = byId('compare-tray');
  const open = byId('compare-open');
  const items = JSON.parse(byId('teklif-urunleri').textContent);
  const rows = new Map(Array.from(document.querySelectorAll('.data-row'), row => [row.dataset.no, row]));
  const picks = Array.from(document.querySelectorAll('[data-pick]'));
  const selections = new Map();
  let selected;
  function changeAxis() {
    const axis = document.querySelector('.ebat-sekmeleri [aria-selected=true]')?.id || 'single';
    if (!selections.has(axis)) selections.set(axis, new Set());
    selected = selections.get(axis);
    refresh();
  }
  document.addEventListener('offer-axis-changed', changeAxis);
  const limit = 3;
  function refresh() {
    const n = selected.size;
    tray.hidden = !n;
    open.disabled = n < 2;
    byId('selection-info').textContent = n === 1 ? 'Bir ürün daha seçin' : n + ' / ' + limit + ' ürün seçildi';
    for (const input of picks) {
      const on = selected.has(input.dataset.pick);
      input.checked = on;
      input.disabled = !on && n >= limit;
      input.closest('tr, .m-card').classList.toggle('picked', on);
    }
  }
  for (const input of picks) {
    input.onchange = () => {
      const id = input.dataset.pick;
      if (!input.checked) selected.delete(id);
      else if (selected.size < limit) selected.add(id);
      refresh();
    };
  }
  byId('selection-clear').onclick = () => { selected.clear(); refresh(); };
  changeAxis();
  open.onclick = () => {
    const grid = byId('compare-grid');
    grid.replaceChildren();
    const ids = [...selected];
    const qty = Number(byId('adet-filter').value || 1);
    function line(name, render) {
      const row = grid.insertRow();
      const label = document.createElement('th');
      label.scope = 'row';
      label.textContent = name;
      row.append(label);
      for (const id of ids) {
        const cell = row.insertCell();
        const value = render(items[id], rows.get(id), cell);
        if (value != null) cell.textContent = value;
      }
    }
    line('Ürün', u => u.marka + ' · ' + u.ad);
    line('Ebat', u => u.ebat);
    line('Toptancı', (_, row) => row.dataset.toptanci);
    line('Mevsim', u => u.mevsim || '—');
    line('DOT', u => u.dot && u.dot !== '0' ? u.dot : '—');
    line('Stok', u => u.stok + ' adet');
    line('Birim fiyat', u => batchPrice(u.fiyat, 1));
    if (qty > 1) line(qty + ' adet', u => u.stok >= qty ? batchPrice(u.fiyat, qty) : 'Stok yetersiz');
    line('Güncelleme', (_, row) => row.querySelector('.veri-zamani')?.textContent.trim() || '—');
    line('İşlem', (u, row, cell) => {
      const action = row.querySelector('[data-ekle]');
      if (!action || u.stok < qty) return 'Stok yetersiz';
      const button = document.createElement('button');
      button.textContent = action.textContent.trim();
      button.onclick = () => { dialog.close(); action.click(); };
      cell.append(button);
    });
    dialog.showModal();
    grid.parentElement.scrollLeft = 0;
  };
})();
