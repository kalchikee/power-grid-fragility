/* ═══════════════════════════════════════════════
   Power Grid Fragility — app.js
   Blackout Vulnerability Index Dashboard
═══════════════════════════════════════════════ */

'use strict';

// MapLibre GL JS — no token needed (open-source, free CARTO tiles)

// ── State ─────────────────────────────────────────────────────────────────────
let bviData    = null;   // GeoJSON FeatureCollection
let top100     = null;   // Array of top 100 records
let saidiTrends= {};     // { fips: [[year, saidi], ...] }
let txPlants   = null;   // GeoJSON FeatureCollection
let mainMap    = null;
let texasMap   = null;
let sparkChart = null;
let activeLayer= 'bvi';

// State abbrev map (FIPS → abbrev)
const STATE_ABBR = {
  "01":"AL","02":"AK","04":"AZ","05":"AR","06":"CA","08":"CO","09":"CT",
  "10":"DE","11":"DC","12":"FL","13":"GA","15":"HI","16":"ID","17":"IL",
  "18":"IN","19":"IA","20":"KS","21":"KY","22":"LA","23":"ME","24":"MD",
  "25":"MA","26":"MI","27":"MN","28":"MS","29":"MO","30":"MT","31":"NE",
  "32":"NV","33":"NH","34":"NJ","35":"NM","36":"NY","37":"NC","38":"ND",
  "39":"OH","40":"OK","41":"OR","42":"PA","44":"RI","45":"SC","46":"SD",
  "47":"TN","48":"TX","49":"UT","50":"VT","51":"VA","53":"WA","54":"WV",
  "55":"WI","56":"WY"
};

const STATE_NAMES = {
  "01":"Alabama","02":"Alaska","04":"Arizona","05":"Arkansas","06":"California",
  "08":"Colorado","09":"Connecticut","10":"Delaware","11":"DC","12":"Florida",
  "13":"Georgia","15":"Hawaii","16":"Idaho","17":"Illinois","18":"Indiana",
  "19":"Iowa","20":"Kansas","21":"Kentucky","22":"Louisiana","23":"Maine",
  "24":"Maryland","25":"Massachusetts","26":"Michigan","27":"Minnesota",
  "28":"Mississippi","29":"Missouri","30":"Montana","31":"Nebraska","32":"Nevada",
  "33":"New Hampshire","34":"New Jersey","35":"New Mexico","36":"New York",
  "37":"North Carolina","38":"North Dakota","39":"Ohio","40":"Oklahoma",
  "41":"Oregon","42":"Pennsylvania","44":"Rhode Island","45":"South Carolina",
  "46":"South Dakota","47":"Tennessee","48":"Texas","49":"Utah","50":"Vermont",
  "51":"Virginia","53":"Washington","54":"West Virginia","55":"Wisconsin","56":"Wyoming"
};

// ── Colour scales ─────────────────────────────────────────────────────────────
const BVI_STOPS = [
  [0,  '#ffffb2'],
  [25, '#fecc5c'],
  [45, '#fd8d3c'],
  [60, '#f03b20'],
  [75, '#bd0026'],
  [90, '#67000d'],
];

function bviColor(val) {
  if (val == null || isNaN(val)) return '#333';
  for (let i = BVI_STOPS.length - 1; i >= 0; i--) {
    if (val >= BVI_STOPS[i][0]) return BVI_STOPS[i][1];
  }
  return BVI_STOPS[0][1];
}

const LAYER_PROP = {
  bvi:     'bvi',
  grid:    'grid_score',
  hazard:  'hazard_score',
  elderly: 'elderly_pct',
  poverty: 'poverty_pct',
};

// ── Helpers ───────────────────────────────────────────────────────────────────
function fmt1(v) { return (v == null || isNaN(v)) ? '–' : Number(v).toFixed(1); }
function fmtInt(v) { return (v == null || isNaN(v)) ? '–' : Math.round(v).toLocaleString(); }

function tierClass(tier) {
  return `tier-${tier}`;
}

function countySuffix(name, statefp) {
  // Append state abbreviation
  const abbr = STATE_ABBR[statefp] || '';
  return abbr ? `${name}, ${abbr}` : name;
}

