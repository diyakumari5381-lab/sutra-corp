'use client';

import { useState } from 'react';
import { api } from '../lib/api';

export default function MediaRetentionView({ mediaData, health, activeTier, onRefresh }) {
  const [imgTitle, setImgTitle] = useState('Telemetry Gauge Capture');
  const [imgSubject, setImgSubject] = useState('sensor_gauge_v1');
  const [imgValue, setImgValue] = useState('48.5');
  const [imgUnit, setImgUnit] = useState('VOLT');
  const [imgTier, setImgTier] = useState('USER_PIN');
  const [imgB64, setImgB64] = useState('');
  const [mediaMsg, setMediaMsg] = useState('');
  const [matchResult, setMatchResult] = useState(null);

  const [vidTitle, setVidTitle] = useState('Line Inspection Video');
  const [vidSubject, setVidSubject] = useState('conveyor_motor_clip');
  const [vidMsg, setVidMsg] = useState('');

  const procRamMb = health?.process_ram_mb ?? health?.watchdog?.rss_mb ?? 0;
  const scanAllowed = health?.media_scan_allowed !== false;

  function createCanvasSample(bg, accent, label) {
    const c = document.createElement('canvas');
    c.width = 160;
    c.height = 96;
    const ctx = c.getContext('2d');
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, 160, 96);
    ctx.fillStyle = accent;
    ctx.fillRect(18, 22, 124, 52);
    ctx.fillStyle = '#050914';
    ctx.font = 'bold 14px monospace';
    ctx.fillText(label, 28, 52);
    return c.toDataURL('image/png');
  }

  function handleImageFile(ev) {
    const file = ev.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => setImgB64(String(reader.result || ''));
    reader.readAsDataURL(file);
  }

  async function submitImage(e) {
    e.preventDefault();
    const b64 = imgB64 || createCanvasSample('#0f294a', '#38bdf8', imgSubject.slice(0, 10));
    setImgB64(b64);
    const { data } = await api.uploadImage({
      title: imgTitle,
      subject: imgSubject,
      image_b64: b64,
      attached_value: imgValue === '' ? null : Number(imgValue),
      attached_unit: imgUnit,
      source_tier: imgTier,
      tier: activeTier,
      client_id: 'media-ui',
    });
    setMediaMsg(
      data.paused
        ? data.safe_alert
        : `Status: ${data.status} | Process RAM=${data.process_ram_mb ?? procRamMb} MB (<500 MB) | Raw RGB Retained: ${data.raw_rgb_bytes_retained ?? 0} B`
    );
    onRefresh();
  }

  async function runVisualMatch() {
    const b64 = imgB64 || createCanvasSample('#0f294a', '#38bdf8', imgSubject.slice(0, 10));
    const { data } = await api.matchMedia({ image_b64: b64 });
    setMatchResult(data);
  }

  async function submitSampleVideo(simulateHighRam = false) {
    const frames = [
      { timestamp_s: 0.0, image_b64: createCanvasSample('#0a1b33', '#34d399', 'FRAME_00') },
      { timestamp_s: 1.0, image_b64: createCanvasSample('#162447', '#fbbf24', 'FRAME_01') },
      { timestamp_s: 2.0, image_b64: createCanvasSample('#1f2e52', '#f472b6', 'FRAME_02') },
    ];
    const { data } = await api.uploadVideo({
      title: vidTitle,
      subject: vidSubject,
      duration_sec: 2.5,
      frames,
      attached_value: 420.0,
      attached_unit: 'HZ',
      source_tier: 'USER_PIN',
      tier: activeTier,
      client_id: 'media-ui',
      simulate_process_ram_mb: simulateHighRam ? 525.0 : null,
    });
    setVidMsg(
      data.paused
        ? `${data.status}: ${data.safe_alert}`
        : `Status: ${data.status} | Key-Frames Retained: ${data.record?.keyframe_count ?? 0} | Process RAM=${data.process_ram_mb ?? procRamMb} MB | Raw RGB: 0 B`
    );
    onRefresh();
  }

  async function handleVideoFile(ev) {
    const file = ev.target.files?.[0];
    if (!file) return;
    setVidMsg('Extracting real key-frames from uploaded video in browser...');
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
    const { data } = await api.uploadVideo({
      title: file.name,
      subject: vidSubject,
      duration_sec: dur,
      frames,
      attached_value: 60.0,
      attached_unit: 'HZ',
      source_tier: 'USER_PIN',
      tier: activeTier,
      client_id: 'media-ui',
    });
    setVidMsg(data.paused ? data.safe_alert : `Video '${file.name}': ${data.status} (${frames.length} keyframes retained)`);
    onRefresh();
  }

  const items = mediaData?.items || [];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
      <div className="card" style={{ borderColor: scanAllowed ? 'rgba(52,211,153,0.4)' : 'rgba(251,113,133,0.45)', display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
        <div>
          <strong style={{ color: scanAllowed ? 'var(--emerald)' : 'var(--rose)' }}>
            SUTRA Process RAM Guard (&lt; 500 MB Rule): Process RSS = {procRamMb} MB / 500 MB
          </strong>
          <div style={{ fontSize: 12, color: 'var(--muted)' }}>
            {scanAllowed ? 'SUTRA Python Process RSS is below 500 MB — live image/video scanning & SoA retention READY.' : 'SUTRA Process RSS >= 500 MB — heavy scan paused automatically.'}
          </div>
        </div>
        <span className={`pill ${scanAllowed ? 'ok' : 'err'}`}>{scanAllowed ? 'MEDIA SCAN READY (<500 MB)' : 'PAUSED (>=500 MB)'}</span>
      </div>

      <div className="grid-2">
        <div className="card">
          <h3 style={{ margin: '0 0 8px', fontSize: 15 }}>Image Upload / Capture + 256-bit Visual Signature Retention</h3>
          <form onSubmit={submitImage} style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
            <input value={imgTitle} onChange={(e) => setImgTitle(e.target.value)} placeholder="Image title" />
            <input value={imgSubject} onChange={(e) => setImgSubject(e.target.value)} placeholder="Subject key" />
            <input value={imgValue} onChange={(e) => setImgValue(e.target.value)} placeholder="Verified metric value" />
            <input value={imgUnit} onChange={(e) => setImgUnit(e.target.value)} placeholder="SI8 Unit" />
            <select value={imgTier} onChange={(e) => setImgTier(e.target.value)}>
              <option value="USER_PIN">USER_PIN (w=10.0)</option>
              <option value="UNTRUSTED_CLIENT">UNTRUSTED_CLIENT (Test Quarantine)</option>
            </select>
            <input type="file" accept="image/*" capture="environment" onChange={handleImageFile} />
            <button type="submit" className="btn btn-primary">Analyze &amp; Retain Image</button>
            <button type="button" className="btn" onClick={runVisualMatch}>Match Probe Against Vault</button>
          </form>
          {mediaMsg && <div className="pill info" style={{ marginTop: 10 }}>{mediaMsg}</div>}
          {matchResult && (
            <div className="stat-box mono" style={{ marginTop: 10, fontSize: 11.5 }}>
              Match Status: {matchResult.status} | Best: {matchResult.best_match?.title || 'None'} ({matchResult.best_match?.similarity_pct ?? 0}% similarity)
            </div>
          )}
        </div>

        <div className="card">
          <h3 style={{ margin: '0 0 8px', fontSize: 15 }}>Video Key-Frame Retention + Conditional RAM Pause Test</h3>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8, marginBottom: 8 }}>
            <input value={vidTitle} onChange={(e) => setVidTitle(e.target.value)} placeholder="Video title" />
            <input value={vidSubject} onChange={(e) => setVidSubject(e.target.value)} placeholder="Video subject key" />
          </div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center' }}>
            <input type="file" accept="video/*" onChange={handleVideoFile} />
            <button type="button" className="btn btn-primary" onClick={() => submitSampleVideo(false)}>
              Scan &amp; Retain 3 Key-Frames
            </button>
            <button type="button" className="btn btn-danger" onClick={() => submitSampleVideo(true)}>
              Test RAM &gt;= 500 MB Safe Pause
            </button>
          </div>
          {vidMsg && <div className={`pill ${vidMsg.includes('PAUSED') ? 'err' : 'ok'}`} style={{ marginTop: 10 }}>{vidMsg}</div>}
        </div>
      </div>

      <div className="card">
        <h3 style={{ margin: '0 0 8px', fontSize: 15 }}>Persistent Retained Images &amp; Video Key-Frames ({items.length})</h3>
        <div style={{ maxHeight: 280, overflowY: 'auto' }}>
          <table>
            <thead><tr><th>Kind</th><th>Title / Subject</th><th>Details</th><th>256-bit Visual Signature</th><th>Attached Metric</th></tr></thead>
            <tbody>
              {items.length === 0 && <tr><td colSpan={5} style={{ color: 'var(--muted)' }}>No media retained yet.</td></tr>}
              {items.map((it) => (
                <tr key={it.media_id}>
                  <td><span className="pill info">{it.media_kind}</span></td>
                  <td><b>{it.title}</b> <span className="mono" style={{ color: 'var(--cyan)' }}>({it.subject})</span></td>
                  <td className="mono" style={{ fontSize: 11.5 }}>{it.media_kind === 'IMAGE' ? `${it.width}x${it.height} | lum=${it.mean_luminance} | edge=${it.edge_density}` : `${it.keyframe_count} keyframes | ${it.duration_sec}s`}</td>
                  <td className="mono" style={{ fontSize: 11 }}>{it.sig_hex || it.keyframes?.[0]?.sig_hex || '—'}</td>
                  <td className="mono" style={{ color: 'var(--emerald)' }}>{it.attached_claim}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
