'use client';

import { useCallback, useEffect, useState } from 'react';
import { api, getApiBase, setApiBase } from './lib/api';
import ChatVoiceConsole from './components/ChatVoiceConsole';
import KnowledgeVaultView from './components/KnowledgeVaultView';
import WatchdogDashboard from './components/WatchdogDashboard';
import EngineeringLab3D from './components/EngineeringLab3D';
import MediaRetentionView from './components/MediaRetentionView';
import TiersRateLimitView from './components/TiersRateLimitView';

const SCREENS = [
  { id: 'chat', label: '1. Natural Chat & Camera Scan' },
  { id: 'vault', label: '2. Vault, Duplicates & Conflicts' },
  { id: 'workers', label: '3. 24x7 Research, Self-Practice & Evening Report' },
  { id: 'lab3d', label: '4. 3D Engineering Lab' },
  { id: 'media', label: '5. Image & Video Retention (RAM <500MB)' },
  { id: 'tiers', label: '6. Access Tiers & Cloud Port 7860' },
];

export default function SutraCorpWorkspace() {
  const [screen, setScreen] = useState('chat');
  const [health, setHealth] = useState(null);
  const [vault, setVault] = useState(null);
  const [workersData, setWorkersData] = useState(null);
  const [eveningData, setEveningData] = useState(null);
  const [mediaData, setMediaData] = useState(null);
  const [models3d, setModels3d] = useState([]);
  const [tiersData, setTiersData] = useState(null);
  const [activeTier, setActiveTier] = useState('PRO_ENTERPRISE');
  const [topUrl, setTopUrl] = useState(() => (typeof window !== 'undefined' ? (getApiBase() || window.location.origin) : 'http://127.0.0.1:7860'));
  const [topConnStatus, setTopConnStatus] = useState('Same-Origin Ready');

  const refreshAll = useCallback(async () => {
    const [h, v, w, ev, med, m, t] = await Promise.all([
      api.health(),
      api.vault(),
      api.workers(),
      api.eveningReports(),
      api.mediaList(),
      api.models3d(),
      api.tiers(),
    ]);
    if (h.ok && h.data?.status) {
      setHealth(h.data);
      if (h.data.active_tier) setActiveTier(h.data.active_tier);
    }
    if (v.ok) setVault(v.data);
    if (w.ok) setWorkersData(w.data);
    if (ev.ok) setEveningData(ev.data);
    if (med.ok) setMediaData(med.data);
    if (m.ok) setModels3d(m.data.models || []);
    if (t.ok) setTiersData(t.data);
  }, []);

  useEffect(() => {
    refreshAll();
    const timer = setInterval(refreshAll, 5000);
    return () => clearInterval(timer);
  }, [refreshAll]);

  async function handleTopConnect() {
    setApiBase(topUrl);
    setTopConnStatus('Connecting...');
    const h = await api.health();
    if (h.ok && h.data?.status) {
      setTopConnStatus(`Connected (${h.data.nodes} nodes, ${h.data.process_ram_mb ?? h.data.watchdog?.rss_mb ?? 0} MB)`);
      await refreshAll();
    } else {
      setTopConnStatus('Connection Failed');
    }
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand-row">
          <div className="brand-badge">SC</div>
          <div>
            <div style={{ fontWeight: 800, fontSize: 16 }}>SUTRA-Corp · L6 Natural Chat &amp; Zero-Token Cloud Engine</div>
            <div style={{ fontSize: 12, color: 'var(--muted)' }}>
              PRANA-M + SUTRA-10M • Zero External LLM APIs • Process RAM &lt;500 MB Media Gate • SUTRA_DATA_VAULT
            </div>
          </div>
        </div>

        <div className="controls-row">
          <span className={`pill ${health?.status === 'HEALTHY' ? 'ok' : 'warn'}`}>
            Watchdog: {health?.status || 'CONNECTING'} ({health?.process_ram_mb ?? health?.watchdog?.rss_mb ?? 0} MB)
          </span>
          <span className="pill info mono">
            Nodes: {health?.nodes ?? 0} | Dups Blocked: {health?.blocked_duplicates ?? 0} | Media: {health?.retained_media ?? 0}
          </span>
          <span className="pill ok mono">Port 7860 • 0 External APIs</span>
          <span className="pill ok mono">Tier: {activeTier === 'PRO_ENTERPRISE' ? 'PRO / ENT' : 'BASIC / FREE'}</span>
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center', width: '100%', paddingTop: 8, borderTop: '1px solid rgba(30,45,77,0.7)' }}>
          <label htmlFor="top-cloud-url" style={{ fontSize: 12, color: 'var(--muted)', fontWeight: 600 }}>Online Server URL:</label>
          <input
            id="top-cloud-url"
            value={topUrl}
            onChange={(e) => setTopUrl(e.target.value)}
            placeholder="https://your-space.hf.space or http://127.0.0.1:7860"
            style={{ flex: 1, minWidth: 180, padding: '6px 10px', fontSize: 12 }}
          />
          <button type="button" className="btn btn-primary" onClick={handleTopConnect} style={{ padding: '6px 12px', fontSize: 12 }}>
            Save &amp; Connect
          </button>
          <span className="pill info mono" style={{ fontSize: 11 }}>{topConnStatus}</span>
        </div>
      </header>

      <nav className="nav-tabs">
        {SCREENS.map((s) => (
          <button
            key={s.id}
            className={`tab-btn ${screen === s.id ? 'active' : ''}`}
            onClick={() => setScreen(s.id)}
          >
            {s.label}
          </button>
        ))}
      </nav>

      {screen === 'chat' && (
        <ChatVoiceConsole activeTier={activeTier} health={health} onDataChanged={refreshAll} />
      )}
      {screen === 'vault' && (
        <KnowledgeVaultView vault={vault} activeTier={activeTier} onRefresh={refreshAll} />
      )}
      {screen === 'workers' && (
        <WatchdogDashboard
          workersData={workersData}
          eveningData={eveningData}
          activeTier={activeTier}
          onRefresh={refreshAll}
        />
      )}
      {screen === 'lab3d' && (
        <EngineeringLab3D models={models3d} activeTier={activeTier} onRefresh={refreshAll} />
      )}
      {screen === 'media' && (
        <MediaRetentionView mediaData={mediaData} health={health} activeTier={activeTier} onRefresh={refreshAll} />
      )}
      {screen === 'tiers' && (
        <TiersRateLimitView
          tiersData={tiersData}
          activeTier={activeTier}
          onTierChange={setActiveTier}
          onRefresh={refreshAll}
        />
      )}
    </div>
  );
}