// ── Show loading overlay ──────────────────────────────────────────────────────
const loadingEl = document.createElement('div');
loadingEl.id = 'loading';
loadingEl.innerHTML = '<div class="spinner"></div><div>Loading BVI data…</div>';
document.body.appendChild(loadingEl);

// ── Load all data then init ───────────────────────────────────────────────────
async function loadData() {
  const [bviResp, top100Resp, trendsResp, plantsResp] = await Promise.all([
    fetch('data/counties_bvi.geojson'),
    fetch('data/top100_vulnerable.json'),
    fetch('data/saidi_trends.json'),
    fetch('data/power_plants_texas.geojson'),
  ]);
  bviData     = await bviResp.json();
  top100      = await top100Resp.json();
  saidiTrends = await trendsResp.json();
  txPlants    = await plantsResp.json();
}

// ── Init maps ─────────────────────────────────────────────────────────────────
function initMainMap() {
  mainMap = new maplibregl.Map({
    container: 'map',
    style: 'https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json',
    center: [-96, 38],
    zoom: 3.8,
    minZoom: 2,
  });

  mainMap.addControl(new maplibregl.NavigationControl(), 'top-right');

  mainMap.on('load', () => {
    mainMap.addSource('counties', {
      type: 'geojson',
      data: bviData,
      generateId: true,
    });

    mainMap.addLayer({
      id: 'county-fill',
      type: 'fill',
      source: 'counties',
      paint: buildFillPaint('bvi'),
    });

    mainMap.addLayer({
      id: 'county-border',
      type: 'line',
      source: 'counties',
      paint: {
        'line-color': '#30363d',
        'line-width': ['interpolate', ['linear'], ['zoom'], 3, 0.2, 8, 1],
      },
    });

    mainMap.addLayer({
      id: 'county-hover',
      type: 'line',
      source: 'counties',
      paint: {
        'line-color': '#ffffff',
        'line-width': 2.5,
      },
      filter: ['==', ['id'], -1],
    });

    // Hover tooltip
    const tooltip = document.getElementById('map-tooltip');
    let hoverId = null;

    mainMap.on('mousemove', 'county-fill', (e) => {
      const f = e.features[0];
      if (!f) return;
      const p = f.properties;
      const name = countySuffix(p.county_name || p.NAME || '', p.STATEFP || '');
      const bvi  = parseFloat(p.bvi);
      const tier = p.bvi_tier || '';

      tooltip.classList.remove('hidden');
      tooltip.style.left = (e.originalEvent.clientX + 14) + 'px';
      tooltip.style.top  = (e.originalEvent.clientY - 10) + 'px';
      tooltip.innerHTML  = `
        <div class="tooltip-name">${name}</div>
        <div class="tooltip-bvi">${isNaN(bvi) ? '–' : bvi.toFixed(1)}</div>
        <div class="tooltip-tier">${tier}</div>`;

      if (hoverId !== f.id) {
        if (hoverId !== null) mainMap.setFeatureState({source:'counties', id: hoverId}, {hover: false});
        hoverId = f.id;
        mainMap.setFeatureState({source:'counties', id: hoverId}, {hover: true});
        mainMap.setFilter('county-hover', ['==', ['id'], hoverId]);
      }
      mainMap.getCanvas().style.cursor = 'pointer';
    });

    mainMap.on('mouseleave', 'county-fill', () => {
      tooltip.classList.add('hidden');
      if (hoverId !== null) {
        mainMap.setFeatureState({source:'counties', id: hoverId}, {hover: false});
        mainMap.setFilter('county-hover', ['==', ['id'], -1]);
        hoverId = null;
      }
      mainMap.getCanvas().style.cursor = '';
    });

    mainMap.on('click', 'county-fill', (e) => {
      const p = e.features[0].properties;
      showCountyCard(p);
    });

    updateSummaryStats();
  });
}

