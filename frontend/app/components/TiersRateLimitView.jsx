'use client';

import { useState } from 'react';
import { api, getApiBase, setApiBase } from '../lib/api';

export default function TiersRateLimitView({ tiersData, activeTier, onTierChange, onRefresh }) {
  const [spamLog, setSpamLog] = useState([]);
  const [testing, setTesting] = useState(false);
  const [cloudUrl, setCloudUrl] = useState(() => getApiBase() || 'http://127.0.0.1:7860');
  const [connMsg, setConnMsg] = useState('');

  async function selectTier(t) {
    await api.setTier(t);
    onTierChange(t);
    onRefresh();
  }

  async function saveAndTestCloud() {
    setApiBase(cloudUrl === 'same-origin' ? '' : cloudUrl);
    const { ok, data } = await api.health();
    setConnMsg(
      ok
        ? `Connected cleanly (${cloudUrl}): Watchdog=${data.status}, Nodes=${data.nodes}, RAM=${data.ram_used_pct}%`
        : `Could not reach ${cloudUrl} — check server port 7860 or CORS.`
    );
    onRefresh();
  }

  async function runSpamBurst() {
    setTesting(true);
    const out = [];
    for (let i = 1; i <= 7; i += 1) {
      const { statusCode, data } = await api.chat({
        query: `10 USD + ${i} USD`,
        tier: activeTier,
        client_id: 'tier-spam-demo',
      });
      out.push(`Req #${i}: HTTP ${statusCode} (${data.status})`);
    }
    setSpamLog(out);
    setTesting(false);
    onRefresh();
  }

  const tiers = tiersData?.tiers || {};
  const basic = tiers.BASIC_FREE || {};
  const pro = tiers.PRO_ENTERPRISE || {};
  const clients = tiersData?.clients || {};

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
      <div className="card" style={{ borderColor: 'rgba(56, 189, 248, 0.4)' }}>
        <h3 style={{ margin: '0 0 8px', fontSize: 15, color: 'var(--cyan)' }}>Free Cloud Server &amp; Mobile Endpoint Connection (Port 7860 / HF Spaces / Render)</h3>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center' }}>
          <input value={cloudUrl} onChange={(e) => setCloudUrl(e.target.value)} placeholder="http://127.0.0.1:7860 or https://your-space.hf.space" style={{ flex: 1, minWidth: 260 }} />
          <button className="btn btn-primary" onClick={saveAndTestCloud}>Save &amp; Test Port 7860 Endpoint</button>
          <button className="btn" onClick={() => { setCloudUrl(''); setApiBase(''); setConnMsg('Reset to same-origin relative /api'); }}>Use Same-Origin</button>
        </div>
        {connMsg && <div className="pill info" style={{ marginTop: 8 }}>{connMsg}</div>}
      </div>

      <div className="grid-2">
        <div className="card" style={{ borderColor: activeTier === 'BASIC_FREE' ? 'var(--cyan)' : 'var(--border)' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <h3 style={{ margin: 0 }}>{basic.display_name || 'Basic / Free Tier'}</h3>
            {activeTier === 'BASIC_FREE' && <span className="pill ok">ACTIVE</span>}
          </div>
          <p style={{ fontSize: 13, color: 'var(--muted)' }}>
            Fast zero-token search, L6 natural chat, SI8 checks, and conditional RAM&lt;75% visual retention with anti-spam rate limits.
          </p>
          <button className="btn btn-primary" onClick={() => selectTier('BASIC_FREE')}>Switch to Basic / Free</button>
        </div>

        <div className="card" style={{ borderColor: activeTier === 'PRO_ENTERPRISE' ? 'var(--emerald)' : 'var(--border)' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <h3 style={{ margin: 0 }}>{pro.display_name || 'Pro / Enterprise Tier'}</h3>
            {activeTier === 'PRO_ENTERPRISE' && <span className="pill ok">ACTIVE</span>}
          </div>
          <p style={{ fontSize: 13, color: 'var(--muted)' }}>
            Dedicated 24x7 Wikipedia/arXiv Research Harvester, 10-min Self-Practice, Watchdog recovery, Evening Reports &amp; Auto-3D Lab.
          </p>
          <button className="btn btn-primary" onClick={() => selectTier('PRO_ENTERPRISE')}>Switch to Pro / Enterprise</button>
        </div>
      </div>

      <div className="grid-2">
        <div className="card" style={{ borderColor: 'rgba(52, 211, 153, 0.45)' }}>
          <h3 style={{ margin: '0 0 8px', fontSize: 15, color: 'var(--emerald)' }}>100% Zero External LLM API Lock</h3>
          <p style={{ fontSize: 12.5, color: 'var(--muted)' }}>
            Zero OpenAI/Gemini/external LLM calls. Natural chat runs locally through our L6 NL parser + SUTRA-10M Channel-A &amp; 256-bit SimHash on free CPU inside &lt; 500 MB RAM.
          </p>
          <span className="pill ok">EXTERNAL_API_CALLS = 0 • PORT 7860 DOCKER READY</span>
        </div>

        <div className="card">
          <h3 style={{ margin: '0 0 8px', fontSize: 15 }}>Anti-Spam Rate-Limiter Live Burst Test</h3>
          <button className="btn" onClick={runSpamBurst} disabled={testing}>
            {testing ? 'Sending 7 Requests...' : 'Run 7-Query Burst Test'}
          </button>
          {spamLog.length > 0 && (
            <div className="stat-box mono" style={{ marginTop: 10, fontSize: 11.5 }}>
              {spamLog.map((line, i) => (
                <div key={i} style={{ color: line.includes('429') ? 'var(--rose)' : 'var(--emerald)' }}>{line}</div>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className="card">
        <h3 style={{ margin: '0 0 8px', fontSize: 15 }}>Active Client Rate-Limiter Buckets</h3>
        <table>
          <thead><tr><th>Client ID</th><th>Remaining Burst Tokens</th><th>Allowed Requests</th><th>Blocked (429)</th></tr></thead>
          <tbody>
            {Object.entries(clients).map(([cid, st]) => (
              <tr key={cid}>
                <td className="mono">{cid}</td>
                <td className="mono">{st.remaining_tokens}</td>
                <td className="mono" style={{ color: 'var(--emerald)' }}>{st.allowed_count}</td>
                <td className="mono" style={{ color: 'var(--rose)' }}>{st.blocked_count}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
