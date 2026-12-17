'use client';

import { useState } from 'react';
import { api } from '../lib/api';

export default function WatchdogDashboard({ workersData, eveningData, activeTier, onRefresh }) {
  const [notice, setNotice] = useState('');

  async function trigger(action, workerName = null) {
    const { statusCode, data } = await api.controlWorkers({
      action,
      worker_name: workerName,
      tier: activeTier,
    });
    if (statusCode === 403) {
      setNotice(data.message);
    } else {
      setNotice(`Worker action '${action}' executed: ${data.status}`);
    }
    onRefresh();
  }

  async function generateEveningNow() {
    const { data } = await api.generateEveningReport();
    const em = data?.email_delivery?.message ? ` | ${data.email_delivery.message}` : '';
    setNotice(`Generated Evening Report: ${data.report_id}${em}`);
    onRefresh();
  }

  const wd = workersData?.watchdog || {};
  const wk = workersData?.workers || {};
  const list = wk.workers || [];
  const discoveries = wk.recent_discoveries || [];
  const events = wd.recent_events || [];
  const latestEve = eveningData?.latest;
  const eveSum = latestEve?.summary || {};

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
      <div className="stat-grid">
        <div className="stat-box"><div className="stat-label">Watchdog Health</div><div className="stat-val" style={{ color: wd.status === 'HEALTHY' ? 'var(--emerald)' : 'var(--amber)' }}>{wd.status || 'HEALTHY'}</div></div>
        <div className="stat-box"><div className="stat-label">SUTRA Process RAM (&lt; 500 MB Gate)</div><div className="stat-val mono" style={{ color: (wd.rss_mb || 0) < 500 ? 'var(--emerald)' : 'var(--rose)' }}>{wd.rss_mb ?? 0} / 500 MB</div></div>
        <div className="stat-box"><div className="stat-label">Last Query Latency</div><div className="stat-val mono">{wd.last_query_latency_ms ?? 0} / {wd.latency_limit_ms ?? 80} ms</div></div>
        <div className="stat-box"><div className="stat-label">Cauer Thermal Load</div><div className="stat-val mono">{wd.thermal_c ?? 35}°C / {wd.thermal_limit_c ?? 41}°C</div></div>
        <div className="stat-box"><div className="stat-label">Watchdog Restarts</div><div className="stat-val mono" style={{ color: 'var(--cyan)' }}>{wd.total_auto_restarts ?? 0}</div></div>
      </div>

      <div className="card" style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center', justifyContent: 'space-between' }}>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
          <button className="btn btn-primary" onClick={() => trigger('run_public_research')}>Run Public Research (Wiki/arXiv)</button>
          <button className="btn btn-primary" onClick={() => trigger('run_self_practice')}>Run Self-Practice (10m Cycle)</button>
          <button className="btn btn-primary" onClick={() => trigger('run_once')}>Run Full 80/20 Cycle</button>
          <button className="btn" onClick={generateEveningNow}>Generate Evening Report Now</button>
          <a className="btn" href="/api/reports/evening/export?format=json" target="_blank" rel="noreferrer">Export Report JSON</a>
          <a className="btn" href="/api/reports/evening/export?format=markdown" target="_blank" rel="noreferrer">Export Report MD</a>
          <button className="btn btn-danger" onClick={() => trigger('simulate_crash', 'SelfPracticeEngine')}>Simulate SelfPractice Crash</button>
          <button className="btn" onClick={() => trigger('restart_all')}>Restart All Workers</button>
        </div>
        <span className="pill info">80/20 Ratio: {wk.ratio_80_20?.ingestion_pct ?? 80}% / {wk.ratio_80_20?.audit_pct ?? 20}% | Cap &lt;{wk.worker_ram_limit_mb ?? 350} MB</span>
      </div>
      {notice && <div className="pill info" style={{ borderRadius: 8 }}>{notice}</div>}

      <div className="card" style={{ borderColor: 'rgba(52, 211, 153, 0.45)', background: 'linear-gradient(135deg, rgba(12,20,38,0.98), rgba(6,44,41,0.35))' }}>
        <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 8, marginBottom: 8 }}>
          <div>
            <h3 style={{ margin: 0, fontSize: 16, color: 'var(--emerald)' }}>Shaam Ki Automatic Report (Evening Summary Report — Auto @ 18:00 Daily)</h3>
            <div style={{ fontSize: 12, color: 'var(--muted)' }}>
              {latestEve ? `${latestEve.date} ${latestEve.generated_at_str} (${latestEve.trigger_mode})` : 'No Evening Report generated yet today — click "Generate Evening Report Now" or wait until 18:00.'}
            </div>
          </div>
          {latestEve && (
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center' }}>
              <span className="pill ok mono">{latestEve.report_id}</span>
              {latestEve.email_delivery && (
                <span className={`pill ${latestEve.email_delivery.sent ? 'ok' : 'warn'} mono`}>
                  Email: {latestEve.email_delivery.status}
                </span>
              )}
            </div>
          )}
        </div>
        {latestEve && (
          <>
            <div style={{ fontSize: 13.5, marginBottom: 10 }}>{latestEve.headline}</div>
            <div className="stat-grid" style={{ marginBottom: 0 }}>
              <div className="stat-box"><div className="stat-label">Unique Facts Today</div><div className="stat-val mono" style={{ color: 'var(--cyan)' }}>{eveSum.today_new_discoveries_count ?? 0}</div></div>
              <div className="stat-box"><div className="stat-label">Self-Discovered Formulas</div><div className="stat-val mono" style={{ color: 'var(--violet)' }}>{eveSum.self_discovered_formulas_count ?? 0} ({eveSum.trial_rejections_count ?? 0} rejected)</div></div>
              <div className="stat-box"><div className="stat-label">Blocked Dups / Conflicts</div><div className="stat-val mono" style={{ color: 'var(--rose)' }}>{eveSum.blocked_duplicates_count ?? 0} / {eveSum.blocked_conflicts_count ?? 0}</div></div>
              <div className="stat-box"><div className="stat-label">Images / Videos (Frames)</div><div className="stat-val mono" style={{ color: 'var(--emerald)' }}>{eveSum.retained_images_count ?? 0} / {eveSum.retained_videos_count ?? 0} ({eveSum.retained_keyframes_count ?? 0})</div></div>
              <div className="stat-box"><div className="stat-label">New 3D Models Today</div><div className="stat-val mono" style={{ color: 'var(--amber)' }}>{eveSum.today_new_3d_models_count ?? 0}</div></div>
              <div className="stat-box"><div className="stat-label">Server RAM / Status</div><div className="stat-val mono">{eveSum.server_health?.ram_used_pct ?? 0}% ({eveSum.server_health?.rss_mb ?? 0} MB)</div></div>
            </div>
          </>
        )}
      </div>

      <div className="grid-2">
        {list.map((w) => (
          <div key={w.name} className="card">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
              <strong style={{ fontSize: 14.5 }}>{w.name}</strong>
              <div style={{ display: 'flex', gap: 6 }}>
                <span className={`pill ${w.thread_alive ? 'info' : 'warn'}`}>{w.thread_alive ? 'Daemon ALIVE' : 'Standby'}</span>
                <span className={`pill ${w.status === 'RUNNING' ? 'ok' : w.status === 'CRASHED' ? 'err' : 'warn'}`}>{w.status}</span>
              </div>
            </div>
            <div style={{ fontSize: 12, color: 'var(--muted)', margin: '6px 0 8px' }}>{w.role}</div>
            <div className="mono" style={{ fontSize: 12 }}>
              Last Run: <b>{w.last_run_str || '--:--:--'}</b> | Collected Facts: <b>{w.discoveries_committed}</b> | Cycles: <b>{w.cycles_completed}</b> | Dups Blocked: <b>{w.duplicates_blocked ?? 0}</b> | Conflicts: <b>{w.conflicts_quarantined}</b>
            </div>
            <div style={{ fontSize: 11.5, color: 'var(--cyan)', marginTop: 8 }}>{w.last_action}</div>
          </div>
        ))}
      </div>

      <div className="grid-2">
        <div className="card">
          <h3 style={{ margin: '0 0 8px', fontSize: 15 }}>Verified Discoveries, Duplicate Blocks &amp; Quarantines</h3>
          <div style={{ maxHeight: 240, overflowY: 'auto' }}>
            <table>
              <thead><tr><th>Worker</th><th>Status</th><th>Subject</th><th>Result</th></tr></thead>
              <tbody>
                {discoveries.map((d, idx) => (
                  <tr key={idx}>
                    <td className="mono" style={{ fontSize: 11 }}>{d.worker}</td>
                    <td><span className={`pill ${d.status === 'COMMITTED' ? 'ok' : d.status === 'DUPLICATE_BLOCKED' ? 'warn' : 'err'}`}>{d.status}</span></td>
                    <td className="mono">{d.subject}</td>
                    <td className="mono" style={{ fontSize: 11.5 }}>{d.value}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card">
          <h3 style={{ margin: '0 0 8px', fontSize: 15 }}>Watchdog Recovery &amp; Health Events</h3>
          <div style={{ maxHeight: 240, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 6 }}>
            {events.length === 0 && <div style={{ color: 'var(--muted)', fontSize: 12.5 }}>All 4 workers healthy.</div>}
            {events.map((ev, i) => (
              <div key={i} className="stat-box" style={{ borderColor: 'rgba(52,211,153,0.35)' }}>
                <div className="mono" style={{ fontSize: 11, color: 'var(--emerald)' }}>{ev.severity}</div>
                <div style={{ fontSize: 12 }}>{ev.message}</div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