function buildFillPaint(layer) {
  const prop = LAYER_PROP[layer] || 'bvi';
  if (layer === 'elderly') {
    return {
      'fill-color': [
        'interpolate', ['linear'], ['coalesce', ['get', prop], -1],
        -1, '#333',
        8,  '#ffffcc',
        14, '#c7e9b4',
        18, '#7fcdbb',
        22, '#41b6c4',
        28, '#2c7fb8',
        35, '#253494',
      ],
      'fill-opacity': 0.82,
    };
  }
  if (layer === 'poverty') {
    return {
      'fill-color': [
        'interpolate', ['linear'], ['coalesce', ['get', prop], -1],
        -1, '#333',
        5,  '#ffffcc',
        12, '#c7e9b4',
        18, '#7fcdbb',
        25, '#41b6c4',
        35, '#2c7fb8',
        50, '#253494',
      ],
      'fill-opacity': 0.82,
    };
  }
  // default 0-100 scale
  return {
    'fill-color': [
      'interpolate', ['linear'], ['coalesce', ['get', prop], -1],
      -1, '#333',
      0,  '#ffffb2',
      25, '#fecc5c',
      45, '#fd8d3c',
      60, '#f03b20',
      75, '#bd0026',
      90, '#67000d',
    ],
    'fill-opacity': 0.82,
  };
}

// ── Texas map ─────────────────────────────────────────────────────────────────
function initTexasMap() {
  texasMap = new maplibregl.Map({
    container: 'map-texas',
    style: 'https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json',
    center: [-99.5, 31.5],
    zoom: 5.2,
    minZoom: 4,
    maxBounds: [[-112, 24], [-87, 40]],
  });

  texasMap.addControl(new maplibregl.NavigationControl(), 'top-right');

  texasMap.on('load', () => {
    // Texas counties BVI
    const txData = {
      type: 'FeatureCollection',
      features: bviData.features.filter(f => f.properties.STATEFP === '48'),
    };

    texasMap.addSource('tx-counties', { type: 'geojson', data: txData, generateId: true });
    texasMap.addLayer({
      id: 'tx-county-fill',
      type: 'fill',
      source: 'tx-counties',
      paint: buildFillPaint('bvi'),
    });
    texasMap.addLayer({
      id: 'tx-county-border',
      type: 'line',
      source: 'tx-counties',
      paint: { 'line-color': '#30363d', 'line-width': 0.8 },
    });

    // Texas power plants
    texasMap.addSource('tx-plants', { type: 'geojson', data: txPlants });
    texasMap.addLayer({
      id: 'tx-plants',
      type: 'circle',
      source: 'tx-plants',
      paint: {
        'circle-radius': 5,
        'circle-color': '#f0883e',
        'circle-stroke-color': '#000',
        'circle-stroke-width': 1,
        'circle-opacity': 0.85,
      },
    });

    buildPlantLegend();
    bindTexasToggles();
    bindTexasHover();
  });
}

function buildPlantLegend() {
  const container = document.getElementById('plant-legend');
  container.innerHTML = `
    <div class="plant-legend-row"><span class="plant-dot" style="background:#f0883e"></span>Power Plant</div>`;
}

function bindTexasToggles() {
  document.getElementById('tog-bvi').addEventListener('change', e => {
    texasMap.setLayoutProperty('tx-county-fill', 'visibility', e.target.checked ? 'visible' : 'none');
  });
  document.getElementById('tog-plants').addEventListener('change', e => {
    texasMap.setLayoutProperty('tx-plants', 'visibility', e.target.checked ? 'visible' : 'none');
  });
}

