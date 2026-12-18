'use strict';
// Camera map: Leaflet + Leaflet.markercluster, OpenStreetMap tiles. Shared by the app (web/) and the hosted page (map-site/).
// cams: [[lat, lon, operator, brand, direction], ...] (alpr_mi.json). No API keys.
const CamMap = (() => {
  const BRANDS = [
    ['flock', 'Flock Safety', '#ff4d4f', b => /flock/i.test(b)],
    ['motorola', 'Motorola / Vigilant', '#ffa940', b => /motorola|vigilant/i.test(b)],
    ['genetec', 'Genetec', '#b37feb', b => /genetec/i.test(b)],
    ['avigilon', 'Avigilon', '#40a9ff', b => /avigilon/i.test(b)],
    ['axis', 'Axis', '#36cfc9', b => /\baxis\b/i.test(b)],
    ['other', 'Other brands', '#fadb14', b => !!b],
    ['unknown', 'Unknown brand', '#8c8c8c', () => true]];
  const NOTE = 'Camera data is crowdsourced (OpenStreetMap) and may be incomplete.';
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const brandOf = c => { const b = c[3] || ''; for (let i = 0; i < BRANDS.length; i++) if (BRANDS[i][3](b)) return i; return BRANDS.length - 1; };
  const CARD = {N: 0, NNE: 22.5, NE: 45, ENE: 67.5, E: 90, ESE: 112.5, SE: 135, SSE: 157.5, S: 180, SSW: 202.5, SW: 225, WSW: 247.5, W: 270, WNW: 292.5, NW: 315, NNW: 337.5};
  /** OSM camera:direction / direction -> list of compass degrees ("250", "NE", "90;270", "45-90" all work) */
  function dirs(s) {
    if (s == null || s === '') return [];
    return String(s).split(/[;,]/).map(x => x.trim().toUpperCase()).map(x => {
      if (/^-?\d+(\.\d+)?$/.test(x)) return ((+x % 360) + 360) % 360;
      if (x in CARD) return CARD[x];
      const m = x.match(/^(\d+)\s*-\s*(\d+)$/); if (m) { let a = +m[1], b = +m[2]; if (b < a) b += 360; return ((a + b) / 2) % 360; }
      return null;
    }).filter(v => v != null).slice(0, 4);
  }
  const compass = d => ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'][Math.round(d / 45) % 8];
  function svg(color, ds, big) {
    const s = big ? 36 : 28, c = s / 2, R = c - 1; let p = '';
    for (const d of ds) {
      const a1 = (d - 28) * Math.PI / 180, a2 = (d + 28) * Math.PI / 180;
      p += '<path d="M' + c + ' ' + c + ' L' + (c + R * Math.sin(a1)).toFixed(1) + ' ' + (c - R * Math.cos(a1)).toFixed(1) + ' A' + R + ' ' + R + ' 0 0 1 ' + (c + R * Math.sin(a2)).toFixed(1) + ' ' + (c - R * Math.cos(a2)).toFixed(1) + ' Z" fill="' + color + '" fill-opacity=".38" stroke="' + color + '" stroke-opacity=".7" stroke-width="1"/>';
    }
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + s + '" height="' + s + '" viewBox="0 0 ' + s + ' ' + s + '">' + p + '<circle cx="' + c + '" cy="' + c + '" r="' + (big ? 7 : 5) + '" fill="' + color + '" stroke="' + (big ? '#111' : '#fff') + '" stroke-width="' + (big ? 3 : 1.5) + '"/></svg>';
  }
  const ICONS = new Map();
  function icon(bi, ds, big) {
    const k = bi + '|' + ds.join(',') + '|' + (big ? 1 : 0); let ic = ICONS.get(k);
    if (!ic) { const s = big ? 36 : 28; ic = L.divIcon({className: 'cm-pin', html: svg(BRANDS[bi][2], ds, big), iconSize: [s, s], iconAnchor: [s / 2, s / 2], popupAnchor: [0, -s / 3]}); ICONS.set(k, ic); }
    return ic;
  }
  function popupHtml(c, tag) {
    const ds = dirs(c[4]), gm = 'https://www.google.com/maps/search/?api=1&query=' + c[0] + ',' + c[1];
    return '<div class="cm-pop"><b>' + esc(c[3] || 'Unknown brand') + '</b>' + (c[2] ? '<br>' + esc(c[2]) : '') +
      '<br>' + (ds.length ? 'Facing ' + ds.map(d => compass(d) + ' (' + Math.round(d) + '°)').join(', ') : 'Direction unknown') +
      (tag ? '<br><i>' + esc(tag) + '</i>' : '') + '<br><a href="' + gm + '" target="_blank" rel="noopener" data-ext="1">Open in Google Maps</a></div>';
  }
  /** o: {cams, center:[lat,lon], zoom, openLink(url), routes:[{coords:[[lon,lat]...], color, label, dash}], highlight:{idx:tag}, title} */
  function mount(el, o) {
    const map = L.map(el, {zoomControl: true, attributionControl: true}).setView(o.center || [41.9164, -83.3977], o.zoom || 11);
    L.tileLayer(o.tileUrl || 'https://tile.openstreetmap.org/{z}/{x}/{y}.png', {maxZoom: 19, referrerPolicy: 'strict-origin-when-cross-origin',
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener" data-ext="1">OpenStreetMap</a> contributors · cameras: <a href="https://deflock.me" target="_blank" rel="noopener" data-ext="1">OSM / DeFlock</a>'}).addTo(map);
    const counts = BRANDS.map(() => 0), hl = o.highlight || {};
    const cluster = L.markerClusterGroup({chunkedLoading: true, maxClusterRadius: 55, disableClusteringAtZoom: 16, showCoverageOnHover: false, spiderfyOnMaxZoom: true,
      iconCreateFunction: cl => { const ms = cl.getAllChildMarkers(), n = ms.length, bc = BRANDS.map(() => 0); ms.forEach(m => bc[m.options.bi]++); const top = bc.indexOf(Math.max(...bc));
        const s = n < 10 ? 30 : n < 100 ? 36 : n < 1000 ? 42 : 48;
        return L.divIcon({className: 'cm-cl', html: '<div style="width:' + s + 'px;height:' + s + 'px;line-height:' + s + 'px;background:' + BRANDS[top][2] + '">' + n + '</div>', iconSize: [s, s]}); }});
    const hiLayer = L.layerGroup(), ms = [];
    (o.cams || []).forEach((c, i) => {
      const bi = brandOf(c); counts[bi]++; const ds = dirs(c[4]), tag = hl[i];
      const m = L.marker([c[0], c[1]], {icon: icon(bi, ds, !!tag), bi, ci: i, keyboard: false, zIndexOffset: tag ? 1000 : 0}).bindPopup(() => popupHtml(c, tag));
      if (tag) hiLayer.addLayer(m); else ms.push(m);
    });
    cluster.addLayers(ms); map.addLayer(cluster); hiLayer.addTo(map);
    const lines = [];
    for (const r of (o.routes || [])) { const pl = L.polyline(r.coords.map(p => [p[1], p[0]]), {color: r.color, weight: r.weight || 5, opacity: .85, dashArray: r.dash || null}).addTo(map); lines.push(pl); }
    if (lines.length) map.getContainer().classList.add('cm-route');   // route view: other cameras fade back
    if (lines.length) map.fitBounds(L.featureGroup(lines).getBounds(), {padding: [20, 20]});
    const lg = L.control({position: 'bottomleft'});
    lg.onAdd = () => {
      const d = L.DomUtil.create('div', 'cm-legend');
      d.innerHTML = '<div class="cm-lt" data-t="1"><b>' + esc(o.title || '📷 Plate readers') + ' · ' + (o.cams || []).length.toLocaleString() + '</b> <span class="cm-tg">▾</span></div><div class="cm-lb">' +
        BRANDS.map((b, i) => counts[i] ? '<div><i style="background:' + b[2] + '"></i>' + esc(b[1]) + ' · ' + counts[i].toLocaleString() + '</div>' : '').join('') +
        (o.routes || []).map(r => '<div><i class="ln" style="background:' + r.color + '"></i>' + esc(r.label) + '</div>').join('') +
        '<div class="cm-note">' + NOTE + '</div></div>';
      if (o.legendMin) d.classList.add('min');
      L.DomEvent.disableClickPropagation(d); L.DomEvent.disableScrollPropagation(d);
      d.querySelector('[data-t]').onclick = () => { d.classList.toggle('min'); };
      return d;
    };
    lg.addTo(map);
    if (o.openLink) map.getContainer().addEventListener('click', ev => { const a = ev.target.closest && ev.target.closest('a[data-ext]'); if (a) { ev.preventDefault(); o.openLink(a.href); } });
    const api = {map, cluster, hiLayer, counts, brands: BRANDS.map(b => b[1]), total: (o.cams || []).length, lines};
    CamMap.last = api; return api;
  }
  return {mount, dirs, brandOf, BRANDS, NOTE, last: null};
})();
