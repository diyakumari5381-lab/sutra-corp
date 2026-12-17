'use client';

import { useState } from 'react';
import { api } from '../lib/api';

export default function KnowledgeVaultView({ vault, activeTier, onRefresh }) {
  const [subject, setSubject] = useState('speed_of_light');
  const [value, setValue] = useState('12345');
  const [unit, setUnit] = useState('M_PER_S');
  const [sourceTier, setSourceTier] = useState('UNTRUSTED_CLIENT');
  const [actionMsg, setActionMsg] = useState('');

  const [splitNodeId, setSplitNodeId] = useState(0);
  const [splitBurst, setSplitBurst] = useState(25);
  const [splitHz, setSplitHz] = useState(2000);
  const [splitResult, setSplitResult] = useState(null);

  async function handleFactSubmit(e) {
    e.preventDefault();
    const { data } = await api.upsertFact({
      subject,
      value: Number(value),
      unit,
      source_tier: sourceTier,
      tier: activeTier,
      client_id: 'vault-ui',
    });
    setActionMsg(
      `Verdict: ${data.status} | Exact: ${data.exact_str ?? 'N/A'} ${data.unit ?? ''} | ${
        data.trace?.quarantined_claim?.reason || 'Committed cleanly to SoA mmap + 16B Undo Trail'
      }`
    );
    onRefresh();
  }

  async function handleSplitBurst() {
    const { data } = await api.splitUpdate({
      node_id: Number(splitNodeId),
      delta_lsb: 20,
      burst_count: Number(splitBurst),
      simulated_hz: Number(splitHz),
    });
    setSplitResult(data);
    onRefresh();
  }

  async function handleRollback() {
    const { data } = await api.rollback(1);
    setActionMsg(`16B Undo Trail rolled back ${data.reverted_count} change(s). Nodes=${data.node_count}`);
    onRefresh();
  }

  const sp = vault?.split_persistence || {};
  const nodes = vault?.nodes || [];
  const conflicts = vault?.quarantined_conflicts || [];
  const duplicates = vault?.blocked_duplicates || [];
  const rollbacks = vault?.rollback_trail || [];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
      <div className="stat-grid">
        <div className="stat-box"><div className="stat-label">Persistent SoA Nodes</div><div className="stat-val mono" style={{ color: 'var(--cyan)' }}>{vault?.node_count ?? 0}</div></div>
        <div className="stat-box"><div className="stat-label">4-Byte Packed CSR Edges</div><div className="stat-val mono" style={{ color: 'var(--emerald)' }}>{vault?.edge_count ?? 0}</div></div>
        <div className="stat-box"><div className="stat-label">Blocked Duplicates</div><div className="stat-val mono" style={{ color: 'var(--amber)' }}>{duplicates.length}</div></div>
        <div className="stat-box"><div className="stat-label">Blocked Conflicts</div><div className="stat-val mono" style={{ color: 'var(--rose)' }}>{conflicts.length}</div></div>
        <div className="stat-box"><div className="stat-label">23b Split Bypass Ratio</div><div className="stat-val mono" style={{ color: 'var(--emerald)' }}>{((sp.bypass_ratio || 0) * 100).toFixed(1)}%</div></div>
      </div>

      <div className="grid-2">
        <div className="card">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8, flexWrap: 'wrap', gap: 6 }}>
            <h3 style={{ margin: 0, fontSize: 15 }}>Admit Fact / Test Soft Conflict Isolation &amp; SI8 Lock</h3>
            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
              <a className="btn" href="/api/vault/export" target="_blank" rel="noreferrer">Export Vault JSON</a>
              <button className="btn" onClick={handleRollback}>16B Undo Rollback (1 Step)</button>
            </div>
          </div>
          <form onSubmit={handleFactSubmit} style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
            <input value={subject} onChange={(e) => setSubject(e.target.value)} placeholder="Concept key" />
            <input value={value} onChange={(e) => setValue(e.target.value)} placeholder="FP64 Value" />
            <input value={unit} onChange={(e) => setUnit(e.target.value)} placeholder="SI Unit" />
            <select value={sourceTier} onChange={(e) => setSourceTier(e.target.value)}>
              <option value="UNTRUSTED_CLIENT">UNTRUSTED_CLIENT (w=1.0)</option>
              <option value="VERIFIED_FEED">VERIFIED_FEED (w=4.0)</option>
              <option value="HW_SENSOR">HW_SENSOR (w=6.0)</option>
              <option value="USER_PIN">USER_PIN (w=10.0)</option>
            </select>
            <button type="submit" className="btn btn-primary" style={{ gridColumn: 'span 2' }}>Verify &amp; Admit to Persistent SoA Vault</button>
          </form>
          {actionMsg && <div className="pill info" style={{ marginTop: 10, borderRadius: 8, width: '100%', padding: '7px 10px' }}>{actionMsg}</div>}
        </div>

        <div className="card">
          <h3 style={{ margin: '0 0 8px', fontSize: 15 }}>23-Bit Split Persistence (±96 Carry &amp; 420 Hz Bypass)</h3>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 8, marginBottom: 8 }}>
            <div><div className="stat-label">Node ID</div><input type="number" value={splitNodeId} onChange={(e) => setSplitNodeId(e.target.value)} style={{ width: '100%' }} /></div>
            <div><div className="stat-label">Burst Writes</div><input type="number" value={splitBurst} onChange={(e) => setSplitBurst(e.target.value)} style={{ width: '100%' }} /></div>
            <div><div className="stat-label">Rate (Hz)</div><input type="number" value={splitHz} onChange={(e) => setSplitHz(e.target.value)} style={{ width: '100%' }} /></div>
          </div>
          <div style={{ display: 'flex', gap: 8 }}>
            <button className="btn btn-primary" onClick={handleSplitBurst}>Run 23-Bit Split Burst</button>
            <button className="btn" onClick={() => { setSplitHz(100); setSplitBurst(6); }}>Preset: Slow 100 Hz (±96 Carry)</button>
          </div>
          {splitResult && (
            <div className="stat-box mono" style={{ marginTop: 10, fontSize: 11.5 }}>
              LSB: {splitResult.lsb_before} → {splitResult.lsb_after} | MSB(NV): {splitResult.msb_before} → {splitResult.msb_after} | Carries={splitResult.carry_events} | Bypassed={splitResult.bypassed_via_rate_limit}
            </div>
          )}
        </div>
      </div>

      <div className="card">
        <h3 style={{ margin: '0 0 8px', fontSize: 15 }}>Live Memory-Mapped SoA Nodes &amp; 4B Packed CSR Neighbors</h3>
        <div style={{ maxHeight: 260, overflowY: 'auto' }}>
          <table>
            <thead><tr><th>ID</th><th>Concept Key</th><th>Channel-A Exact</th><th>SI8</th><th>Bucket</th><th>23b (LSB/MSB)</th><th>Tier</th><th>4B CSR Edges</th></tr></thead>
            <tbody>
              {nodes.map((n) => (
                <tr key={n.node_id}>
                  <td className="mono">{n.node_id}</td>
                  <td className="mono" style={{ color: 'var(--cyan)' }}>{n.key}</td>
                  <td className="mono" style={{ color: 'var(--emerald)' }}>{n.exact_str}</td>
                  <td className="mono">{n.unit}</td>
                  <td className="mono">#{n.bucket_id}</td>
                  <td className="mono">{n.split_lsb} / {n.split_msb}</td>
                  <td>{n.source_tier}</td>
                  <td className="mono" style={{ fontSize: 11 }}>{(n.neighbors || []).map((e) => `${e.relation}->${e.target_key}`).join(', ') || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="grid-3">
        <div className="card">
          <h3 style={{ margin: '0 0 8px', fontSize: 15 }}>256b SimHash Duplicates Blocked ({duplicates.length})</h3>
          <div style={{ maxHeight: 190, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 6 }}>
            {duplicates.length === 0 && <div style={{ color: 'var(--muted)', fontSize: 12.5 }}>No duplicates blocked yet.</div>}
            {duplicates.map((d, i) => (
              <div key={i} className="stat-box" style={{ borderColor: 'rgba(251,191,36,0.35)' }}>
                <div className="mono" style={{ fontSize: 11.5, color: 'var(--amber)' }}>[{d.subject}] Hamming={d.hamming_dist}</div>
                <div style={{ fontSize: 12 }}>{d.reason}</div>
              </div>
            ))}
          </div>
        </div>
        <div className="card">
          <h3 style={{ margin: '0 0 8px', fontSize: 15 }}>Quarantined Conflicts ({conflicts.length})</h3>
          <div style={{ maxHeight: 190, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 6 }}>
            {conflicts.map((c, i) => (
              <div key={i} className="stat-box" style={{ borderColor: 'rgba(251,113,133,0.35)' }}>
                <div className="mono" style={{ fontSize: 11.5, color: 'var(--rose)' }}>[{c.subject}] {c.claimed_value} {c.claimed_unit}</div>
                <div style={{ fontSize: 12 }}>{c.reason}</div>
              </div>
            ))}
          </div>
        </div>
        <div className="card">
          <h3 style={{ margin: '0 0 8px', fontSize: 15 }}>16-Byte Undo Trail ({rollbacks.length})</h3>
          <div style={{ maxHeight: 190, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 6 }}>
            {rollbacks.map((r, i) => (
              <div key={i} className="stat-box">
                <div className="mono" style={{ fontSize: 11.5, color: 'var(--amber)' }}>{r.op} | Node#{r.node_id}</div>
                <div style={{ fontSize: 12 }}>{r.detail}</div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