function bindTexasHover() {
  const tooltip = document.getElementById('map-tooltip');
  texasMap.on('mousemove', 'tx-county-fill', e => {
    const p = e.features[0].properties;
    const name = (p.county_name || '') + ', TX';
    tooltip.classList.remove('hidden');
    tooltip.style.left = (e.originalEvent.clientX + 14) + 'px';
    tooltip.style.top  = (e.originalEvent.clientY - 10) + 'px';
    tooltip.innerHTML  = `<div class="tooltip-name">${name}</div>
      <div class="tooltip-bvi">${fmt1(p.bvi)}</div>
      <div class="tooltip-tier">${p.bvi_tier || ''}</div>`;
    texasMap.getCanvas().style.cursor = 'pointer';
  });
  texasMap.on('mouseleave', 'tx-county-fill', () => {
    tooltip.classList.add('hidden');
    texasMap.getCanvas().style.cursor = '';
  });
  texasMap.on('mousemove', 'tx-plants', e => {
    const p = e.features[0].properties;
    tooltip.classList.remove('hidden');
    tooltip.style.left = (e.originalEvent.clientX + 14) + 'px';
    tooltip.style.top  = (e.originalEvent.clientY - 10) + 'px';
    tooltip.innerHTML  = `<div class="tooltip-name">${p.plant_name || 'Power Plant'}</div>
      <div class="tooltip-tier">${p.fuel_type || ''}</div>`;
    texasMap.getCanvas().style.cursor = 'pointer';
  });
  texasMap.on('mouseleave', 'tx-plants', () => {
    tooltip.classList.add('hidden');
    texasMap.getCanvas().style.cursor = '';
  });
}

// ── County card ───────────────────────────────────────────────────────────────
function showCountyCard(p) {
  const card = document.getElementById('county-card');
  card.classList.remove('hidden');

  const name = countySuffix(p.county_name || p.NAME || '', p.STATEFP || '');
  document.getElementById('card-name').textContent = name;

  const tier = p.bvi_tier || 'Low';
  const badge = document.getElementById('card-tier');
  badge.textContent = tier;
  badge.className = `tier-badge ${tierClass(tier)}`;

  document.getElementById('card-bvi').textContent  = fmt1(p.bvi);
  document.getElementById('card-rank').textContent = p.bvi_rank ? `Rank #${fmtInt(p.bvi_rank)} of 3,144` : '';

  const setBar = (id, valId, val, max) => {
    const pct = Math.min(100, Math.max(0, (val / max) * 100));
    document.getElementById(id).style.width = pct + '%';
    document.getElementById(valId).textContent = fmt1(val);
  };

  setBar('bar-grid',    'val-grid',    parseFloat(p.grid_score),     100);
  setBar('bar-hazard',  'val-hazard',  parseFloat(p.hazard_score),   100);
  setBar('bar-fema',    'val-fema',    parseFloat(p.fema_risk_score),100);
  setBar('bar-elderly', 'val-elderly', parseFloat(p.elderly_score),  100);
  setBar('bar-poverty', 'val-poverty', parseFloat(p.poverty_score),  100);

  document.getElementById('stat-saidi').textContent   = p.saidi_avg && !isNaN(p.saidi_avg) ? fmt1(p.saidi_avg) + ' min' : '–';
  document.getElementById('stat-elderly').textContent = p.elderly_pct && !isNaN(p.elderly_pct) ? fmt1(p.elderly_pct) + '%' : '–';
  document.getElementById('stat-poverty').textContent = p.poverty_pct && !isNaN(p.poverty_pct) ? fmt1(p.poverty_pct) + '%' : '–';

  // SAIDI sparkline
  const fips = p.GEOID;
  const trends = saidiTrends[fips];
  drawSparkline(trends);

  // Fly to county
  if (mainMap) {
    const feature = bviData.features.find(f => f.properties.GEOID === fips);
    if (feature && feature.geometry) {
      const coords = getAllCoords(feature.geometry);
      if (coords.length) {
        const lons = coords.map(c => c[0]);
        const lats = coords.map(c => c[1]);
        mainMap.fitBounds([
          [Math.min(...lons), Math.min(...lats)],
          [Math.max(...lons), Math.max(...lats)],
        ], { padding: 40, maxZoom: 9, duration: 800 });
      }
    }
  }
}

function getAllCoords(geom) {
  if (!geom) return [];
  if (geom.type === 'Point') return [geom.coordinates];
  if (geom.type === 'MultiPoint' || geom.type === 'LineString') return geom.coordinates;
  if (geom.type === 'MultiLineString' || geom.type === 'Polygon') return geom.coordinates.flat();
  if (geom.type === 'MultiPolygon') return geom.coordinates.flat(2);
  return [];
}

