/* tv.js - widget gratis TradingView: Gold (COMEX:GC1!) & Bitcoin (CRYPTO:BTCUSD)
 * Disisipkan sebagai kartu baru tepat di bawah grafik bot. Ganti simbol di SYMBOLS bila perlu. */
(function () {
  'use strict';
  const SYMBOLS = [
    { title: 'Gold futures (COMEX:GC1!)', symbol: 'COMEX:GC1!' },
    { title: 'Bitcoin (CRYPTO:BTCUSD)', symbol: 'CRYPTO:BTCUSD' }
  ];
  const card = document.createElement('div');
  card.className = 'card';
  card.innerHTML = '<h2>Pasar TradingView <span class="mut" style="text-transform:none;font-weight:400">' +
    '(Gold: data tertunda ~10 menit dari CME · BTC: realtime)</span></h2><div class="two" id="tvgrid"></div>';
  const anchor = $('chart').closest('.card');
  anchor.insertAdjacentElement('afterend', card);

  SYMBOLS.forEach(s => {
    const box = document.createElement('div');
    box.innerHTML = '<div class="mut" style="margin-bottom:6px">' + s.title + '</div>' +
      '<div class="tradingview-widget-container" style="height:480px;width:100%"></div>';
    $('tvgrid').appendChild(box);
    const holder = box.querySelector('.tradingview-widget-container');
    const inner = document.createElement('div');
    inner.className = 'tradingview-widget-container__widget';
    inner.style.cssText = 'height:100%;width:100%';
    holder.appendChild(inner);
    const sc = document.createElement('script');
    sc.src = 'https://s3.tradingview.com/external-embedding/embed-widget-advanced-chart.js';
    sc.async = true;
    sc.text = JSON.stringify({
      autosize: true, symbol: s.symbol, interval: '60', timezone: 'Asia/Jakarta',
      theme: 'dark', style: '1', locale: 'id', backgroundColor: '#121821',
      gridColor: '#1a2230', allow_symbol_change: false, hide_side_toolbar: false,
      calendar: false, support_host: 'https://www.tradingview.com',
      studies: ['MAExp@tv-basicstudies', 'RSI@tv-basicstudies']
    });
    holder.appendChild(sc);
  });
})();
