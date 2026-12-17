'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import { api } from '../lib/api';

const PRESETS = [
  { label: 'Technical Diagram', mode: 'diagram', title: 'SUTRA-10M Dual-Path Engine', spec: 'L6 NL Parser -> 16384 SimHash -> SI8 XOR Barrier -> 0-ULP Lock | RAM < 350 MB' },
  { label: 'Flowchart', mode: 'flowchart', title: 'Query Verification Pipeline', spec: 'User Query -> Strip Hinglish Stopwords -> Check Vault -> Open-Data Wiki/Meteo -> Verify & Save' },
  { label: 'Equation Plot', mode: 'plot', title: 'Damped Harmonic Signal', spec: 'exp(-0.25 * x) * sin(3 * x)' },
  { label: '3D Geometric Card', mode: 'snapshot', title: 'PRANA-M Cauer 3D Lattice', spec: 'dT = P * R_th (2.50 W * 4.40 K/W = 11.0 C)' },
];

function evalSafeMath(rawExpr, xVal) {
  let rhs = String(rawExpr || 'sin(x)').trim();
  if (rhs.includes('=')) {
    rhs = rhs.split('=').slice(1).join('=').trim();
  }
  rhs = rhs
    .replace(/\^/g, '**')
    .replace(/\bt\b/gi, `(${xVal})`)
    .replace(/\bx\b/gi, `(${xVal})`)
    .replace(/\bpi\b/gi, `(${Math.PI})`)
    .replace(/\be\b/gi, `(${Math.E})`);

  // Tokenize numbers, identifiers, operators, parens (zero arbitrary code execution)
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
      tokens.push({ type: ch === '(' || ch === ')' || ch === ',' ? ch : 'op', val: ch });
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
    let base = parseUnary();
    if (pos < tokens.length && tokens[pos].type === 'op' && tokens[pos].val === '**') {
      pos += 1;
      const exp = parsePower();
      return Math.pow(base, exp);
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
      // Treat symbolic physical constants (m, v, p, r, etc.) as 1.0 unit scale for shape visualization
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

function escXml(s) {
  return String(s ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function buildSvgMarkup({ mode, title, spec, xMin, xMax }) {
  const W = 800;
  const H = 460;
  const safeTitle = escXml(title || 'SUTRA-Corp Diagram');
  const safeSpec = escXml(spec || '');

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
    <text x="22" y="27" fill="#e2e8f0" font-family="system-ui,Segoe UI,sans-serif" font-size="18" font-weight="700">${safeTitle.slice(0, 56)}</text>
    <text x="22" y="45" fill="#94a3b8" font-family="monospace" font-size="11.5">${safeSpec.slice(0, 88)}</text>
    <rect x="640" y="14" width="140" height="26" rx="13" fill="#062c29" stroke="#34d399" stroke-width="1"/>
    <text x="710" y="31" text-anchor="middle" fill="#34d399" font-family="monospace" font-size="11" font-weight="700">0-API ON-DEVICE</text>
  `;

  const footer = `
    <line x1="20" y1="428" x2="780" y2="428" stroke="#1e2d4d" stroke-width="1"/>
    <text x="22" y="446" fill="#64748b" font-family="monospace" font-size="11">SUTRA-Corp Zero-API Studio • Vector SVG + HTML5 PNG • RAM &lt; 350 MB Safe</text>
    <text x="778" y="446" text-anchor="end" fill="#38bdf8" font-family="monospace" font-size="11">${escXml(mode.toUpperCase())}</text>
  `;

  let body = '';
  if (mode === 'plot') {
    const lo = Number.isFinite(xMin) ? xMin : -6.28;
    const hi = Number.isFinite(xMax) && xMax > lo ? xMax : lo + 12.56;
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
    yMin -= pad;
    yMax += pad;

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
    const rawParts = String(spec || 'Input -> Process -> Verify -> Output')
      .split(/->|\n|,|;/)
      .map((s) => s.trim())
      .filter(Boolean)
      .slice(0, 6);
    const steps = rawParts.length ? rawParts : ['Input', 'Verify', 'Output'];
    const palette = ['#38bdf8', '#2dd4bf', '#818cf8', '#34d399', '#fbbf24', '#a78bfa'];
    const cols = Math.min(3, steps.length);
    const boxW = 215;
    const boxH = 82;
    const gapX = 36;
    const gapY = 58;
    const totalW = cols * boxW + (cols - 1) * gapX;
    const startX = (W - totalW) / 2;
    const startY = steps.length > 3 ? 105 : 195;

    const nodes = steps.map((label, idx) => {
      const row = Math.floor(idx / 3);
      const col = idx % 3;
      const x = startX + col * (boxW + gapX);
      const y = startY + row * (boxH + gapY);
      const color = palette[idx % palette.length];
      return { label, idx, x, y, color };
    });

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
      <text x="${n.x + 14}" y="${n.y + 54}" fill="#e2e8f0" font-family="system-ui,Segoe UI,sans-serif" font-size="13.5" font-weight="600">${escXml(n.label.slice(0, 24))}</text>
    `).join('');

    body = arrows + boxes;
  } else if (mode === 'snapshot') {
    // Isometric 3D geometric manifold + engineering card
    const cx = 250;
    const cy = 248;
    const isoPts = [];
    for (let k = 0; k <= 28; k += 1) {
      const t = (k / 28) * Math.PI * 2;
      const sx = cx + Math.cos(t) * 125;
      const sy = cy + Math.sin(t) * 44 - Math.sin(t * 2) * 38;
      isoPts.push(`${sx.toFixed(1)},${sy.toFixed(1)}`);
    }
    body = `
      <ellipse cx="${cx}" cy="${cy + 58}" rx="145" ry="42" fill="rgba(56,189,248,0.08)" stroke="#1e3a5f" stroke-width="1.5"/>
      <polygon points="${cx},${cy - 98} ${cx + 95},${cy - 45} ${cx},${cy + 8} ${cx - 95},${cy - 45}" fill="rgba(56,189,248,0.2)" stroke="#38bdf8" stroke-width="2"/>
      <polygon points="${cx - 95},${cy - 45} ${cx},${cy + 8} ${cx},${cy + 98} ${cx - 95},${cy + 45}" fill="rgba(45,212,191,0.16)" stroke="#2dd4bf" stroke-width="2"/>
      <polygon points="${cx + 95},${cy - 45} ${cx},${cy + 8} ${cx},${cy + 98} ${cx + 95},${cy + 45}" fill="rgba(167,139,250,0.18)" stroke="#a78bfa" stroke-width="2"/>
      <polyline fill="none" stroke="#fbbf24" stroke-width="3" points="${isoPts.join(' ')}"/>
      <rect x="445" y="96" width="320" height="292" rx="12" fill="url(#nodeGrad)" stroke="#34d399" stroke-width="1.8"/>
      <text x="466" y="128" fill="#34d399" font-family="monospace" font-size="12" font-weight="700">3D GEOMETRIC SNAPSHOT</text>
      <text x="466" y="160" fill="#e2e8f0" font-family="system-ui,Segoe UI,sans-serif" font-size="15" font-weight="700">${safeTitle.slice(0, 30)}</text>
      <text x="466" y="192" fill="#fbbf24" font-family="monospace" font-size="12">${safeSpec.slice(0, 36)}</text>
      <rect x="466" y="216" width="278" height="1" fill="#1e2d4d"/>
      <text x="466" y="244" fill="#94a3b8" font-family="monospace" font-size="11.5">• Channel-A: 0-ULP Exact Arithmetic</text>
      <text x="466" y="270" fill="#94a3b8" font-family="monospace" font-size="11.5">• SI8 Lock : 1-Cycle XOR Verified</text>
      <text x="466" y="296" fill="#94a3b8" font-family="monospace" font-size="11.5">• Routing  : 16,384 Buckets / 256-bit</text>
      <text x="466" y="322" fill="#94a3b8" font-family="monospace" font-size="11.5">• Footprint: &lt; 350 MB RAM • 0 API</text>
      <rect x="466" y="344" width="278" height="28" rx="7" fill="rgba(52,211,153,0.14)" stroke="#34d399"/>
      <text x="605" y="362" text-anchor="middle" fill="#34d399" font-family="monospace" font-size="11.5" font-weight="700">READY FOR PNG / SVG EXPORT</text>
    `;
  } else {
    // Technical Architecture / Block Diagram
    const parts = String(spec || 'Input -> Core Engine -> Output')
      .split(/->|\||,|\n/)
      .map((s) => s.trim())
      .filter(Boolean)
      .slice(0, 5);
    const blocks = parts.length ? parts : ['Input', 'SUTRA Core', 'Verified Lock'];
    const bw = 132;
    const bh = 128;
    const gap = Math.max(16, Math.floor((720 - blocks.length * bw) / Math.max(1, blocks.length - 1)));
    const total = blocks.length * bw + (blocks.length - 1) * gap;
    const sx = (W - total) / 2;
    const colors = ['#38bdf8', '#2dd4bf', '#818cf8', '#34d399', '#fbbf24'];

    const busLines = blocks.slice(0, -1).map((_, idx) => {
      const x1 = sx + idx * (bw + gap) + bw;
      const x2 = sx + (idx + 1) * (bw + gap) - 4;
      return `<line x1="${x1}" y1="242" x2="${x2}" y2="242" stroke="#38bdf8" stroke-width="2.5" marker-end="url(#arrowCyan)"/>`;
    }).join('');

    const blockCards = blocks.map((blk, idx) => {
      const x = sx + idx * (bw + gap);
      const col = colors[idx % colors.length];
      return `
        <rect x="${x}" y="176" width="${bw}" height="${bh}" rx="12" fill="url(#nodeGrad)" stroke="${col}" stroke-width="2"/>
        <rect x="${x}" y="176" width="${bw}" height="28" rx="10" fill="${col}" opacity="0.22"/>
        <text x="${x + bw / 2}" y="195" text-anchor="middle" fill="${col}" font-family="monospace" font-size="11" font-weight="700">BLK-0${idx + 1}</text>
        <text x="${x + bw / 2}" y="242" text-anchor="middle" fill="#e2e8f0" font-family="system-ui,Segoe UI,sans-serif" font-size="13" font-weight="700">${escXml(blk.slice(0, 16))}</text>
        <text x="${x + bw / 2}" y="276" text-anchor="middle" fill="#94a3b8" font-family="monospace" font-size="10">VERIFIED</text>
      `;
    }).join('');

    body = `
      <rect x="34" y="88" width="732" height="46" rx="10" fill="rgba(56,189,248,0.08)" stroke="#1e3a5f"/>
      <text x="400" y="116" text-anchor="middle" fill="#38bdf8" font-family="monospace" font-size="12.5" font-weight="700">TECHNICAL SYSTEM BUS • ${safeTitle.slice(0, 44)}</text>
      ${busLines}${blockCards}
      <rect x="34" y="344" width="732" height="50" rx="10" fill="rgba(16,185,129,0.08)" stroke="#1e3a5f"/>
      <text x="400" y="374" text-anchor="middle" fill="#34d399" font-family="monospace" font-size="12">SPEC: ${safeSpec.slice(0, 76)}</text>
    `;
  }

  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}">${header}${body}${footer}</svg>`;
}

export default function ZeroApiDiagramStudio({ defaultTitle = '', defaultSpec = '', activeTier = 'PRO_ENTERPRISE', onVaultSaved = null }) {
  const [mode, setMode] = useState('diagram');
  const [title, setTitle] = useState(defaultTitle || 'SUTRA-10M Engineering Diagram');
  const [spec, setSpec] = useState(defaultSpec || 'L6 NL Parser -> 16384 SimHash -> SI8 XOR Barrier -> 0-ULP Lock');
  const [xMin, setXMin] = useState('-6.28');
  const [xMax, setXMax] = useState('6.28');
  const [statusNote, setStatusNote] = useState('');
  const previewRef = useRef(null);

  useEffect(() => {
    if (defaultTitle) setTitle(defaultTitle);
    if (defaultSpec) setSpec(defaultSpec);
  }, [defaultTitle, defaultSpec]);

  const svgMarkup = useMemo(
    () => buildSvgMarkup({ mode, title, spec, xMin: parseFloat(xMin), xMax: parseFloat(xMax) }),
    [mode, title, spec, xMin, xMax]
  );

  function downloadSvg() {
    const blob = new Blob([svgMarkup], { type: 'image/svg+xml;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `sutra_${mode}_${Date.now()}.svg`;
    a.click();
    URL.revokeObjectURL(url);
    setStatusNote('Downloaded vector SVG (0 API calls, 0 server RAM).');
  }

  async function renderPngDataUrl() {
    const blob = new Blob([svgMarkup], { type: 'image/svg+xml;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    try {
      const img = new Image();
      await new Promise((resolve, reject) => {
        img.onload = resolve;
        img.onerror = reject;
        img.src = url;
      });
      const canvas = document.createElement('canvas');
      canvas.width = 1200;
      canvas.height = 690;
      const ctx = canvas.getContext('2d');
      ctx.fillStyle = '#050914';
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
      return canvas.toDataURL('image/png');
    } finally {
      URL.revokeObjectURL(url);
    }
  }

  async function downloadPng() {
    const dataUrl = await renderPngDataUrl();
    const a = document.createElement('a');
    a.href = dataUrl;
    a.download = `sutra_${mode}_${Date.now()}.png`;
    a.click();
    setStatusNote('Downloaded high-res PNG via HTML5 Canvas (0 API calls).');
  }

  async function saveToVaultMedia() {
    const dataUrl = await renderPngDataUrl();
    const slug = (title || 'diagram').toLowerCase().replace(/[^a-z0-9]+/g, '_').slice(0, 28) || 'diagram';
    const { data } = await api.uploadImage({
      title: `[0-API ${mode.toUpperCase()}] ${title}`,
      subject: `diag_${slug}`,
      image_b64: dataUrl,
      attached_value: 1,
      attached_unit: 'COUNT',
      source_tier: 'USER_PIN',
      tier: activeTier,
      client_id: 'diagram-studio',
    });
    setStatusNote(data.paused ? data.safe_alert : `Saved PNG signature to Vault (${data.status}).`);
    if (onVaultSaved) onVaultSaved();
  }

  return (
    <div className="card" style={{ borderColor: 'rgba(167, 139, 250, 0.4)' }}>
      <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 8, marginBottom: 8 }}>
        <div>
          <h3 style={{ margin: 0, fontSize: 15, color: 'var(--violet)' }}>
            On-Device Zero-API Image &amp; Diagram Studio (SVG / HTML5 Canvas)
          </h3>
          <div style={{ fontSize: 12, color: 'var(--muted)' }}>
            Generates downloadable PNG/SVG technical diagrams, flowcharts, equation plots &amp; 3D cards directly in your browser (0 server RAM, 0 paid APIs)
          </div>
        </div>
        <span className="pill ok mono">0 API COST</span>
      </div>

      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginBottom: 8 }}>
        {PRESETS.map((p) => (
          <button
            key={p.mode}
            type="button"
            className={`btn ${mode === p.mode ? 'btn-primary' : ''}`}
            style={{ fontSize: 11.5, padding: '5px 9px' }}
            onClick={() => { setMode(p.mode); setTitle(p.title); setSpec(p.spec); }}
          >
            {p.label}
          </button>
        ))}
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 190px), 1fr))', gap: 8, marginBottom: 8 }}>
        <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Diagram / Plot title" />
        <select value={mode} onChange={(e) => setMode(e.target.value)}>
          <option value="diagram">Technical Diagram</option>
          <option value="flowchart">Flowchart (A -&gt; B -&gt; C)</option>
          <option value="plot">Equation Plot (f(x))</option>
          <option value="snapshot">3D Geometric Snapshot Card</option>
        </select>
        {mode === 'plot' && (
          <div style={{ display: 'flex', gap: 6 }}>
            <input value={xMin} onChange={(e) => setXMin(e.target.value)} placeholder="xMin" style={{ width: '50%' }} />
            <input value={xMax} onChange={(e) => setXMax(e.target.value)} placeholder="xMax" style={{ width: '50%' }} />
          </div>
        )}
      </div>

      <input
        value={spec}
        onChange={(e) => setSpec(e.target.value)}
        placeholder={mode === 'plot' ? 'e.g. exp(-0.25*x)*sin(3*x) or x^2 - 4' : 'Steps or nodes separated by -> or |'}
        style={{ width: '100%', marginBottom: 10 }}
      />

      <div
        ref={previewRef}
        style={{ width: '100%', borderRadius: 12, overflow: 'hidden', border: '1px solid var(--border)', background: '#050914' }}
        dangerouslySetInnerHTML={{ __html: svgMarkup }}
      />

      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginTop: 10 }}>
        <button type="button" className="btn btn-primary" onClick={downloadPng}>Download PNG</button>
        <button type="button" className="btn" onClick={downloadSvg}>Download SVG</button>
        <button type="button" className="btn" onClick={saveToVaultMedia}>Save PNG Signature to Vault</button>
      </div>
      {statusNote && <div className="pill info" style={{ marginTop: 8 }}>{statusNote}</div>}
    </div>
  );
}