function drawSparkline(trends) {
  const canvas = document.getElementById('saidi-sparkline');
  if (sparkChart) { sparkChart.destroy(); sparkChart = null; }
  if (!trends || !trends.length) {
    canvas.style.display = 'none';
    return;
  }
  canvas.style.display = 'block';
  const labels = trends.map(r => r[0]);
  const values = trends.map(r => r[1]);
  sparkChart = new Chart(canvas, {
    type: 'line',
    data: {
      labels,
      datasets: [{
        data: values,
        borderColor: '#58a6ff',
        backgroundColor: 'rgba(88,166,255,0.1)',
        borderWidth: 2,
        pointRadius: 3,
        pointBackgroundColor: '#58a6ff',
        fill: true,
        tension: 0.3,
      }]
    },
    options: {
      plugins: { legend: { display: false }, tooltip: {
        callbacks: { label: ctx => `SAIDI: ${ctx.parsed.y.toFixed(1)} min/yr` }
      }},
      scales: {
        x: { ticks: { color: '#8b949e', font: { size: 10 } }, grid: { color: '#21262d' } },
        y: { ticks: { color: '#8b949e', font: { size: 10 } }, grid: { color: '#21262d' } },
      },
    },
  });
}

// ── Summary stats ─────────────────────────────────────────────────────────────
function updateSummaryStats() {
  const counts = { Critical: 0, High: 0, Moderate: 0, Low: 0 };
  bviData.features.forEach(f => {
    const t = f.properties.bvi_tier;
    if (t in counts) counts[t]++;
  });
  document.getElementById('ss-critical').textContent = counts.Critical;
  document.getElementById('ss-high').textContent     = counts.High;
  document.getElementById('ss-moderate').textContent = counts.Moderate;
  document.getElementById('ss-low').textContent      = counts.Low;
}

// ── Search ────────────────────────────────────────────────────────────────────
function initSearch() {
  const searchItems = bviData.features.map(f => ({
    name: f.properties.county_name || f.properties.NAME || '',
    state: STATE_ABBR[f.properties.STATEFP] || '',
    state_name: STATE_NAMES[f.properties.STATEFP] || '',
    fips: f.properties.GEOID,
    props: f.properties,
  }));

  const fuse = new Fuse(searchItems, {
    keys: ['name', 'state', 'state_name'],
    threshold: 0.3,
    minMatchCharLength: 2,
  });

  const input = document.getElementById('county-search');
  const dropdown = document.getElementById('search-results');

  input.addEventListener('input', () => {
    const q = input.value.trim();
    if (q.length < 2) { dropdown.classList.remove('visible'); return; }
    const results = fuse.search(q, { limit: 8 });
    if (!results.length) { dropdown.classList.remove('visible'); return; }
    dropdown.innerHTML = results.map(r => {
      const item = r.item;
      return `<div class="search-result" data-fips="${item.fips}">
        ${item.name}<span class="res-state">${item.state}</span>
      </div>`;
    }).join('');
    dropdown.classList.add('visible');

    dropdown.querySelectorAll('.search-result').forEach(el => {
      el.addEventListener('click', () => {
        const fips = el.dataset.fips;
        const feature = bviData.features.find(f => f.properties.GEOID === fips);
        if (feature) {
          showCountyCard(feature.properties);
          dropdown.classList.remove('visible');
          input.value = '';
        }
      });
    });
  });

  document.addEventListener('click', e => {
    if (!e.target.closest('.search-wrap')) dropdown.classList.remove('visible');
  });
}

// ── Layer switcher ────────────────────────────────────────────────────────────
function initLayerBtns() {
  document.querySelectorAll('.layer-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('.layer-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      activeLayer = btn.dataset.layer;
      if (mainMap && mainMap.getLayer('county-fill')) {
        const paint = buildFillPaint(activeLayer);
        Object.entries(paint).forEach(([key, val]) => {
          mainMap.setPaintProperty('county-fill', key, val);
        });
      }
    });
  });
}

