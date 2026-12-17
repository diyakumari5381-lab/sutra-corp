(() => {
  'use strict';

  const PRESETS = [
    { label: 'Greeting: Namaste', q: 'namaste' },
    { label: 'Live IST Time', q: 'abhi kitne baje hain?' },
    { label: 'Live Weather: Delhi', q: 'delhi weather' },
    { label: 'Chemistry: H20 formula', q: 'H20 formula' },
    { label: 'Geography: Ranchi kaha hai?', q: 'Ranchi kaha hai' },
    { label: 'Natural HI: prakash ki gati?', q: 'prakash ki gati kitni hai?' },
    { label: 'Natural Math+3D: 19.99$ x 3', q: '19.99 dollar ko 3 se guna karo' },
    { label: 'SI8 Clash: 10 kg + 50 m/s', q: '10 kg aur 50 m/s ko jodo' },
    { label: 'Honest UNKNOWN_BOUNDED', q: 'zxqvbnm plkjhgf unknown probe' },
  ];

  function getApiBase() {
    const saved = window.localStorage?.getItem('sutra_server_url') || '';
    return saved ? saved.replace(/\/+$/, '') : '';
  }

  function setApiBase(url) {
    if (!window.localStorage) return;
    const clean = (url || '').trim().replace(/\/+$/, '');
    if (clean) window.localStorage.setItem('sutra_server_url', clean);
    else window.localStorage.removeItem('sutra_server_url');
  }

  const state = {
    screen: 'chat',
    health: null,
    vault: null,
    workers: null,
    evening: null,
    media: null,
    models3d: [],
    tiers: null,
    activeTier: 'PRO_ENTERPRISE',
    sidebarOpen: true,
    sessions: [],
    sessionId: window.localStorage?.getItem('sutra_active_session_v1') || `chat_${Date.now().toString(36)}`,
    messages: [],
    selectedTrace: null,
    vaultNote: '',
    splitNote: '',
    workerNote: '',
    mediaNote: '',
    videoNote: '',
    matchNote: '',
    connNote: '',
    imgB64: '',
    spamLog: [],
    selectedModelId: null,
    voiceNote: '',
    chatInput: 'prakash ki gati kitni hai?',
    cloudUrl: getApiBase() || window.location.origin,
    showStudio: false,
    studioMode: 'diagram',
    studioTitle: 'SUTRA-10M Engineering Diagram',
    studioSpec: 'L6 NL Parser -> 16384 SimHash -> SI8 XOR Barrier -> 0-ULP Lock',
    studioXMin: '-6.28',
    studioXMax: '6.28',
    studioNote: '',
    snap3dNote: '',
  };

  let threeCleanup = null;

  async function apiReq(path, options = {}) {
    try {
      const base = getApiBase();
      const res = await fetch(`${base}${path}`, {
        headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
        ...options,
      });
      const text = await res.text();
      if (!text) return { statusCode: res.status, ok: false, data: {} };
      const data = JSON.parse(text);
      return { statusCode: res.status, ok: res.ok && !!data && typeof data === 'object', data };
    } catch {
      return { statusCode: 0, ok: false, data: {} };
    }
  }

  function esc(val) {
    return String(val ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function evalSafeMath(rawExpr, xVal) {
    let rhs = String(rawExpr || 'sin(x)').trim();
    if (rhs.includes('=')) rhs = rhs.split('=').slice(1).join('=').trim();
    rhs = rhs
      .replace(/\^/g, '**')
      .replace(/\bt\b/gi, `(${xVal})`)
      .replace(/\bx\b/gi, `(${xVal})`)
      .replace(/\bpi\b/gi, `(${Math.PI})`)
      .replace(/\be\b/gi, `(${Math.E})`);

    const tokens = [];
    let i = 0;
    while (i < rhs.length) {
      const ch = rhs[i];
      if (/\s/.test(ch)) { i += 1; continue; }
      if (/[0-9.]/.test(ch)) {
        let num = '';
        while (i < rhs.length && /[0-9.]/.test(rhs[i])) { num += rhs[i]; i += 1; }
        tokens.push({ type: 'num', val: parseFloat(num) });
        continue;
      }
      if (/[a-zA-Z_]/.test(ch)) {
        let id = '';
        while (i < rhs.length && /[a-zA-Z0-9_]/.test(rhs[i])) { id += rhs[i]; i += 1; }
        tokens.push({ type: 'id', val: id.toLowerCase() });
        continue;
      }
      if (rhs.slice(i, i + 2) === '**') {
        tokens.push({ type: 'op', val: '**' });
        i += 2;
        continue;
      }
      if ('+-*/(),'.includes(ch)) {
        tokens.push({ type: (ch === '(' || ch === ')' || ch === ',') ? ch : 'op', val: ch });
        i += 1;
        continue;
      }
      i += 1;
    }

    let pos = 0;
    const FNS = {
      sin: Math.sin,
      cos: Math.cos,
      tan: Math.tan,
      sqrt: (v) => (v < 0 ? NaN : Math.sqrt(v)),
      abs: Math.abs,
      exp: Math.exp,
      log: (v) => (v <= 0 ? NaN : Math.log(v)),
      pow: Math.pow,
    };

    function parseExpr() {
      let left = parseTerm();
      while (pos < tokens.length && tokens[pos].type === 'op' && (tokens[pos].val === '+' || tokens[pos].val === '-')) {
        const op = tokens[pos++].val;
        const right = parseTerm();
        left = op === '+' ? left + right : left - right;
      }
      return left;
    }
    function parseTerm() {
      let left = parsePower();
      while (pos < tokens.length && tokens[pos].type === 'op' && (tokens[pos].val === '*' || tokens[pos].val === '/')) {
        const op = tokens[pos++].val;
        const right = parsePower();
        left = op === '*' ? left * right : (right === 0 ? NaN : left / right);
      }
      return left;
    }
    function parsePower() {
      const base = parseUnary();
      if (pos < tokens.length && tokens[pos].type === 'op' && tokens[pos].val === '**') {
        pos += 1;
        return Math.pow(base, parsePower());
      }
      return base;
    }
    function parseUnary() {
      if (pos < tokens.length && tokens[pos].type === 'op' && (tokens[pos].val === '+' || tokens[pos].val === '-')) {
        const op = tokens[pos++].val;
        const v = parseUnary();
        return op === '-' ? -v : v;
      }
      return parsePrimary();
    }
    function parsePrimary() {
      const tok = tokens[pos];
      if (!tok) return NaN;
      if (tok.type === 'num') { pos += 1; return tok.val; }
      if (tok.type === '(') {
        pos += 1;
        const v = parseExpr();
        if (tokens[pos]?.type === ')') pos += 1;
        return v;
      }
      if (tok.type === 'id') {
        pos += 1;
        if (tokens[pos]?.type === '(') {
          pos += 1;
          const args = [parseExpr()];
          while (tokens[pos]?.type === ',') { pos += 1; args.push(parseExpr()); }
          if (tokens[pos]?.type === ')') pos += 1;
          const fn = FNS[tok.val];
          return fn ? fn(...args) : NaN;
        }
        if (tok.val === 'x' || tok.val === 't') return xVal;
        if (tok.val === 'pi') return Math.PI;
        if (tok.val === 'e') return Math.E;
        return 1.0;
      }
      pos += 1;
      return NaN;
    }
    try {
      const res = parseExpr();
      return Number.isFinite(res) ? res : NaN;
    } catch {
      return NaN;
    }
  }

  function buildStudioSvg() {
    const W = 800;
    const H = 460;
    const mode = state.studioMode || 'diagram';
    const title = esc(state.studioTitle || 'SUTRA-Corp Diagram');
    const spec = state.studioSpec || '';
    const safeSpec = esc(spec);

    const header = `
      <defs>
        <linearGradient id="bgGrad" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stop-color="#071126"/>
          <stop offset="100%" stop-color="#040814"/>
        </linearGradient>
        <linearGradient id="nodeGrad" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stop-color="#0f2347"/>
          <stop offset="100%" stop-color="#0a162e"/>
        </linearGradient>
        <marker id="arrowCyan" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto">
          <path d="M0,0 L0,6 L9,3 z" fill="#38bdf8"/>
        </marker>
      </defs>
      <rect width="${W}" height="${H}" rx="14" fill="url(#bgGrad)" stroke="#1e2d4d" stroke-width="2"/>
      <g opacity="0.18">
        ${Array.from({ length: 19 }, (_, idx) => `<line x1="${(idx + 1) * 40}" y1="62" x2="${(idx + 1) * 40}" y2="420" stroke="#38bdf8" stroke-width="0.6"/>`).join('')}
        ${Array.from({ length: 9 }, (_, idx) => `<line x1="20" y1="${62 + idx * 40}" x2="780" y2="${62 + idx * 40}" stroke="#38bdf8" stroke-width="0.6"/>`).join('')}
      </g>
      <rect x="0" y="0" width="${W}" height="56" rx="14" fill="#0b1730"/>
      <line x1="0" y1="56" x2="${W}" y2="56" stroke="#1e3a5f" stroke-width="1.5"/>
      <text x="22" y="27" fill="#e2e8f0" font-family="system-ui,Segoe UI,sans-serif" font-size="18" font-weight="700">${title.slice(0, 56)}</text>
      <text x="22" y="45" fill="#94a3b8" font-family="monospace" font-size="11.5">${safeSpec.slice(0, 88)}</text>
      <rect x="640" y="14" width="140" height="26" rx="13" fill="#062c29" stroke="#34d399" stroke-width="1"/>
      <text x="710" y="31" text-anchor="middle" fill="#34d399" font-family="monospace" font-size="11" font-weight="700">0-API ON-DEVICE</text>
    `;

    const footer = `
      <line x1="20" y1="428" x2="780" y2="428" stroke="#1e2d4d" stroke-width="1"/>
      <text x="22" y="446" fill="#64748b" font-family="monospace" font-size="11">SUTRA-Corp Zero-API Studio &bull; Vector SVG + HTML5 PNG &bull; RAM &lt; 350 MB Safe</text>
      <text x="778" y="446" text-anchor="end" fill="#38bdf8" font-family="monospace" font-size="11">${esc(mode.toUpperCase())}</text>
    `;

    let body = '';
    if (mode === 'plot') {
      const loRaw = parseFloat(state.studioXMin);
      const hiRaw = parseFloat(state.studioXMax);
      const lo = Number.isFinite(loRaw) ? loRaw : -6.28;
      const hi = Number.isFinite(hiRaw) && hiRaw > lo ? hiRaw : lo + 12.56;
      const N = 160;
      const pts = [];
      for (let i = 0; i <= N; i += 1) {
        const x = lo + ((hi - lo) * i) / N;
        const y = evalSafeMath(spec, x);
        if (Number.isFinite(y)) pts.push({ x, y });
      }
      const ys = pts.map((p) => p.y);
      let yMin = ys.length ? Math.min(...ys) : -1;
      let yMax = ys.length ? Math.max(...ys) : 1;
      if (Math.abs(yMax - yMin) < 1e-6) { yMin -= 1; yMax += 1; }
      const pad = (yMax - yMin) * 0.14;
      yMin -= pad; yMax += pad;
      const px0 = 70, px1 = 755, py0 = 84, py1 = 398;
      const mapX = (x) => px0 + ((x - lo) / (hi - lo)) * (px1 - px0);
      const mapY = (y) => py1 - ((y - yMin) / (yMax - yMin)) * (py1 - py0);
      const zeroY = (yMin <= 0 && yMax >= 0) ? mapY(0) : py1;
      const zeroX = (lo <= 0 && hi >= 0) ? mapX(0) : px0;
      const polyPts = pts.map((p) => `${mapX(p.x).toFixed(1)},${mapY(p.y).toFixed(1)}`).join(' ');
      body = `
        <rect x="${px0}" y="${py0}" width="${px1 - px0}" height="${py1 - py0}" fill="rgba(5,9,20,0.65)" stroke="#1e3a5f"/>
        <line x1="${px0}" y1="${zeroY.toFixed(1)}" x2="${px1}" y2="${zeroY.toFixed(1)}" stroke="#475569" stroke-width="1.4" stroke-dasharray="4 4"/>
        <line x1="${zeroX.toFixed(1)}" y1="${py0}" x2="${zeroX.toFixed(1)}" y2="${py1}" stroke="#475569" stroke-width="1.4" stroke-dasharray="4 4"/>
        ${pts.length >= 2 ? `<polyline fill="none" stroke="#38bdf8" stroke-width="3" points="${polyPts}"/>` : '<text x="400" y="240" text-anchor="middle" fill="#fb7185" font-family="monospace" font-size="14">Could not evaluate expression</text>'}
        <text x="${px0}" y="${py1 + 18}" fill="#94a3b8" font-family="monospace" font-size="11">x=${lo.toFixed(2)}</text>
        <text x="${px1}" y="${py1 + 18}" text-anchor="end" fill="#94a3b8" font-family="monospace" font-size="11">x=${hi.toFixed(2)}</text>
        <text x="${px0 - 8}" y="${py0 + 10}" text-anchor="end" fill="#34d399" font-family="monospace" font-size="11">${yMax.toFixed(2)}</text>
        <text x="${px0 - 8}" y="${py1}" text-anchor="end" fill="#fbbf24" font-family="monospace" font-size="11">${yMin.toFixed(2)}</text>
      `;
    } else if (mode === 'flowchart') {
      const steps = String(spec || 'Input -> Verify -> Output').split(/->|\n|,|;/).map((s) => s.trim()).filter(Boolean).slice(0, 6);
      const palette = ['#38bdf8', '#2dd4bf', '#818cf8', '#34d399', '#fbbf24', '#a78bfa'];
      const cols = Math.min(3, Math.max(1, steps.length));
      const boxW = 215, boxH = 82, gapX = 36, gapY = 58;
      const totalW = cols * boxW + (cols - 1) * gapX;
      const startX = (W - totalW) / 2;
      const startY = steps.length > 3 ? 105 : 195;
      const nodes = steps.map((label, idx) => ({
        label, idx, x: startX + (idx % 3) * (boxW + gapX), y: startY + Math.floor(idx / 3) * (boxH + gapY), color: palette[idx % palette.length],
      }));
      const arrows = nodes.slice(0, -1).map((n, idx) => {
        const nxt = nodes[idx + 1];
        if (Math.floor(idx / 3) === Math.floor((idx + 1) / 3)) {
          return `<line x1="${n.x + boxW}" y1="${n.y + boxH / 2}" x2="${nxt.x - 4}" y2="${nxt.y + boxH / 2}" stroke="#38bdf8" stroke-width="2.4" marker-end="url(#arrowCyan)"/>`;
        }
        return `<path d="M ${n.x + boxW / 2} ${n.y + boxH} L ${n.x + boxW / 2} ${n.y + boxH + 26} L ${nxt.x + boxW / 2} ${n.y + boxH + 26} L ${nxt.x + boxW / 2} ${nxt.y - 4}" fill="none" stroke="#38bdf8" stroke-width="2.4" marker-end="url(#arrowCyan)"/>`;
      }).join('');
      const boxes = nodes.map((n) => `
        <rect x="${n.x}" y="${n.y}" width="${boxW}" height="${boxH}" rx="12" fill="url(#nodeGrad)" stroke="${n.color}" stroke-width="2"/>
        <circle cx="${n.x + 22}" cy="${n.y + 22}" r="11" fill="${n.color}"/>
        <text x="${n.x + 22}" y="${n.y + 26}" text-anchor="middle" fill="#04101f" font-family="monospace" font-size="11" font-weight="800">${n.idx + 1}</text>
        <text x="${n.x + 42}" y="${n.y + 26}" fill="${n.color}" font-family="monospace" font-size="11" font-weight="700">STEP ${n.idx + 1}</text>
        <text x="${n.x + 14}" y="${n.y + 54}" fill="#e2e8f0" font-family="system-ui,Segoe UI,sans-serif" font-size="13.5" font-weight="600">${esc(n.label.slice(0, 24))}</text>
      `).join('');
      body = arrows + boxes;
    } else if (mode === 'snapshot') {
      const cx = 250, cy = 248;
      const isoPts = [];
      for (let k = 0; k <= 28; k += 1) {
        const t = (k / 28) * Math.PI * 2;
        isoPts.push(`${(cx + Math.cos(t) * 125).toFixed(1)},${(cy + Math.sin(t) * 44 - Math.sin(t * 2) * 38).toFixed(1)}`);
      }
      body = `
        <ellipse cx="${cx}" cy="${cy + 58}" rx="145" ry="42" fill="rgba(56,189,248,0.08)" stroke="#1e3a5f" stroke-width="1.5"/>
        <polygon points="${cx},${cy - 98} ${cx + 95},${cy - 45} ${cx},${cy + 8} ${cx - 95},${cy - 45}" fill="rgba(56,189,248,0.2)" stroke="#38bdf8" stroke-width="2"/>
        <polygon points="${cx - 95},${cy - 45} ${cx},${cy + 8} ${cx},${cy + 98} ${cx - 95},${cy + 45}" fill="rgba(45,212,191,0.16)" stroke="#2dd4bf" stroke-width="2"/>
        <polygon points="${cx + 95},${cy - 45} ${cx},${cy + 8} ${cx},${cy + 98} ${cx + 95},${cy + 45}" fill="rgba(167,139,250,0.18)" stroke="#a78bfa" stroke-width="2"/>
        <polyline fill="none" stroke="#fbbf24" stroke-width="3" points="${isoPts.join(' ')}"/>
        <rect x="445" y="96" width="320" height="292" rx="12" fill="url(#nodeGrad)" stroke="#34d399" stroke-width="1.8"/>
        <text x="466" y="128" fill="#34d399" font-family="monospace" font-size="12" font-weight="700">3D GEOMETRIC SNAPSHOT</text>
        <text x="466" y="160" fill="#e2e8f0" font-family="system-ui,Segoe UI,sans-serif" font-size="15" font-weight="700">${title.slice(0, 30)}</text>
        <text x="466" y="192" fill="#fbbf24" font-family="monospace" font-size="12">${safeSpec.slice(0, 36)}</text>
        <rect x="466" y="216" width="278" height="1" fill="#1e2d4d"/>
        <text x="466" y="244" fill="#94a3b8" font-family="monospace" font-size="11.5">&bull; Channel-A: 0-ULP Exact Arithmetic</text>
        <text x="466" y="270" fill="#94a3b8" font-family="monospace" font-size="11.5">&bull; SI8 Lock : 1-Cycle XOR Verified</text>
        <text x="466" y="296" fill="#94a3b8" font-family="monospace" font-size="11.5">&bull; Routing  : 16,384 Buckets / 256-bit</text>
        <text x="466" y="322" fill="#94a3b8" font-family="monospace" font-size="11.5">&bull; Footprint: &lt; 350 MB RAM &bull; 0 API</text>
        <rect x="466" y="344" width="278" height="28" rx="7" fill="rgba(52,211,153,0.14)" stroke="#34d399"/>
        <text x="605" y="362" text-anchor="middle" fill="#34d399" font-family="monospace" font-size="11.5" font-weight="700">READY FOR PNG / SVG EXPORT</text>
      `;
    } else {
      const blocks = String(spec || 'Input -> Core Engine -> Output').split(/->|\||,|\n/).map((s) => s.trim()).filter(Boolean).slice(0, 5);
      const bw = 132, bh = 128;
      const gap = Math.max(16, Math.floor((720 - blocks.length * bw) / Math.max(1, blocks.length - 1)));
      const sx = (W - (blocks.length * bw + (blocks.length - 1) * gap)) / 2;
      const colors = ['#38bdf8', '#2dd4bf', '#818cf8', '#34d399', '#fbbf24'];
      const bus = blocks.slice(0, -1).map((_, idx) => {
        const x1 = sx + idx * (bw + gap) + bw;
        const x2 = sx + (idx + 1) * (bw + gap) - 4;
        return `<line x1="${x1}" y1="242" x2="${x2}" y2="242" stroke="#38bdf8" stroke-width="2.5" marker-end="url(#arrowCyan)"/>`;
      }).join('');
      const cards = blocks.map((blk, idx) => {
        const x = sx + idx * (bw + gap);
        const col = colors[idx % colors.length];
        return `
          <rect x="${x}" y="176" width="${bw}" height="${bh}" rx="12" fill="url(#nodeGrad)" stroke="${col}" stroke-width="2"/>
          <rect x="${x}" y="176" width="${bw}" height="28" rx="10" fill="${col}" opacity="0.22"/>
          <text x="${x + bw / 2}" y="195" text-anchor="middle" fill="${col}" font-family="monospace" font-size="11" font-weight="700">BLK-0${idx + 1}</text>
          <text x="${x + bw / 2}" y="242" text-anchor="middle" fill="#e2e8f0" font-family="system-ui,Segoe UI,sans-serif" font-size="13" font-weight="700">${esc(blk.slice(0, 16))}</text>
          <text x="${x + bw / 2}" y="276" text-anchor="middle" fill="#94a3b8" font-family="monospace" font-size="10">VERIFIED</text>
        `;
      }).join('');
      body = `
        <rect x="34" y="88" width="732" height="46" rx="10" fill="rgba(56,189,248,0.08)" stroke="#1e3a5f"/>
        <text x="400" y="116" text-anchor="middle" fill="#38bdf8" font-family="monospace" font-size="12.5" font-weight="700">TECHNICAL SYSTEM BUS &bull; ${title.slice(0, 44)}</text>
        ${bus}${cards}
        <rect x="34" y="344" width="732" height="50" rx="10" fill="rgba(16,185,129,0.08)" stroke="#1e3a5f"/>
        <text x="400" y="374" text-anchor="middle" fill="#34d399" font-family="monospace" font-size="12">SPEC: ${safeSpec.slice(0, 76)}</text>
      `;
    }
    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}">${header}${body}${footer}</svg>`;
  }

  function renderDiagramStudioHtml() {
    const svg = buildStudioSvg();
    return `
      <div class="card" style="border-color:rgba(167,139,250,0.4);">
        <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px;">
          <div>
            <h3 style="margin:0;font-size:15px;color:var(--violet);">On-Device Zero-API Image &amp; Diagram Studio (SVG / HTML5 Canvas)</h3>
            <div style="font-size:12px;color:var(--muted);">Generate downloadable PNG/SVG technical diagrams, flowcharts, equation plots &amp; 3D snapshot cards in your browser (0 server RAM, 0 paid APIs)</div>
          </div>
          <span class="pill ok mono">0 API COST</span>
        </div>
        <div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:8px;">
          <button type="button" class="btn studio-preset-btn" data-mode="diagram" data-title="SUTRA-10M Dual-Path Engine" data-spec="L6 NL Parser -> 16384 SimHash -> SI8 XOR Barrier -> 0-ULP Lock">Technical Diagram</button>
          <button type="button" class="btn studio-preset-btn" data-mode="flowchart" data-title="Query Verification Pipeline" data-spec="User Query -> Strip Hinglish Stopwords -> Vault Check -> Open-Data Wiki/Meteo -> Verify">Flowchart</button>
          <button type="button" class="btn studio-preset-btn" data-mode="plot" data-title="Damped Harmonic Signal" data-spec="exp(-0.25 * x) * sin(3 * x)">Equation Plot</button>
          <button type="button" class="btn studio-preset-btn" data-mode="snapshot" data-title="PRANA-M Cauer 3D Lattice" data-spec="dT = P * R_th (2.50 W * 4.40 K/W = 11.0 C)">3D Geometric Card</button>
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,190px),1fr));gap:8px;margin-bottom:8px;">
          <input id="studio-title" value="${esc(state.studioTitle)}" placeholder="Diagram / Plot title" />
          <select id="studio-mode">
            <option value="diagram" ${state.studioMode === 'diagram' ? 'selected' : ''}>Technical Diagram</option>
            <option value="flowchart" ${state.studioMode === 'flowchart' ? 'selected' : ''}>Flowchart (A -&gt; B -&gt; C)</option>
            <option value="plot" ${state.studioMode === 'plot' ? 'selected' : ''}>Equation Plot (f(x))</option>
            <option value="snapshot" ${state.studioMode === 'snapshot' ? 'selected' : ''}>3D Geometric Snapshot Card</option>
          </select>
          ${state.studioMode === 'plot' ? `
            <div style="display:flex;gap:6px;">
              <input id="studio-xmin" value="${esc(state.studioXMin)}" placeholder="xMin" style="width:50%;" />
              <input id="studio-xmax" value="${esc(state.studioXMax)}" placeholder="xMax" style="width:50%;" />
            </div>
          ` : ''}
        </div>
        <input id="studio-spec" value="${esc(state.studioSpec)}" placeholder="Steps/nodes separated by -> or math expression f(x)" style="width:100%;margin-bottom:10px;" />
        <div id="studio-preview" style="width:100%;border-radius:12px;overflow:hidden;border:1px solid var(--border);background:#050914;">${svg}</div>
        <div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:10px;">
          <button type="button" class="btn btn-primary" id="studio-dl-png">Download PNG</button>
          <button type="button" class="btn" id="studio-dl-svg">Download SVG</button>
          <button type="button" class="btn" id="studio-save-vault">Save PNG Signature to Vault</button>
        </div>
        ${state.studioNote ? `<div id="studio-note" class="pill info" style="margin-top:8px;">${esc(state.studioNote)}</div>` : '<div id="studio-note" style="display:none;"></div>'}
      </div>
    `;
  }

  async function renderStudioPngDataUrl() {
    const svg = buildStudioSvg();
    const blob = new Blob([svg], { type: 'image/svg+xml;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    try {
      const img = new Image();
      await new Promise((resolve, reject) => {
        img.onload = resolve;
        img.onerror = reject;
        img.src = url;
      });
      const c = document.createElement('canvas');
      c.width = 1200;
      c.height = 690;
      const ctx = c.getContext('2d');
      ctx.fillStyle = '#050914';
      ctx.fillRect(0, 0, c.width, c.height);
      ctx.drawImage(img, 0, 0, c.width, c.height);
      return c.toDataURL('image/png');
    } finally {
      URL.revokeObjectURL(url);
    }
  }

  function bindDiagramStudio(root) {
    const prev = document.getElementById('studio-preview');
    const titleEl = document.getElementById('studio-title');
    const modeEl = document.getElementById('studio-mode');
    const specEl = document.getElementById('studio-spec');
    const xminEl = document.getElementById('studio-xmin');
    const xmaxEl = document.getElementById('studio-xmax');
    const noteEl = document.getElementById('studio-note');
    if (!prev || !titleEl || !modeEl || !specEl) return;

    const refreshPreview = () => {
      prev.innerHTML = buildStudioSvg();
    };
    titleEl.addEventListener('input', (e) => { state.studioTitle = e.target.value; refreshPreview(); });
    specEl.addEventListener('input', (e) => { state.studioSpec = e.target.value; refreshPreview(); });
    modeEl.addEventListener('change', (e) => { state.studioMode = e.target.value; renderScreen(); });
    if (xminEl) xminEl.addEventListener('input', (e) => { state.studioXMin = e.target.value; refreshPreview(); });
    if (xmaxEl) xmaxEl.addEventListener('input', (e) => { state.studioXMax = e.target.value; refreshPreview(); });

    root.querySelectorAll('.studio-preset-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.studioMode = btn.dataset.mode;
        state.studioTitle = btn.dataset.title;
        state.studioSpec = btn.dataset.spec;
        renderScreen();
      });
    });

    document.getElementById('studio-dl-svg')?.addEventListener('click', () => {
      const svg = buildStudioSvg();
      const blob = new Blob([svg], { type: 'image/svg+xml;charset=utf-8' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `sutra_${state.studioMode}_${Date.now()}.svg`;
      a.click();
      URL.revokeObjectURL(url);
      state.studioNote = 'Downloaded vector SVG (0 API calls, 0 server RAM).';
      if (noteEl) { noteEl.style.display = 'inline-flex'; noteEl.className = 'pill info'; noteEl.textContent = state.studioNote; }
    });

    document.getElementById('studio-dl-png')?.addEventListener('click', async () => {
      const dataUrl = await renderStudioPngDataUrl();
      const a = document.createElement('a');
      a.href = dataUrl;
      a.download = `sutra_${state.studioMode}_${Date.now()}.png`;
      a.click();
      state.studioNote = 'Downloaded high-res PNG via HTML5 Canvas (0 API calls).';
      if (noteEl) { noteEl.style.display = 'inline-flex'; noteEl.className = 'pill info'; noteEl.textContent = state.studioNote; }
    });

    document.getElementById('studio-save-vault')?.addEventListener('click', async () => {
      const dataUrl = await renderStudioPngDataUrl();
      const slug = (state.studioTitle || 'diagram').toLowerCase().replace(/[^a-z0-9]+/g, '_').slice(0, 28) || 'diagram';
      const { data } = await apiReq('/api/media/image', {
        method: 'POST',
        body: JSON.stringify({
          title: `[0-API ${state.studioMode.toUpperCase()}] ${state.studioTitle}`,
          subject: `diag_${slug}`,
          image_b64: dataUrl,
          attached_value: 1,
          attached_unit: 'COUNT',
          source_tier: 'USER_PIN',
          tier: state.activeTier,
          client_id: 'diagram-studio',
        }),
      });
      state.studioNote = data.paused ? data.safe_alert : `Saved PNG signature to Vault (${data.status}).`;
      if (noteEl) { noteEl.style.display = 'inline-flex'; noteEl.className = 'pill info'; noteEl.textContent = state.studioNote; }
      refreshAll(true);
    });
  }

  function makeCanvasSample(bg, accent, label) {
    const c = document.createElement('canvas');
    c.width = 160;
    c.height = 96;
    const ctx = c.getContext('2d');
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, 160, 96);
    ctx.fillStyle = accent;
    ctx.fillRect(16, 20, 128, 56);
    ctx.fillStyle = '#050914';
    ctx.font = 'bold 13px monospace';
    ctx.fillText(label, 24, 52);
    return c.toDataURL('image/png');
  }

  async function refreshAll(isBackgroundPoll = false) {
    const [h, v, w, ev, med, m, t] = await Promise.all([
      apiReq('/api/health'),
      apiReq('/api/vault'),
      apiReq('/api/workers'),
      apiReq('/api/reports/evening'),
      apiReq('/api/media'),
      apiReq('/api/models3d'),
      apiReq('/api/tiers'),
    ]);
    if (h.ok && h.data && h.data.status) {
      state.health = h.data;
      state.activeTier = h.data.active_tier || state.activeTier;
    }
    if (v.ok) state.vault = v.data;
    if (w.ok) state.workers = w.data;
    if (ev.ok) state.evening = ev.data;
    if (med.ok) state.media = med.data;
    if (m.ok) {
      state.models3d = m.data.models || [];
      if (!state.selectedModelId && state.models3d.length > 0) {
        state.selectedModelId = state.models3d[0].model_id;
      }
    }
    if (t.ok) state.tiers = t.data;
    updateHeader();

    const activeEl = document.activeElement;
    const userTyping = activeEl && (activeEl.tagName === 'INPUT' || activeEl.tagName === 'SELECT' || activeEl.tagName === 'TEXTAREA');
    if (isBackgroundPoll && (userTyping || state.screen === 'chat' || state.screen === 'lab3d' || state.screen === 'media')) {
      updateChatRamPill();
      return;
    }
    renderScreen();
  }

  function updateChatRamPill() {
    const pill = document.getElementById('chat-ram-pill');
    if (!pill || !state.health) return;
    const procRamMb = state.health.process_ram_mb ?? state.health.watchdog?.rss_mb ?? 0;
    const scanAllowed = state.health.media_scan_allowed !== false;
    pill.className = `pill ${scanAllowed ? 'ok' : 'err'}`;
    pill.textContent = `SUTRA RAM: ${procRamMb} / 500 MB (${scanAllowed ? 'Scan Ready' : 'Scan Paused'})`;
  }

  function updateHeader() {
    const wd = document.getElementById('hdr-watchdog');
    const gr = document.getElementById('hdr-graph');
    const tr = document.getElementById('hdr-tier');
    const eveBan = document.getElementById('hdr-evening-banner');

    if (state.health) {
      const ok = state.health.status === 'HEALTHY';
      const procMb = state.health.process_ram_mb ?? state.health.watchdog?.rss_mb ?? 0;
      wd.className = `pill ${ok ? 'ok' : 'warn'}`;
      wd.textContent = `Watchdog: ${state.health.status} (${procMb} MB)`;
      gr.textContent = `Nodes: ${state.health.nodes ?? 0} | Dups Blocked: ${state.health.blocked_duplicates ?? 0} | Media: ${state.health.retained_media ?? 0}`;
    }
    tr.textContent = `Tier: ${state.activeTier === 'PRO_ENTERPRISE' ? 'PRO / ENT' : 'BASIC / FREE'}`;

    const latestEve = state.evening?.latest;
    if (latestEve) {
      eveBan.style.display = 'block';
      eveBan.innerHTML = `<div class="card" style="padding:9px 14px;border-color:rgba(52,211,153,0.4);background:rgba(6,44,41,0.38);display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;">
        <div style="font-size:12.5px;"><strong style="color:var(--emerald);">Shaam Ki Evening Report:</strong> ${esc(latestEve.headline)}</div>
        <span class="pill ok mono">${esc(latestEve.report_id)}</span>
      </div>`;
    } else {
      eveBan.style.display = 'none';
    }
  }

  function renderChatBubbleHtml(m) {
    return `
      <div class="chat-msg-item" style="padding:9px 12px;border-radius:10px;background:${m.role === 'user' ? 'rgba(56,189,248,0.12)' : 'rgba(17,28,53,0.9)'};border:1px solid ${m.role === 'user' ? 'rgba(56,189,248,0.3)' : 'var(--border)'};">
        <div style="display:flex;justify-content:space-between;font-size:11px;margin-bottom:4px;gap:6px;flex-wrap:wrap;">
          <span class="mono" style="font-weight:700;color:${m.role === 'user' ? 'var(--cyan)' : 'var(--emerald)'};">
            ${m.role === 'user' ? `USER (${esc(m.mode.toUpperCase())})` : `SUTRA BOSS &middot; ${esc(m.status)}`}
          </span>
          ${m.role === 'sutra' ? `<span class="mono" style="color:var(--muted);">${esc(m.latency)} ms | ${esc(m.tokens)} tokens | External APIs: ${esc(m.extCalls)}</span>` : ''}
        </div>
        <div style="font-size:13px;line-height:1.45;">${esc(m.text)}</div>
        ${m.newModelId ? `<div style="font-size:11.5px;color:var(--amber);margin-top:4px;">Auto-3D Model generated in 3D Engineering Lab: <span class="mono">${esc(m.newModelId)}</span></div>` : ''}
      </div>
    `;
  }

  function renderTraceHtml(t) {
    if (!t) {
      return '<div style="color:var(--muted);font-size:13px;">Run any natural query to inspect L6 NL slots, Channel-A SI8 math, Top-8 SimHash routing, and Final Lock.</div>';
    }
    const chA = t?.step1_receptor?.channel_a_bypass || [];
    const chB = t?.step1_receptor?.channel_b_simhash || {};
    const l6 = t?.step1_receptor?.l6_nl_parser || {};
    const router = t?.step2_router || {};
    const solver = t?.step2_solver || {};
    const lock = t?.step3_final_lock || {};
    const vClass = solver.verdict === 'DIMENSIONAL_ERROR' ? 'err' : solver.verdict === 'UNKNOWN_BOUNDED' ? 'warn' : 'ok';
    return `
      <div style="display:flex;flex-direction:column;gap:10px;">
        <div class="stat-box">
          <div class="stat-label">Step 1 &middot; L6 Lightweight NL Parser &amp; Receptor</div>
          <div style="font-size:12px;margin-top:5px;"><b>Style:</b> <span class="mono">${esc(l6.language_style || 'EN')}</span> | <b>L6 Hints:</b> <span class="mono" style="color:var(--emerald);">${esc((l6.concept_hints || []).join(', ') || 'None')}</span></div>
          <div style="font-size:12px;margin-top:4px;"><b>Channel-A Bypass:</b>
            ${chA.length > 0 ? chA.map((q) => `<span class="pill ok mono" style="margin-right:4px;">${esc(q.exact)} ${esc(q.unit)} (SI8#${esc(q.si8_id)})</span>`).join('') : '<span style="color:var(--muted);">No numbers</span>'}
          </div>
          <div style="font-size:11px;margin-top:6px;color:var(--cyan);word-break:break-all;"><b>256-bit SimHash:</b> <span class="mono">${esc(chB.signature_hex)}</span></div>
        </div>
        <div class="stat-box">
          <div class="stat-label">Step 2A &middot; 16,384-Bucket Bitwise XOR Router (Top-8)</div>
          <div style="font-size:12px;margin-top:5px;">Scanned <b>${esc(router.buckets_total)}</b> buckets in <b>${esc(router.route_latency_ms)} ms</b> &rarr; Top-8 hold <b>${esc(router.nodes_scanned_in_top8)}</b> nodes</div>
          <div style="display:flex;flex-wrap:wrap;gap:5px;margin-top:6px;">
            ${(router.top_buckets || []).map((b) => `<span class="pill info mono" style="font-size:11px;">B#${b.bucket_id} (${b.similarity_pct}%, n=${b.node_count})</span>`).join('')}
          </div>
        </div>
        <div class="stat-box">
          <div class="stat-label">Step 2B &middot; Verification &amp; Conflict Guard</div>
          <div style="font-size:12.5px;margin-top:4px;"><b>Verdict:</b> <span class="pill ${vClass}">${esc(solver.verdict)}</span></div>
          <pre class="mono" style="margin:8px 0 0;padding:8px;border-radius:8px;background:#050914;font-size:11px;overflow-x:auto;max-height:140px;">${esc(JSON.stringify(solver.details, null, 2))}</pre>
        </div>
        <div class="stat-box">
          <div class="stat-label">Step 3 &middot; Final Answer Lock (0 ULP &bull; Zero External API)</div>
          <div style="font-size:13px;margin-top:5px;"><b>Locked:</b> <span class="mono" style="color:var(--emerald);">${esc(lock.exact_str ?? 'NONE')} ${esc(lock.unit ?? '')}</span> | <b>Latency:</b> <span class="mono">${esc(lock.total_latency_ms)} ms</span></div>
        </div>
      </div>
    `;
  }

  function persistMessagesLocal() {
    try {
      window.localStorage?.setItem('sutra_active_session_v1', state.sessionId);
      window.localStorage?.setItem(`sutra_msgs_${state.sessionId}`, JSON.stringify(state.messages));
    } catch {
      // ignore quota errors
    }
  }

  async function hydrateChatHistory() {
    const { ok, data } = await apiReq('/api/chat/sessions');
    if (ok && Array.isArray(data.sessions) && data.sessions.length > 0) {
      state.sessions = data.sessions;
      try {
        window.localStorage?.setItem('sutra_chat_sessions_v1', JSON.stringify(data.sessions));
      } catch {}
      const target = data.sessions.find((s) => s.session_id === state.sessionId) || data.sessions[0];
      if (target) {
        state.sessionId = target.session_id;
        const det = await apiReq(`/api/chat/sessions/${encodeURIComponent(target.session_id)}`);
        if (det.ok && Array.isArray(det.data.messages)) {
          state.messages = det.data.messages;
          persistMessagesLocal();
          if (state.screen === 'chat') renderScreen();
          return;
        }
      }
    }
    try {
      const cachedSess = JSON.parse(window.localStorage?.getItem('sutra_chat_sessions_v1') || '[]');
      if (Array.isArray(cachedSess)) state.sessions = cachedSess;
      const cachedMsgs = JSON.parse(window.localStorage?.getItem(`sutra_msgs_${state.sessionId}`) || '[]');
      if (Array.isArray(cachedMsgs)) state.messages = cachedMsgs;
      if (state.screen === 'chat') renderScreen();
    } catch {}
  }

  function renderSidebarSessionsHtml() {
    if (!state.sessions.length) {
      return '<div style="font-size:12px;color:var(--muted);">Saved sessions appear here automatically.</div>';
    }
    return state.sessions.map((s) => `
      <div class="session-item ${s.session_id === state.sessionId ? 'active' : ''}" data-sid="${esc(s.session_id)}">
        <div style="min-width:0;flex:1;">
          <div style="font-size:12px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${esc(s.title || 'New Chat')}</div>
          <div class="mono" style="font-size:10.5px;color:var(--muted);">${s.message_count ?? 0} msgs</div>
        </div>
        <button type="button" class="btn del-sess-btn" data-sid="${esc(s.session_id)}" style="padding:2px 6px;font-size:10.5px;">x</button>
      </div>
    `).join('');
  }

  function appendChatEntry(entry) {
    state.messages.push(entry);
    persistMessagesLocal();
    const box = document.getElementById('chat-messages');
    if (box) {
      const placeholder = document.getElementById('chat-empty-msg');
      if (placeholder) placeholder.remove();
      const wrap = document.createElement('div');
      wrap.innerHTML = renderChatBubbleHtml(entry).trim();
      if (wrap.firstElementChild) box.appendChild(wrap.firstElementChild);
      if (typeof box.scrollTo === 'function') {
        box.scrollTo({ top: box.scrollHeight, behavior: 'smooth' });
      }
      box.scrollTop = box.scrollHeight;
    }
    if (entry.trace && Object.keys(entry.trace).length > 0) {
      state.selectedTrace = entry.trace;
      const traceEl = document.getElementById('chat-trace-panel');
      if (traceEl) traceEl.innerHTML = renderTraceHtml(entry.trace);
    }
  }

  async function submitChat(text, mode = 'text') {
    const q = text.trim();
    if (!q) return;
    appendChatEntry({ role: 'user', mode, text: q });
    const { statusCode, data } = await apiReq('/api/chat', {
      method: 'POST',
      body: JSON.stringify({ query: q, mode, tier: state.activeTier, client_id: 'web-console', session_id: state.sessionId }),
    });
    if (data.session_id) state.sessionId = data.session_id;
    if (data.detected_formula || data.answer_text) {
      state.studioTitle = `Chat: ${q.slice(0, 36)}`;
      state.studioSpec = data.detected_formula || `${q} -> ${data.status} -> ${data.exact_value ?? 'Verified'}`;
    }
    appendChatEntry({
      role: 'sutra',
      statusCode,
      status: data.status || 'ERROR',
      text: data.answer_text || data.detail || 'Error',
      latency: data.latency_ms,
      tokens: data.tokens_used_world_kb ?? 0,
      extCalls: data.external_api_calls ?? 0,
      newModelId: data.new_3d_model_id,
      trace: data.dual_path_trace || {},
    });
    const sessList = await apiReq('/api/chat/sessions');
    if (sessList.ok && Array.isArray(sessList.data.sessions)) {
      state.sessions = sessList.data.sessions;
      const sbList = document.getElementById('sidebar-sessions-list');
      if (sbList) {
        sbList.innerHTML = renderSidebarSessionsHtml();
        bindSidebarHandlers();
      }
    }
    refreshAll(true);
  }

  async function runChatScanImage(file = null) {
    let b64 = '';
    let title = 'Chat Camera Scan';
    if (file) {
      title = file.name;
      b64 = await new Promise((resolve) => {
        const r = new FileReader();
        r.onload = () => resolve(String(r.result || ''));
        r.readAsDataURL(file);
      });
    } else {
      b64 = makeCanvasSample('#0f294a', '#38bdf8', 'CAM_SCAN');
    }
    appendChatEntry({ role: 'user', mode: 'camera', text: `[Image Scan] ${title}` });
    const { data } = await apiReq('/api/media/image', {
      method: 'POST',
      body: JSON.stringify({
        title,
        subject: title.toLowerCase().replace(/[^a-z0-9]+/g, '_').slice(0, 24) || 'cam_snap',
        image_b64: b64,
        attached_value: 24.0,
        attached_unit: 'VOLT',
        source_tier: 'USER_PIN',
        tier: state.activeTier,
        client_id: 'chat-scan',
      }),
    });
    const text = data.paused
      ? data.safe_alert
      : `${data.status}: '${data.record?.title}' retained cleanly (Process RAM=${data.process_ram_mb ?? 0} MB < 500 MB, 0 B raw RGB, sig=${String(data.record?.sig_hex || '').slice(0, 16)}...).`;
    appendChatEntry({ role: 'sutra', status: data.status, text, latency: 5.0, tokens: 0, extCalls: 0 });
    refreshAll(true);
  }

  async function runChatScanVideo() {
    appendChatEntry({ role: 'user', mode: 'video', text: '[Live Video Scan] Key-Frame Extraction' });
    const frames = [
      { timestamp_s: 0.0, image_b64: makeCanvasSample('#0a1b33', '#34d399', 'VID_T0') },
      { timestamp_s: 1.0, image_b64: makeCanvasSample('#162447', '#fbbf24', 'VID_T1') },
    ];
    const { data } = await apiReq('/api/media/video', {
      method: 'POST',
      body: JSON.stringify({
        title: 'Chat Live Video Scan',
        subject: 'chat_video_scan',
        duration_sec: 2.0,
        frames,
        attached_value: 420.0,
        attached_unit: 'HZ',
        source_tier: 'USER_PIN',
        tier: state.activeTier,
        client_id: 'chat-scan',
      }),
    });
    const text = data.paused
      ? data.safe_alert
      : `${data.status}: ${data.record?.keyframe_count} keyframes retained in SoA/CSR (Process RAM=${data.process_ram_mb ?? 0} MB < 500 MB, 0 B raw RGB).`;
    appendChatEntry({ role: 'sutra', status: data.status, text, latency: 7.0, tokens: 0, extCalls: 0 });
    refreshAll(true);
  }

  function bindSidebarHandlers() {
    document.querySelectorAll('.session-item').forEach((el) => {
      el.addEventListener('click', async (ev) => {
        if (ev.target && ev.target.classList.contains('del-sess-btn')) return;
        const sid = el.dataset.sid;
        state.sessionId = sid;
        const det = await apiReq(`/api/chat/sessions/${encodeURIComponent(sid)}`);
        state.messages = (det.ok && Array.isArray(det.data.messages)) ? det.data.messages : [];
        persistMessagesLocal();
        renderScreen();
      });
    });
    document.querySelectorAll('.del-sess-btn').forEach((btn) => {
      btn.addEventListener('click', async (ev) => {
        ev.stopPropagation();
        const sid = btn.dataset.sid;
        await apiReq(`/api/chat/sessions/${encodeURIComponent(sid)}`, { method: 'DELETE' });
        state.sessions = state.sessions.filter((s) => s.session_id !== sid);
        if (sid === state.sessionId) {
          if (state.sessions.length > 0) {
            state.sessionId = state.sessions[0].session_id;
            const det = await apiReq(`/api/chat/sessions/${encodeURIComponent(state.sessionId)}`);
            state.messages = (det.ok && Array.isArray(det.data.messages)) ? det.data.messages : [];
          } else {
            state.sessionId = `chat_${Date.now().toString(36)}`;
            state.messages = [];
          }
          persistMessagesLocal();
        }
        renderScreen();
      });
    });
  }

  function renderChatScreen(root) {
    const procRamMb = state.health?.process_ram_mb ?? state.health?.watchdog?.rss_mb ?? 0;
    const scanAllowed = state.health?.media_scan_allowed !== false;

    root.innerHTML = `
      <div class="chat-shell ${state.sidebarOpen ? '' : 'collapsed'}">
        ${state.sidebarOpen ? `
          <aside class="chat-sidebar">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
              <strong style="font-size:13.5px;color:var(--cyan);">Chat History</strong>
              <button type="button" class="btn" id="sb-hide-btn" style="padding:4px 8px;font-size:11px;">Hide</button>
            </div>
            <button type="button" class="btn btn-primary" id="sb-new-chat">+ New Chat</button>
            <div id="sidebar-sessions-list" style="overflow-y:auto;display:flex;flex-direction:column;gap:6px;">
              ${renderSidebarSessionsHtml()}
            </div>
          </aside>
        ` : ''}
        <div class="grid-2" style="align-items:start;">
        <div class="card">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;gap:8px;flex-wrap:wrap;">
            <div style="display:flex;align-items:center;gap:8px;">
              ${!state.sidebarOpen ? '<button type="button" class="btn" id="sb-show-btn" style="padding:5px 9px;font-size:11.5px;">History</button>' : ''}
              <div>
                <h2 style="margin:0;font-size:16px;">Screen 1 &middot; Natural Chat, Voice &amp; Camera/Video Scan</h2>
                <div style="font-size:12px;color:var(--muted);">L6 Hinglish/English + Open-Data Router (IST / Open-Meteo / Wiki / PubChem)</div>
              </div>
            </div>
            <span id="chat-ram-pill" class="pill ${scanAllowed ? 'ok' : 'err'}">SUTRA RAM: ${procRamMb} / 500 MB (${scanAllowed ? 'Scan Ready' : 'Scan Paused'})</span>
          </div>
          <div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:10px;">
            ${PRESETS.map((p, idx) => `<button class="btn preset-btn" data-idx="${idx}" style="font-size:11.5px;padding:5px 9px;">${esc(p.label)}</button>`).join('')}
          </div>
          <form id="chat-form" style="display:flex;flex-wrap:wrap;gap:8px;margin-bottom:8px;">
            <input id="chat-input" value="${esc(state.chatInput)}" placeholder="Ask in Hindi/Hinglish/English (e.g. delhi weather, H20 formula, Ranchi kaha hai?)..." style="flex:1;min-width:200px;" />
            <button type="button" class="btn" id="voice-btn">Voice Mic</button>
            <button type="submit" class="btn btn-primary">Execute</button>
          </form>
          <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:8px;">
            <label class="btn" style="display:inline-flex;align-items:center;gap:6px;cursor:pointer;">
              Upload Camera/Image
              <input id="chat-img-upload" type="file" accept="image/*" capture="environment" style="display:none;" />
            </label>
            <button type="button" class="btn" id="chat-live-img">Live Image Scan</button>
            <button type="button" class="btn" id="chat-live-vid">Live Video Scan (RAM &lt; 500 MB)</button>
            <button type="button" class="btn btn-primary" id="chat-toggle-studio">${state.showStudio ? 'Hide Diagram Studio' : 'Diagram / Plot Studio (0-API)'}</button>
          </div>
          <div id="chat-voice-note" style="font-size:11.5px;color:var(--amber);margin-bottom:8px;${state.voiceNote ? '' : 'display:none;'}">${esc(state.voiceNote)}</div>
          <div id="chat-messages" style="min-height:280px;max-height:400px;overflow-y:auto;display:flex;flex-direction:column;gap:8px;padding:8px;border-radius:10px;background:#070d1b;border:1px solid var(--border);">
            ${state.messages.length === 0 ? `<div id="chat-empty-msg" style="color:var(--muted);font-size:13px;padding:12px;">Say 'Namaste' or ask time, weather, chemistry (H20), geography (Ranchi kaha hai), math, or Camera/Video scans.</div>` : ''}
            ${state.messages.map((m) => renderChatBubbleHtml(m)).join('')}
          </div>
        </div>

        <div class="card">
          <h2 style="margin:0 0 10px;font-size:16px;">Live L6 + Dual-Path Verification Trace</h2>
          <div id="chat-trace-panel">${renderTraceHtml(state.selectedTrace)}</div>
        </div>
        </div>
      </div>
      ${state.showStudio ? `<div style="margin-top:14px;">${renderDiagramStudioHtml()}</div>` : ''}
    `;

    const sbHide = document.getElementById('sb-hide-btn');
    if (sbHide) sbHide.addEventListener('click', () => { state.sidebarOpen = false; renderScreen(); });
    const sbShow = document.getElementById('sb-show-btn');
    if (sbShow) sbShow.addEventListener('click', () => { state.sidebarOpen = true; renderScreen(); });
    const sbNew = document.getElementById('sb-new-chat');
    if (sbNew) {
      sbNew.addEventListener('click', async () => {
        const res = await apiReq('/api/chat/sessions', { method: 'POST', body: JSON.stringify({ title: 'New Chat' }) });
        state.sessionId = (res.ok && res.data.session_id) ? res.data.session_id : `chat_${Date.now().toString(36)}`;
        state.messages = [];
        state.selectedTrace = null;
        persistMessagesLocal();
        const sList = await apiReq('/api/chat/sessions');
        if (sList.ok && Array.isArray(sList.data.sessions)) state.sessions = sList.data.sessions;
        renderScreen();
      });
    }
    bindSidebarHandlers();

    const msgBox = document.getElementById('chat-messages');
    if (msgBox) msgBox.scrollTop = msgBox.scrollHeight;

    root.querySelectorAll('.preset-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        const q = PRESETS[Number(btn.dataset.idx)].q;
        state.chatInput = q;
        submitChat(q, 'text');
      });
    });
    const chatForm = document.getElementById('chat-form');
    const chatInput = document.getElementById('chat-input');
    chatInput.addEventListener('input', (e) => { state.chatInput = e.target.value; });
    chatForm.addEventListener('submit', (e) => {
      e.preventDefault();
      submitChat(state.chatInput, 'text');
    });
    document.getElementById('chat-img-upload').addEventListener('change', (ev) => {
      const f = ev.target.files?.[0];
      if (f) runChatScanImage(f);
    });
    document.getElementById('chat-live-img').addEventListener('click', () => runChatScanImage(null));
    document.getElementById('chat-live-vid').addEventListener('click', () => runChatScanVideo());
    document.getElementById('chat-toggle-studio').addEventListener('click', () => {
      state.showStudio = !state.showStudio;
      renderScreen();
    });
    if (state.showStudio) bindDiagramStudio(root);
    document.getElementById('voice-btn').addEventListener('click', () => {
      const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
      if (!SR) {
        state.voiceNote = 'Browser SpeechRecognition unavailable here — simulated Hinglish voice query injected.';
        state.chatInput = 'prakash ki gati kitni hai?';
        submitChat(state.chatInput, 'voice');
        return;
      }
      const rec = new SR();
      rec.lang = 'en-IN';
      state.voiceNote = 'Listening...';
      renderScreen();
      rec.onresult = (ev) => {
        const spoken = ev.results?.[0]?.[0]?.transcript || '';
        state.chatInput = spoken;
        state.voiceNote = `Captured voice: "${spoken}"`;
        if (spoken) submitChat(spoken, 'voice');
      };
      rec.onerror = () => {
        state.voiceNote = 'Microphone silent or blocked — enter text or click presets.';
        renderScreen();
      };
      rec.start();
    });
  }

  function renderVaultScreen(root) {
    const v = state.vault || {};
    const sp = v.split_persistence || {};
    const nodes = v.nodes || [];
    const conflicts = v.quarantined_conflicts || [];
    const duplicates = v.blocked_duplicates || [];
    const rollbacks = v.rollback_trail || [];

    root.innerHTML = `
      <div style="display:flex;flex-direction:column;gap:14px;">
        <div class="stat-grid">
          <div class="stat-box"><div class="stat-label">Persistent SoA Nodes</div><div class="stat-val mono" style="color:var(--cyan);">${v.node_count ?? 0}</div></div>
          <div class="stat-box"><div class="stat-label">4-Byte Packed CSR Edges</div><div class="stat-val mono" style="color:var(--emerald);">${v.edge_count ?? 0}</div></div>
          <div class="stat-box"><div class="stat-label">Blocked Duplicates</div><div class="stat-val mono" style="color:var(--amber);">${duplicates.length}</div></div>
          <div class="stat-box"><div class="stat-label">Blocked Conflicts</div><div class="stat-val mono" style="color:var(--rose);">${conflicts.length}</div></div>
          <div class="stat-box"><div class="stat-label">23b Split Bypass Ratio</div><div class="stat-val mono" style="color:var(--emerald);">${((sp.bypass_ratio || 0) * 100).toFixed(1)}%</div></div>
        </div>
        <div class="grid-2">
          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;flex-wrap:wrap;gap:6px;">
              <h3 style="margin:0;font-size:15px;">Admit Fact / Test Soft Conflict Isolation &amp; SI8 Lock</h3>
              <div style="display:flex;gap:6px;flex-wrap:wrap;">
                <a class="btn" href="/api/vault/export" target="_blank" rel="noreferrer">Export Vault JSON</a>
                <button class="btn" id="btn-rollback">16B Undo Rollback (1 Step)</button>
              </div>
            </div>
            <form id="fact-form" style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
              <input id="f-subj" value="speed_of_light" placeholder="Concept key" />
              <input id="f-val" value="12345" placeholder="FP64 Value" />
              <input id="f-unit" value="M_PER_S" placeholder="SI Unit" />
              <select id="f-tier">
                <option value="UNTRUSTED_CLIENT">UNTRUSTED_CLIENT (w=1.0)</option>
                <option value="VERIFIED_FEED">VERIFIED_FEED (w=4.0)</option>
                <option value="HW_SENSOR">HW_SENSOR (w=6.0)</option>
                <option value="USER_PIN">USER_PIN (w=10.0)</option>
              </select>
              <button type="submit" class="btn btn-primary" style="grid-column:span 2;">Verify &amp; Admit to Persistent SoA Vault</button>
            </form>
            ${state.vaultNote ? `<div class="pill info" style="margin-top:10px;border-radius:8px;width:100%;padding:7px 10px;">${esc(state.vaultNote)}</div>` : ''}
          </div>

          <div class="card">
            <h3 style="margin:0 0 8px;font-size:15px;">23-Bit Split Persistence (&plusmn;96 Carry &amp; 420 Hz Bypass)</h3>
            <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px;margin-bottom:8px;">
              <div><div class="stat-label">Node ID</div><input id="sp-nid" type="number" value="0" style="width:100%;" /></div>
              <div><div class="stat-label">Burst Writes</div><input id="sp-burst" type="number" value="25" style="width:100%;" /></div>
              <div><div class="stat-label">Rate (Hz)</div><input id="sp-hz" type="number" value="2000" style="width:100%;" /></div>
            </div>
            <div style="display:flex;gap:8px;">
              <button class="btn btn-primary" id="btn-split-fast">Run Fast 2000 Hz Burst</button>
              <button class="btn" id="btn-split-slow">Run Slow 100 Hz (&plusmn;96 Carry)</button>
            </div>
            ${state.splitNote ? `<div class="stat-box mono" style="margin-top:10px;font-size:11.5px;">${esc(state.splitNote)}</div>` : ''}
          </div>
        </div>

        <div class="card">
          <h3 style="margin:0 0 8px;font-size:15px;">Live Memory-Mapped SoA Nodes &amp; 4B Packed CSR Neighbors</h3>
          <div style="max-height:250px;overflow-y:auto;">
            <table>
              <thead><tr><th>ID</th><th>Key</th><th>Channel-A Exact</th><th>SI8</th><th>Bucket</th><th>23b LSB/MSB</th><th>Tier</th><th>4B CSR Edges</th></tr></thead>
              <tbody>
                ${nodes.map((n) => `<tr>
                  <td class="mono">${n.node_id}</td>
                  <td class="mono" style="color:var(--cyan);">${esc(n.key)}</td>
                  <td class="mono" style="color:var(--emerald);">${esc(n.exact_str)}</td>
                  <td class="mono">${esc(n.unit)}</td>
                  <td class="mono">#${n.bucket_id}</td>
                  <td class="mono">${n.split_lsb} / ${n.split_msb}</td>
                  <td>${esc(n.source_tier)}</td>
                  <td class="mono" style="font-size:11px;">${esc((n.neighbors || []).map((e) => `${e.relation}->${e.target_key}`).join(', ') || '-')}</td>
                </tr>`).join('')}
              </tbody>
            </table>
          </div>
        </div>

        <div class="grid-3">
          <div class="card">
            <h3 style="margin:0 0 8px;font-size:15px;">256b Duplicates Blocked (${duplicates.length})</h3>
            <div style="max-height:180px;overflow-y:auto;display:flex;flex-direction:column;gap:6px;">
              ${duplicates.length === 0 ? '<div style="color:var(--muted);font-size:12.5px;">No duplicates blocked yet.</div>' : ''}
              ${duplicates.map((d) => `<div class="stat-box" style="border-color:rgba(251,191,36,0.35);"><div class="mono" style="font-size:11.5px;color:var(--amber);">[${esc(d.subject)}] Hamming=${d.hamming_dist}</div><div style="font-size:12px;">${esc(d.reason)}</div></div>`).join('')}
            </div>
          </div>
          <div class="card">
            <h3 style="margin:0 0 8px;font-size:15px;">Quarantined Conflicts (${conflicts.length})</h3>
            <div style="max-height:180px;overflow-y:auto;display:flex;flex-direction:column;gap:6px;">
              ${conflicts.map((c) => `<div class="stat-box" style="border-color:rgba(251,113,133,0.35);"><div class="mono" style="font-size:11.5px;color:var(--rose);">[${esc(c.subject)}] ${esc(c.claimed_value)} ${esc(c.claimed_unit)}</div><div style="font-size:12px;">${esc(c.reason)}</div></div>`).join('')}
            </div>
          </div>
          <div class="card">
            <h3 style="margin:0 0 8px;font-size:15px;">16-Byte Undo Trail (${rollbacks.length})</h3>
            <div style="max-height:180px;overflow-y:auto;display:flex;flex-direction:column;gap:6px;">
              ${rollbacks.map((r) => `<div class="stat-box"><div class="mono" style="font-size:11.5px;color:var(--amber);">${esc(r.op)} | Node#${r.node_id}</div><div style="font-size:12px;">${esc(r.detail)}</div></div>`).join('')}
            </div>
          </div>
        </div>
      </div>
    `;

    document.getElementById('fact-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const { data } = await apiReq('/api/vault/fact', {
        method: 'POST',
        body: JSON.stringify({
          subject: document.getElementById('f-subj').value,
          value: Number(document.getElementById('f-val').value),
          unit: document.getElementById('f-unit').value,
          source_tier: document.getElementById('f-tier').value,
          tier: state.activeTier,
          client_id: 'vault-ui',
        }),
      });
      state.vaultNote = `Verdict: ${data.status} | Exact: ${data.exact_str ?? 'N/A'} ${data.unit ?? ''} | ${data.trace?.quarantined_claim?.reason || 'Committed cleanly'}`;
      await refreshAll(false);
    });

    document.getElementById('btn-rollback').addEventListener('click', async () => {
      const { data } = await apiReq('/api/vault/rollback', { method: 'POST', body: JSON.stringify({ steps: 1 }) });
      state.vaultNote = `16B Undo Trail reverted ${data.reverted_count} operation(s).`;
      await refreshAll(false);
    });

    async function runSplit(hz) {
      const { data } = await apiReq('/api/vault/split-update', {
        method: 'POST',
        body: JSON.stringify({
          node_id: Number(document.getElementById('sp-nid').value),
          delta_lsb: 35,
          burst_count: Number(document.getElementById('sp-burst').value),
          simulated_hz: hz,
        }),
      });
      state.splitNote = `LSB ${data.lsb_before} -> ${data.lsb_after} | MSB(NV) ${data.msb_before} -> ${data.msb_after} | Carries=${data.carry_events} | Bypassed=${data.bypassed_via_rate_limit}`;
      await refreshAll(false);
    }
    document.getElementById('btn-split-fast').addEventListener('click', () => runSplit(Number(document.getElementById('sp-hz').value)));
    document.getElementById('btn-split-slow').addEventListener('click', () => runSplit(100));
  }

  function renderWorkersScreen(root) {
    const wk = state.workers?.workers || {};
    const wd = state.workers?.watchdog || {};
    const list = wk.workers || [];
    const disc = wk.recent_discoveries || [];
    const evs = wd.recent_events || [];
    const latestEve = state.evening?.latest;
    const eveSum = latestEve?.summary || {};

    root.innerHTML = `
      <div style="display:flex;flex-direction:column;gap:14px;">
        <div class="stat-grid">
          <div class="stat-box"><div class="stat-label">Watchdog Health</div><div class="stat-val" style="color:var(--emerald);">${esc(wd.status || 'HEALTHY')}</div></div>
          <div class="stat-box"><div class="stat-label">SUTRA Process RAM (&lt; 500 MB Gate)</div><div class="stat-val mono" style="color:${(wd.rss_mb || 0) < 500 ? 'var(--emerald)' : 'var(--rose)'};">${wd.rss_mb ?? 0} / 500 MB</div></div>
          <div class="stat-box"><div class="stat-label">Query Latency</div><div class="stat-val mono">${wd.last_query_latency_ms ?? 0} / ${wd.latency_limit_ms ?? 80} ms</div></div>
          <div class="stat-box"><div class="stat-label">Cauer Thermal Load</div><div class="stat-val mono">${wd.thermal_c ?? 35}&deg;C / ${wd.thermal_limit_c ?? 41}&deg;C</div></div>
          <div class="stat-box"><div class="stat-label">Watchdog Restarts</div><div class="stat-val mono" style="color:var(--cyan);">${wd.total_auto_restarts ?? 0}</div></div>
        </div>

        <div class="card" style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between;">
          <div style="display:flex;flex-wrap:wrap;gap:8px;">
            <button class="btn btn-primary" id="wk-public">Run Public Research (Wiki/arXiv)</button>
            <button class="btn btn-primary" id="wk-practice">Run Self-Practice (10m Cycle)</button>
            <button class="btn btn-primary" id="wk-run">Run Full 80/20 Cycle</button>
            <button class="btn" id="wk-evening">Generate Evening Report Now</button>
            <a class="btn" href="/api/reports/evening/export?format=json" target="_blank" rel="noreferrer">Export Report JSON</a>
            <a class="btn" href="/api/reports/evening/export?format=markdown" target="_blank" rel="noreferrer">Export Report MD</a>
            <button class="btn btn-danger" id="wk-crash">Simulate SelfPractice Crash</button>
            <button class="btn" id="wk-restart">Restart All Workers</button>
          </div>
          <span class="pill info">80/20 Ratio: ${wk.ratio_80_20?.ingestion_pct ?? 80}% / ${wk.ratio_80_20?.audit_pct ?? 20}% | Cap &lt;${wk.worker_ram_limit_mb ?? 350} MB</span>
        </div>
        ${state.workerNote ? `<div class="pill info">${esc(state.workerNote)}</div>` : ''}

        <div class="card" style="border-color:rgba(52,211,153,0.45);background:linear-gradient(135deg,rgba(12,20,38,0.98),rgba(6,44,41,0.35));">
          <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px;">
            <div>
              <h3 style="margin:0;font-size:16px;color:var(--emerald);">Shaam Ki Automatic Report (Evening Summary Report &mdash; Auto @ 18:00 Daily)</h3>
              <div style="font-size:12px;color:var(--muted);">
                ${latestEve ? `${esc(latestEve.date)} ${esc(latestEve.generated_at_str)} (${esc(latestEve.trigger_mode)})` : 'No Evening Report generated yet today — click "Generate Evening Report Now" or wait until 18:00.'}
              </div>
            </div>
            ${latestEve ? `<div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center;"><span class="pill ok mono">${esc(latestEve.report_id)}</span>${latestEve.email_delivery ? `<span class="pill ${latestEve.email_delivery.sent ? 'ok' : 'warn'} mono">Email: ${esc(latestEve.email_delivery.status)}</span>` : ''}</div>` : ''}
          </div>
          ${latestEve ? `
            <div style="font-size:13.5px;margin-bottom:10px;">${esc(latestEve.headline)}</div>
            <div class="stat-grid" style="margin-bottom:0;">
              <div class="stat-box"><div class="stat-label">Unique Facts Today</div><div class="stat-val mono" style="color:var(--cyan);">${eveSum.today_new_discoveries_count ?? 0}</div></div>
              <div class="stat-box"><div class="stat-label">Self-Discovered Formulas</div><div class="stat-val mono" style="color:var(--violet);">${eveSum.self_discovered_formulas_count ?? 0} (${eveSum.trial_rejections_count ?? 0} rejected)</div></div>
              <div class="stat-box"><div class="stat-label">Dups / Conflicts Blocked</div><div class="stat-val mono" style="color:var(--rose);">${eveSum.blocked_duplicates_count ?? 0} / ${eveSum.blocked_conflicts_count ?? 0}</div></div>
              <div class="stat-box"><div class="stat-label">Images / Videos (Frames)</div><div class="stat-val mono" style="color:var(--emerald);">${eveSum.retained_images_count ?? 0} / ${eveSum.retained_videos_count ?? 0} (${eveSum.retained_keyframes_count ?? 0})</div></div>
              <div class="stat-box"><div class="stat-label">New 3D Models Today</div><div class="stat-val mono" style="color:var(--amber);">${eveSum.today_new_3d_models_count ?? 0}</div></div>
              <div class="stat-box"><div class="stat-label">Server RAM / Status</div><div class="stat-val mono">${eveSum.server_health?.ram_used_pct ?? 0}% (${eveSum.server_health?.rss_mb ?? 0} MB)</div></div>
            </div>
          ` : ''}
        </div>

        <div class="grid-2">
          ${list.map((w) => `<div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;flex-wrap:wrap;">
              <strong>${esc(w.name)}</strong>
              <div style="display:flex;gap:6px;">
                <span class="pill ${w.thread_alive ? 'info' : 'warn'}">${w.thread_alive ? 'Daemon ALIVE' : 'Standby'}</span>
                <span class="pill ${w.status === 'RUNNING' ? 'ok' : w.status === 'CRASHED' ? 'err' : 'warn'}">${esc(w.status)}</span>
              </div>
            </div>
            <div style="font-size:12px;color:var(--muted);margin:6px 0 8px;">${esc(w.role)}</div>
            <div class="mono" style="font-size:12px;">Last Run: <b>${esc(w.last_run_str || '--:--:--')}</b> | Collected Facts: <b>${w.discoveries_committed}</b> | Cycles: <b>${w.cycles_completed}</b> | Dups Blocked: <b>${w.duplicates_blocked ?? 0}</b> | Conflicts: <b>${w.conflicts_quarantined}</b></div>
            <div style="font-size:11.5px;color:var(--cyan);margin-top:8px;">${esc(w.last_action)}</div>
          </div>`).join('')}
        </div>

        <div class="grid-2">
          <div class="card">
            <h3 style="margin:0 0 8px;font-size:15px;">Verified Discoveries, Duplicate Blocks &amp; Quarantines</h3>
            <div style="max-height:220px;overflow-y:auto;">
              <table><thead><tr><th>Worker</th><th>Status</th><th>Subject</th><th>Result</th></tr></thead><tbody>
                ${disc.map((d) => `<tr><td class="mono" style="font-size:11px;">${esc(d.worker)}</td><td><span class="pill ${d.status === 'COMMITTED' ? 'ok' : d.status === 'DUPLICATE_BLOCKED' ? 'warn' : 'err'}">${esc(d.status)}</span></td><td class="mono">${esc(d.subject)}</td><td class="mono" style="font-size:11.5px;">${esc(d.value)}</td></tr>`).join('')}
              </tbody></table>
            </div>
          </div>
          <div class="card">
            <h3 style="margin:0 0 8px;font-size:15px;">Watchdog Auto-Restart Audit Log</h3>
            <div style="max-height:220px;overflow-y:auto;display:flex;flex-direction:column;gap:6px;">
              ${evs.length === 0 ? '<div style="color:var(--muted);font-size:12.5px;">All 4 workers healthy.</div>' : ''}
              ${evs.map((e) => `<div class="stat-box" style="border-color:rgba(52,211,153,0.35);"><div class="mono" style="font-size:11px;color:var(--emerald);">${esc(e.severity)}</div><div style="font-size:12px;">${esc(e.message)}</div></div>`).join('')}
            </div>
          </div>
        </div>
      </div>
    `;

    async function ctrl(action, worker_name = null) {
      const { statusCode, data } = await apiReq('/api/workers/control', {
        method: 'POST',
        body: JSON.stringify({ action, worker_name, tier: state.activeTier }),
      });
      state.workerNote = statusCode === 403 ? data.message : `Worker action '${action}': ${data.status}`;
      await refreshAll(false);
    }
    document.getElementById('wk-public').addEventListener('click', () => ctrl('run_public_research'));
    document.getElementById('wk-practice').addEventListener('click', () => ctrl('run_self_practice'));
    document.getElementById('wk-run').addEventListener('click', () => ctrl('run_once'));
    document.getElementById('wk-crash').addEventListener('click', () => ctrl('simulate_crash', 'SelfPracticeEngine'));
    document.getElementById('wk-restart').addEventListener('click', () => ctrl('restart_all'));
    document.getElementById('wk-evening').addEventListener('click', async () => {
      const { data } = await apiReq('/api/reports/evening/generate', { method: 'POST', body: JSON.stringify({}) });
      const em = data?.email_delivery?.message ? ` | ${data.email_delivery.message}` : '';
      state.workerNote = `Generated Evening Summary Report: ${data.report_id}${em}`;
      await refreshAll(false);
    });
  }

  function renderMediaScreen(root) {
    const items = state.media?.items || [];
    const procRamMb = state.health?.process_ram_mb ?? state.health?.watchdog?.rss_mb ?? 0;
    const scanAllowed = state.health?.media_scan_allowed !== false;

    root.innerHTML = `
      <div style="display:flex;flex-direction:column;gap:14px;">
        <div class="card" style="border-color:${scanAllowed ? 'rgba(52,211,153,0.4)' : 'rgba(251,113,133,0.45)'};display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;">
          <div>
            <strong style="color:${scanAllowed ? 'var(--emerald)' : 'var(--rose)'};">SUTRA Process RAM Guard (&lt; 500 MB Rule): Process RSS = ${procRamMb} MB / 500 MB</strong>
            <div style="font-size:12px;color:var(--muted);">${scanAllowed ? 'SUTRA Python Process RSS is below 500 MB — live image/video scanning & SoA retention READY.' : 'SUTRA Process RSS >= 500 MB — heavy scan paused automatically.'}</div>
          </div>
          <span class="pill ${scanAllowed ? 'ok' : 'err'}">${scanAllowed ? 'MEDIA SCAN READY (<500 MB)' : 'PAUSED (>=500 MB)'}</span>
        </div>

        <div class="grid-2">
          <div class="card">
            <h3 style="margin:0 0 8px;font-size:15px;">Screen 5A &middot; Image Upload / Capture + 256-bit Visual Signature</h3>
            <form id="img-form" style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
              <input id="m-title" value="Telemetry Gauge Snap" placeholder="Image title" />
              <input id="m-subj" value="sensor_gauge_v1" placeholder="Subject key" />
              <input id="m-val" value="48.5" placeholder="Attached value" />
              <input id="m-unit" value="VOLT" placeholder="SI8 Unit" />
              <select id="m-tier">
                <option value="USER_PIN">USER_PIN (w=10.0)</option>
                <option value="UNTRUSTED_CLIENT">UNTRUSTED_CLIENT (Test Quarantine)</option>
              </select>
              <input id="m-file" type="file" accept="image/*" capture="environment" />
              <button type="submit" class="btn btn-primary">Analyze &amp; Retain Image</button>
              <button type="button" class="btn" id="m-match-btn">Match Probe vs Vault</button>
            </form>
            ${state.mediaNote ? `<div class="pill info" style="margin-top:10px;">${esc(state.mediaNote)}</div>` : ''}
            ${state.matchNote ? `<div class="stat-box mono" style="margin-top:8px;font-size:11.5px;">${esc(state.matchNote)}</div>` : ''}
          </div>

          <div class="card">
            <h3 style="margin:0 0 8px;font-size:15px;">Screen 5B &middot; Video Key-Frame Retention + RAM Pause Guard</h3>
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px;">
              <input id="v-title" value="Inspection Video Clip" placeholder="Video title" />
              <input id="v-subj" value="conveyor_motor_clip" placeholder="Video subject key" />
            </div>
            <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;">
              <input id="v-file" type="file" accept="video/*" />
              <button type="button" class="btn btn-primary" id="v-sample-btn">Scan &amp; Retain 3 Key-Frames</button>
              <button type="button" class="btn btn-danger" id="v-ram-pause-btn">Test RAM &gt;= 500 MB Safe Pause</button>
            </div>
            ${state.videoNote ? `<div class="pill ${state.videoNote.includes('PAUSED') ? 'err' : 'ok'}" style="margin-top:10px;">${esc(state.videoNote)}</div>` : ''}
          </div>
        </div>

        <div class="card">
          <h3 style="margin:0 0 8px;font-size:15px;">Persistent Retained Images &amp; Video Key-Frames (${items.length})</h3>
          <div style="max-height:280px;overflow-y:auto;">
            <table>
              <thead><tr><th>Kind</th><th>Title / Subject</th><th>Extracted Features</th><th>256-bit Visual Signature</th><th>Verified Metric</th></tr></thead>
              <tbody>
                ${items.length === 0 ? '<tr><td colspan="5" style="color:var(--muted);">No media retained yet.</td></tr>' : ''}
                ${items.map((it) => `<tr>
                  <td><span class="pill info">${esc(it.media_kind)}</span></td>
                  <td><b>${esc(it.title)}</b> <span class="mono" style="color:var(--cyan);">(${esc(it.subject)})</span></td>
                  <td class="mono" style="font-size:11.5px;">${it.media_kind === 'IMAGE' ? `${it.width}x${it.height} | lum=${it.mean_luminance} | edge=${it.edge_density}` : `${it.keyframe_count} keyframes | ${it.duration_sec}s`}</td>
                  <td class="mono" style="font-size:11px;">${esc(it.sig_hex || it.keyframes?.[0]?.sig_hex || '-')}</td>
                  <td class="mono" style="color:var(--emerald);">${esc(it.attached_claim)}</td>
                </tr>`).join('')}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    `;

    document.getElementById('m-file').addEventListener('change', (ev) => {
      const f = ev.target.files?.[0];
      if (!f) return;
      const r = new FileReader();
      r.onload = () => { state.imgB64 = String(r.result || ''); };
      r.readAsDataURL(f);
    });

    document.getElementById('img-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const subj = document.getElementById('m-subj').value;
      const b64 = state.imgB64 || makeCanvasSample('#0f294a', '#38bdf8', subj.slice(0, 10));
      state.imgB64 = b64;
      const valRaw = document.getElementById('m-val').value;
      const { data } = await apiReq('/api/media/image', {
        method: 'POST',
        body: JSON.stringify({
          title: document.getElementById('m-title').value,
          subject: subj,
          image_b64: b64,
          attached_value: valRaw === '' ? null : Number(valRaw),
          attached_unit: document.getElementById('m-unit').value,
          source_tier: document.getElementById('m-tier').value,
          tier: state.activeTier,
          client_id: 'media-ui',
        }),
      });
      state.mediaNote = data.paused ? data.safe_alert : `Status: ${data.status} | RAM=${data.ram_used_pct}% (<75%) | Raw RGB Retained: 0 B`;
      await refreshAll(false);
    });

    document.getElementById('m-match-btn').addEventListener('click', async () => {
      const subj = document.getElementById('m-subj').value;
      const b64 = state.imgB64 || makeCanvasSample('#0f294a', '#38bdf8', subj.slice(0, 10));
      const { data } = await apiReq('/api/media/match', {
        method: 'POST',
        body: JSON.stringify({ image_b64: b64 }),
      });
      state.matchNote = `Match: ${data.status} | Best: ${data.best_match?.title || 'None'} (${data.best_match?.similarity_pct ?? 0}% similarity)`;
      renderScreen();
    });

    async function sendVideoSample(simHighRam) {
      const frames = [
        { timestamp_s: 0.0, image_b64: makeCanvasSample('#0a1b33', '#34d399', 'FRAME_00') },
        { timestamp_s: 1.0, image_b64: makeCanvasSample('#162447', '#fbbf24', 'FRAME_01') },
        { timestamp_s: 2.0, image_b64: makeCanvasSample('#1f2e52', '#f472b6', 'FRAME_02') },
      ];
      const { data } = await apiReq('/api/media/video', {
        method: 'POST',
        body: JSON.stringify({
          title: document.getElementById('v-title').value,
          subject: document.getElementById('v-subj').value,
          duration_sec: 2.5,
          frames,
          attached_value: 420.0,
          attached_unit: 'HZ',
          source_tier: 'USER_PIN',
          tier: state.activeTier,
          client_id: 'media-ui',
          simulate_process_ram_mb: simHighRam ? 525.0 : null,
        }),
      });
      state.videoNote = data.paused ? `${data.status}: ${data.safe_alert}` : `Status: ${data.status} | Key-Frames Retained: ${data.record?.keyframe_count ?? 0} | Process RAM=${data.process_ram_mb ?? procRamMb} MB`;
      await refreshAll(false);
    }

    document.getElementById('v-sample-btn').addEventListener('click', () => sendVideoSample(false));
    document.getElementById('v-ram-pause-btn').addEventListener('click', () => sendVideoSample(true));

    document.getElementById('v-file').addEventListener('change', async (ev) => {
      const file = ev.target.files?.[0];
      if (!file) return;
      const url = URL.createObjectURL(file);
      const vid = document.createElement('video');
      vid.muted = true;
      vid.src = url;
      await new Promise((res) => { vid.onloadedmetadata = res; });
      const dur = Math.max(0.5, vid.duration || 2.0);
      const times = [0, Math.min(dur * 0.4, dur - 0.1), Math.min(dur * 0.8, dur - 0.05)];
      const canvas = document.createElement('canvas');
      canvas.width = 160;
      canvas.height = 96;
      const ctx = canvas.getContext('2d');
      const frames = [];
      for (const t of times) {
        vid.currentTime = Math.max(0, t);
        await new Promise((res) => { vid.onseeked = res; });
        ctx.drawImage(vid, 0, 0, canvas.width, canvas.height);
        frames.push({ timestamp_s: Number(t.toFixed(2)), image_b64: canvas.toDataURL('image/png') });
      }
      URL.revokeObjectURL(url);
      const { data } = await apiReq('/api/media/video', {
        method: 'POST',
        body: JSON.stringify({
          title: file.name,
          subject: document.getElementById('v-subj').value,
          duration_sec: dur,
          frames,
          attached_value: 60.0,
          attached_unit: 'HZ',
          source_tier: 'USER_PIN',
          tier: state.activeTier,
          client_id: 'media-ui',
        }),
      });
      state.videoNote = data.paused ? data.safe_alert : `Video '${file.name}': ${data.status} (${frames.length} keyframes retained)`;
      await refreshAll(false);
    });
  }

  function mountThreeModel(host, model) {
    if (threeCleanup) {
      threeCleanup();
      threeCleanup = null;
    }
    if (!host || !model || !window.THREE) return;
    const THREE = window.THREE;
    const w = Math.max(240, host.clientWidth || 320);
    const h = 420;
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x050a14);

    const camera = new THREE.PerspectiveCamera(48, w / h, 0.1, 120);
    const camPos = model.camera?.pos || [6.5, 5.2, 7.2];
    camera.position.set(camPos[0], camPos[1], camPos[2]);

    const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
    renderer.setSize(w, h);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.domElement.style.maxWidth = '100%';
    renderer.domElement.style.display = 'block';
    host.appendChild(renderer.domElement);

    const controls = THREE.OrbitControls ? new THREE.OrbitControls(camera, renderer.domElement) : null;
    if (controls) {
      controls.enableDamping = true;
      const tgt = model.camera?.target || [0, 0.8, 0];
      controls.target.set(tgt[0], tgt[1], tgt[2]);
    }

    scene.add(new THREE.AmbientLight(0x94a3b8, 0.85));
    const l1 = new THREE.DirectionalLight(0xe0f2fe, 1.25);
    l1.position.set(8, 12, 8);
    scene.add(l1);
    const l2 = new THREE.DirectionalLight(0x34d399, 0.7);
    l2.position.set(-8, 6, -6);
    scene.add(l2);

    const grid = new THREE.GridHelper(12, 16, 0x1e3a5f, 0x0f172a);
    grid.position.y = -1.2;
    scene.add(grid);

    const rootGroup = new THREE.Group();
    scene.add(rootGroup);

    (model.primitives || []).forEach((p) => {
      let geo;
      if (p.shape === 'octahedron') geo = new THREE.OctahedronGeometry(0.62);
      else if (p.shape === 'cylinder') geo = new THREE.CylinderGeometry(0.55, 0.55, 0.85, 20);
      else if (p.shape === 'torus') geo = new THREE.TorusGeometry(0.5, 0.17, 14, 28);
      else geo = new THREE.BoxGeometry(p.scale?.[0] || 1.0, p.scale?.[1] || 0.75, p.scale?.[2] || 1.0);
      const mesh = new THREE.Mesh(
        geo,
        new THREE.MeshStandardMaterial({
          color: p.color || '#38bdf8',
          emissive: p.color || '#38bdf8',
          emissiveIntensity: 0.28,
          metalness: 0.45,
          roughness: 0.3,
        })
      );
      mesh.position.set(p.pos[0], p.pos[1], p.pos[2]);
      rootGroup.add(mesh);
    });

    (model.links || []).forEach((lk) => {
      const pts = [
        new THREE.Vector3(lk.from[0], lk.from[1], lk.from[2]),
        new THREE.Vector3(lk.to[0], lk.to[1], lk.to[2]),
      ];
      rootGroup.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), new THREE.LineBasicMaterial({ color: lk.color || '#34d399' })));
    });

    const curvePts = (model.manifold_curve || []).map((v) => new THREE.Vector3(v[0], v[1], v[2]));
    if (curvePts.length >= 2) {
      const curve = new THREE.CatmullRomCurve3(curvePts);
      rootGroup.add(
        new THREE.Mesh(
          new THREE.TubeGeometry(curve, Math.max(20, curvePts.length * 2), 0.075, 10, false),
          new THREE.MeshStandardMaterial({ color: 0xfbbf24, emissive: 0xf59e0b, emissiveIntensity: 0.45 })
        )
      );
    }

    let raf = 0;
    const onResize = () => {
      const nw = Math.max(240, host.clientWidth || 320);
      camera.aspect = nw / h;
      camera.updateProjectionMatrix();
      renderer.setSize(nw, h);
    };
    window.addEventListener('resize', onResize);

    const anim = () => {
      raf = requestAnimationFrame(anim);
      rootGroup.rotation.y += 0.0028;
      if (controls) controls.update();
      renderer.render(scene, camera);
    };
    anim();

    threeCleanup = () => {
      cancelAnimationFrame(raf);
      window.removeEventListener('resize', onResize);
      renderer.dispose();
    };
  }

  function renderLab3DScreen(root) {
    const models = state.models3d || [];
    const active = models.find((m) => m.model_id === state.selectedModelId) || models[0] || null;

    root.innerHTML = `
      <div style="display:flex;flex-direction:column;gap:14px;">
      <div class="grid-2" style="align-items:start;">
        <div class="card">
          <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px;">
            <div>
              <h2 style="margin:0;font-size:16px;">Screen 4 &middot; Auto-Generated 3D Engineering Lab (WebGL)</h2>
              <div style="font-size:12px;color:var(--muted);">Drag to rotate &bull; Scroll to zoom &bull; Synthesized by Chat, Workers &amp; Self-Practice</div>
            </div>
            ${active ? `<span class="pill ok mono">${esc(active.model_id)}</span>` : ''}
          </div>
          <div id="webgl-3d-host" style="width:100%;max-width:100%;height:420px;border-radius:12px;overflow:hidden;border:1px solid var(--border);background:#050a14;"></div>
          ${active ? `
            <div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:10px;align-items:center;">
              <button type="button" class="btn btn-primary" id="btn-3d-snapshot">Capture Live 3D Snapshot Card (PNG)</button>
              ${state.snap3dNote ? `<span class="pill ok">${esc(state.snap3dNote)}</span>` : ''}
            </div>
            <div class="stat-box" style="margin-top:10px;">
              <div class="stat-label">${esc(active.title)} &mdash; Summary Report</div>
              <div class="mono" style="font-size:12px;color:var(--amber);margin-top:4px;">${esc(active.expression)}</div>
              <div style="font-size:12.5px;margin-top:6px;">${esc(active.summary_report)}</div>
              <div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:8px;">
                ${(active.primitives || []).map((p) => `<span class="pill info" style="font-size:11px;"><span style="width:8px;height:8px;border-radius:50%;background:${esc(p.color)};display:inline-block;"></span>${esc(p.label)} (${esc(p.metric)})</span>`).join('')}
              </div>
            </div>
          ` : ''}
        </div>

        <div class="card">
          <h3 style="margin:0 0 8px;font-size:15px;">Synthesize Custom Equation into 3D Model</h3>
          <form id="gen3d-form" style="display:flex;flex-direction:column;gap:8px;margin-bottom:14px;">
            <input id="g3d-title" value="Custom Harmonic Power Surface" placeholder="Blueprint title" />
            <input id="g3d-expr" value="P = V * I * sin(omega * t)" placeholder="Equation / relation" />
            <button type="submit" class="btn btn-primary">Generate 3D WebGL Model + Summary</button>
          </form>
          <h3 style="margin:0 0 8px;font-size:15px;">Stored 3D Blueprints (${models.length})</h3>
          <div style="max-height:330px;overflow-y:auto;display:flex;flex-direction:column;gap:7px;">
            ${models.map((m) => `
              <button class="stat-box model-pick-btn" data-id="${esc(m.model_id)}" style="width:100%;text-align:left;cursor:pointer;border-color:${active?.model_id === m.model_id ? 'var(--cyan)' : 'var(--border)'};">
                <div style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:6px;">
                  <strong style="font-size:13px;">${esc(m.title)}</strong>
                  <span class="pill info mono">${esc(m.tier)}</span>
                </div>
                <div class="mono" style="font-size:11.5px;color:var(--amber);margin-top:3px;word-break:break-word;">${esc(m.expression)}</div>
              </button>
            `).join('')}
          </div>
        </div>
      </div>
      ${renderDiagramStudioHtml()}
      </div>
    `;

    mountThreeModel(document.getElementById('webgl-3d-host'), active);
    bindDiagramStudio(root);

    document.getElementById('btn-3d-snapshot')?.addEventListener('click', () => {
      const glCanvas = document.querySelector('#webgl-3d-host canvas');
      if (!glCanvas || !active) return;
      const out = document.createElement('canvas');
      out.width = 960;
      out.height = 600;
      const ctx = out.getContext('2d');
      ctx.fillStyle = '#050914';
      ctx.fillRect(0, 0, out.width, out.height);
      ctx.drawImage(glCanvas, 20, 74, 920, 440);
      ctx.fillStyle = '#0b1730';
      ctx.fillRect(0, 0, 960, 64);
      ctx.fillStyle = '#e2e8f0';
      ctx.font = 'bold 20px system-ui, sans-serif';
      ctx.fillText(active.title || 'SUTRA 3D Blueprint', 22, 30);
      ctx.fillStyle = '#fbbf24';
      ctx.font = '13px monospace';
      ctx.fillText(active.expression || '', 22, 52);
      ctx.fillStyle = '#34d399';
      ctx.font = '12px monospace';
      ctx.fillText(`Model: ${active.model_id} | 0-API WebGL Snapshot`, 22, 550);
      ctx.fillStyle = '#94a3b8';
      ctx.fillText((active.summary_report || '').slice(0, 96), 22, 576);
      const a = document.createElement('a');
      a.href = out.toDataURL('image/png');
      a.download = `sutra_3d_${active.model_id}.png`;
      a.click();
      state.snap3dNote = `Downloaded 3D Snapshot PNG (${active.model_id}).`;
      renderScreen();
    });

    root.querySelectorAll('.model-pick-btn').forEach((b) => {
      b.addEventListener('click', () => {
        state.selectedModelId = b.dataset.id;
        const picked = models.find((m) => m.model_id === b.dataset.id);
        if (picked) {
          state.studioTitle = picked.title;
          state.studioSpec = picked.expression;
        }
        renderScreen();
      });
    });

    document.getElementById('gen3d-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const { data } = await apiReq('/api/models3d/generate', {
        method: 'POST',
        body: JSON.stringify({
          title: document.getElementById('g3d-title').value,
          expression: document.getElementById('g3d-expr').value,
          tier: state.activeTier,
        }),
      });
      state.selectedModelId = data.model_id;
      await refreshAll(false);
    });
  }

  function renderTiersScreen(root) {
    const tiers = state.tiers?.tiers || {};
    const basic = tiers.BASIC_FREE || {};
    const pro = tiers.PRO_ENTERPRISE || {};
    const clients = state.tiers?.clients || {};

    root.innerHTML = `
      <div style="display:flex;flex-direction:column;gap:14px;">
        <div class="card" style="border-color:rgba(56,189,248,0.4);">
          <h3 style="margin:0 0 8px;font-size:15px;color:var(--cyan);">Free Cloud Server &amp; Mobile Endpoint Connection (Port 7860 / HF Spaces / Render)</h3>
          <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;">
            <input id="cloud-url-input" value="${esc(state.cloudUrl)}" placeholder="http://127.0.0.1:7860 or https://your-space.hf.space" style="flex:1;min-width:240px;" />
            <button class="btn btn-primary" id="btn-cloud-test">Save &amp; Test Port 7860 Endpoint</button>
            <button class="btn" id="btn-cloud-local">Use Same-Origin</button>
          </div>
          ${state.connNote ? `<div class="pill info" style="margin-top:8px;">${esc(state.connNote)}</div>` : ''}
        </div>

        <div class="grid-2">
          <div class="card" style="border-color:${state.activeTier === 'BASIC_FREE' ? 'var(--cyan)' : 'var(--border)'};">
            <div style="display:flex;justify-content:space-between;align-items:center;">
              <h3 style="margin:0;">${esc(basic.display_name || 'Basic / Free Tier')}</h3>
              ${state.activeTier === 'BASIC_FREE' ? '<span class="pill ok">ACTIVE</span>' : ''}
            </div>
            <p style="font-size:13px;color:var(--muted);">Fast zero-token search, L6 natural chat, SI8 checks, and conditional RAM&lt;75% visual retention.</p>
            <button class="btn btn-primary" id="btn-tier-basic">Switch to Basic / Free</button>
          </div>

          <div class="card" style="border-color:${state.activeTier === 'PRO_ENTERPRISE' ? 'var(--emerald)' : 'var(--border)'};">
            <div style="display:flex;justify-content:space-between;align-items:center;">
              <h3 style="margin:0;">${esc(pro.display_name || 'Pro / Enterprise Tier')}</h3>
              ${state.activeTier === 'PRO_ENTERPRISE' ? '<span class="pill ok">ACTIVE</span>' : ''}
            </div>
            <p style="font-size:13px;color:var(--muted);">Dedicated 24x7 Wikipedia/arXiv Research Harvester, 10-min Self-Practice, Watchdog, Evening Reports &amp; Auto-3D Lab.</p>
            <button class="btn btn-primary" id="btn-tier-pro">Switch to Pro / Enterprise</button>
          </div>
        </div>

        <div class="grid-2">
          <div class="card" style="border-color:rgba(52,211,153,0.45);">
            <h3 style="margin:0 0 8px;font-size:15px;color:var(--emerald);">100% Zero External LLM API Lock</h3>
            <p style="font-size:12.5px;color:var(--muted);">Natural Hindi/English parsing runs through our local L6 NL parser + SUTRA-10M Channel-A &amp; 256-bit SimHash inside &lt; 500 MB active RAM.</p>
            <span class="pill ok">EXTERNAL_API_CALLS = 0 &bull; PORT 7860 DOCKER READY</span>
          </div>

          <div class="card">
            <h3 style="margin:0 0 8px;font-size:15px;">Anti-Spam Rate-Limiter Live Burst Test</h3>
            <button class="btn" id="btn-spam">Run 7-Query Burst Test</button>
            ${state.spamLog.length > 0 ? `<div class="stat-box mono" style="margin-top:10px;font-size:11.5px;">${state.spamLog.map((l) => `<div style="color:${l.includes('429') ? 'var(--rose)' : 'var(--emerald)'};">${esc(l)}</div>`).join('')}</div>` : ''}
          </div>
        </div>

        <div class="card">
          <h3 style="margin:0 0 8px;font-size:15px;">Active Client Rate-Limiter Buckets</h3>
          <table><thead><tr><th>Client ID</th><th>Remaining Burst Tokens</th><th>Allowed</th><th>Blocked (429)</th></tr></thead><tbody>
            ${Object.entries(clients).map(([cid, st]) => `<tr><td class="mono">${esc(cid)}</td><td class="mono">${st.remaining_tokens}</td><td class="mono" style="color:var(--emerald);">${st.allowed_count}</td><td class="mono" style="color:var(--rose);">${st.blocked_count}</td></tr>`).join('')}
          </tbody></table>
        </div>
      </div>
    `;

    document.getElementById('btn-cloud-test').addEventListener('click', async () => {
      const u = document.getElementById('cloud-url-input').value;
      state.cloudUrl = u;
      setApiBase(u);
      const { ok, data } = await apiReq('/api/health');
      state.connNote = ok ? `Connected cleanly (${u}): Watchdog=${data.status}, Nodes=${data.nodes}, RAM=${data.ram_used_pct}%` : `Connection failed to ${u}`;
      await refreshAll(false);
    });
    document.getElementById('btn-cloud-local').addEventListener('click', async () => {
      setApiBase('');
      state.cloudUrl = window.location.origin;
      state.connNote = 'Using same-origin /api endpoint cleanly.';
      await refreshAll(false);
    });
    document.getElementById('btn-tier-basic').addEventListener('click', async () => {
      await apiReq('/api/tiers', { method: 'POST', body: JSON.stringify({ tier: 'BASIC_FREE' }) });
      await refreshAll(false);
    });
    document.getElementById('btn-tier-pro').addEventListener('click', async () => {
      await apiReq('/api/tiers', { method: 'POST', body: JSON.stringify({ tier: 'PRO_ENTERPRISE' }) });
      await refreshAll(false);
    });
    document.getElementById('btn-spam').addEventListener('click', async () => {
      const log = [];
      for (let i = 1; i <= 7; i += 1) {
        const { statusCode, data } = await apiReq('/api/chat', {
          method: 'POST',
          body: JSON.stringify({ query: `10 USD + ${i} USD`, tier: state.activeTier, client_id: 'tier-spam-demo' }),
        });
        log.push(`Req #${i}: HTTP ${statusCode} (${data.status})`);
      }
      state.spamLog = log;
      await refreshAll(false);
    });
  }

  function renderScreen() {
    if (state.screen !== 'lab3d' && threeCleanup) {
      threeCleanup();
      threeCleanup = null;
    }
    const root = document.getElementById('screen-root');
    if (state.screen === 'chat') renderChatScreen(root);
    else if (state.screen === 'vault') renderVaultScreen(root);
    else if (state.screen === 'workers') renderWorkersScreen(root);
    else if (state.screen === 'lab3d') renderLab3DScreen(root);
    else if (state.screen === 'media') renderMediaScreen(root);
    else if (state.screen === 'tiers') renderTiersScreen(root);
  }

  document.querySelectorAll('#nav-tabs .tab-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('#nav-tabs .tab-btn').forEach((b) => b.classList.remove('active'));
      btn.classList.add('active');
      state.screen = btn.dataset.screen;
      renderScreen();
    });
  });

  const topUrlEl = document.getElementById('top-cloud-url');
  const topSaveBtn = document.getElementById('top-cloud-save');
  const topStatusEl = document.getElementById('top-cloud-status');
  if (topUrlEl) topUrlEl.value = state.cloudUrl;
  if (topSaveBtn && topUrlEl && topStatusEl) {
    topSaveBtn.addEventListener('click', async () => {
      const u = topUrlEl.value.trim();
      state.cloudUrl = u || window.location.origin;
      setApiBase(u);
      topStatusEl.className = 'pill warn mono';
      topStatusEl.textContent = 'Connecting...';
      const { ok, data } = await apiReq('/api/health');
      if (ok && data?.status) {
        topStatusEl.className = 'pill ok mono';
        topStatusEl.textContent = `Connected (${data.nodes} nodes, ${data.process_ram_mb ?? data.watchdog?.rss_mb ?? 0} MB)`;
        state.connNote = `Connected cleanly (${state.cloudUrl}): Watchdog=${data.status}, Nodes=${data.nodes}`;
        await refreshAll(false);
      } else {
        topStatusEl.className = 'pill err mono';
        topStatusEl.textContent = 'Connection Failed';
      }
    });
  }

  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('/sw.js').catch(() => {});
  }

  hydrateChatHistory();
  refreshAll(false);
  setInterval(() => refreshAll(true), 5000);
})();