// ── Rankings table ────────────────────────────────────────────────────────────
function initRankings() {
  const tbody = document.getElementById('rankings-body');
  const stateSelect = document.getElementById('rank-state');

  // Populate state filter
  const states = [...new Set(top100.map(d => d.state))].sort();
  states.forEach(s => {
    const opt = document.createElement('option');
    opt.value = s;
    opt.textContent = s;
    stateSelect.appendChild(opt);
  });

  let sortCol = 'rank', sortAsc = true;

  function renderTable(data) {
    tbody.innerHTML = data.map(d => `
      <tr data-fips="${d.fips}">
        <td class="rank-num">${d.rank}</td>
        <td>${d.county}</td>
        <td>${d.state}</td>
        <td class="bvi-score">${d.bvi.toFixed(1)}</td>
        <td><span class="tier-badge ${tierClass(d.bvi_tier)}">${d.bvi_tier}</span></td>
        <td>${fmt1(d.grid_score)}</td>
        <td>${fmt1(d.hazard_score)}</td>
        <td>${fmt1(d.elderly_pct)}%</td>
        <td>${fmt1(d.poverty_pct)}%</td>
        <td>${fmt1(d.saidi_avg)}</td>
      </tr>`).join('');

    tbody.querySelectorAll('tr').forEach(row => {
      row.addEventListener('click', () => {
        const fips = row.dataset.fips;
        const feature = bviData.features.find(f => f.properties.GEOID === fips);
        if (feature) {
          // Switch to map view and show card
          switchView('map');
          setTimeout(() => showCountyCard(feature.properties), 300);
        }
      });
    });
  }

  function filter() {
    const q = document.getElementById('rank-filter').value.toLowerCase();
    const s = stateSelect.value;
    const t = document.getElementById('rank-tier').value;
    let data = top100.filter(d => {
      if (q && !d.county.toLowerCase().includes(q) && !d.state.toLowerCase().includes(q)) return false;
      if (s && d.state !== s) return false;
      if (t && d.bvi_tier !== t) return false;
      return true;
    });
    // Sort
    data.sort((a, b) => {
      let va = a[sortCol], vb = b[sortCol];
      if (typeof va === 'string') va = va.toLowerCase();
      if (typeof vb === 'string') vb = vb.toLowerCase();
      return sortAsc ? (va > vb ? 1 : -1) : (va < vb ? 1 : -1);
    });
    renderTable(data);
  }

  document.getElementById('rank-filter').addEventListener('input', filter);
  stateSelect.addEventListener('change', filter);
  document.getElementById('rank-tier').addEventListener('change', filter);

  // Column sort
  document.querySelectorAll('#rankings-table th').forEach((th, i) => {
    const cols = ['rank','county','state','bvi','bvi_tier','grid_score','hazard_score','elderly_pct','poverty_pct','saidi_avg'];
    th.addEventListener('click', () => {
      const col = cols[i];
      if (sortCol === col) sortAsc = !sortAsc;
      else { sortCol = col; sortAsc = col === 'rank'; }
      filter();
    });
  });

  renderTable(top100);
}

// ── View switching ────────────────────────────────────────────────────────────
function switchView(name) {
  document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
  document.getElementById(`view-${name}`).classList.add('active');
  document.querySelectorAll('.nav-btn').forEach(b => {
    b.classList.toggle('active', b.dataset.view === name);
  });

  // Init Texas map lazily
  if (name === 'texas' && !texasMap) {
    initTexasMap();
  }
  // Resize maps
  if (name === 'map' && mainMap) setTimeout(() => mainMap.resize(), 50);
  if (name === 'texas' && texasMap) setTimeout(() => texasMap.resize(), 50);
}

document.querySelectorAll('.nav-btn').forEach(btn => {
  btn.addEventListener('click', () => switchView(btn.dataset.view));
});

// ── Boot ──────────────────────────────────────────────────────────────────────
loadData()
  .then(() => {
    document.getElementById('loading').remove();
    initMainMap();
    initSearch();
    initLayerBtns();
    initRankings();
  })
  .catch(err => {
    document.getElementById('loading').innerHTML =
      `<div style="color:#f85149">Failed to load data: ${err.message}</div>
       <div style="font-size:12px;color:#8b949e;margin-top:8px">Make sure you ran the Python build script first.</div>`;
    console.error(err);
  });
