'use client';

import { useEffect, useRef, useState } from 'react';
import { api } from '../lib/api';
import ZeroApiDiagramStudio from './ZeroApiDiagramStudio';

const PRESET_QUERIES = [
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

const LS_SESSIONS_KEY = 'sutra_chat_sessions_v1';
const LS_ACTIVE_SID_KEY = 'sutra_active_session_v1';

export default function ChatVoiceConsole({ activeTier, health, onDataChanged }) {
  const [query, setQuery] = useState('prakash ki gati kitni hai?');
  const [listening, setListening] = useState(false);
  const [busy, setBusy] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [sessions, setSessions] = useState([]);
  const [sessionId, setSessionId] = useState(() => {
    if (typeof window !== 'undefined') {
      return window.localStorage?.getItem(LS_ACTIVE_SID_KEY) || `chat_${Date.now().toString(36)}`;
    }
    return 'chat_default';
  });
  const [messages, setMessages] = useState([]);
  const [selectedTrace, setSelectedTrace] = useState(null);
  const [voiceNote, setVoiceNote] = useState('');
  const [showStudio, setShowStudio] = useState(false);
  const [studioTitle, setStudioTitle] = useState('SUTRA-10M Dual-Path Flow');
  const [studioSpec, setStudioSpec] = useState('User Query -> L6 NL Parser -> 16384 SimHash -> SI8 XOR Lock');
  const chatScrollRef = useRef(null);

  useEffect(() => {
    async function hydrateHistory() {
      const { ok, data } = await api.chatSessions();
      if (ok && Array.isArray(data.sessions) && data.sessions.length > 0) {
        setSessions(data.sessions);
        if (typeof window !== 'undefined') {
          window.localStorage?.setItem(LS_SESSIONS_KEY, JSON.stringify(data.sessions));
        }
        const target = data.sessions.find((s) => s.session_id === sessionId) || data.sessions[0];
        if (target) {
          setSessionId(target.session_id);
          const det = await api.getChatSession(target.session_id);
          if (det.ok && Array.isArray(det.data.messages)) {
            setMessages(det.data.messages);
            return;
          }
        }
      }
      if (typeof window !== 'undefined') {
        try {
          const cached = JSON.parse(window.localStorage?.getItem(LS_SESSIONS_KEY) || '[]');
          if (Array.isArray(cached)) setSessions(cached);
          const cachedMsgs = JSON.parse(window.localStorage?.getItem(`sutra_msgs_${sessionId}`) || '[]');
          if (Array.isArray(cachedMsgs)) setMessages(cachedMsgs);
        } catch {
          // ignore localStorage parse error
        }
      }
    }
    hydrateHistory();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (typeof window !== 'undefined') {
      window.localStorage?.setItem(LS_ACTIVE_SID_KEY, sessionId);
      window.localStorage?.setItem(`sutra_msgs_${sessionId}`, JSON.stringify(messages));
    }
  }, [sessionId, messages]);

  useEffect(() => {
    const el = chatScrollRef.current;
    if (el) {
      el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' });
    }
  }, [messages.length]);

  function createSampleFrame(bg, accent, label) {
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

  async function submitQuery(text, mode = 'text') {
    const trimmed = text.trim();
    if (!trimmed || busy) return;
    setBusy(true);
    setMessages((prev) => [...prev, { role: 'user', mode, text: trimmed }]);

    const { statusCode, data } = await api.chat({
      query: trimmed,
      mode,
      tier: activeTier,
      client_id: 'web-console',
      session_id: sessionId,
    });
    if (data.session_id) setSessionId(data.session_id);
    const { ok: sOk, data: sList } = await api.chatSessions();
    if (sOk && Array.isArray(sList.sessions)) setSessions(sList.sessions);

    const entry = {
      role: 'sutra',
      statusCode,
      status: data.status || 'ERROR',
      text: data.answer_text || data.detail || 'Request failed',
      latency: data.latency_ms,
      tokens: data.tokens_used_world_kb ?? 0,
      externalCalls: data.external_api_calls ?? 0,
      trace: data.dual_path_trace || {},
      newModelId: data.new_3d_model_id,
    };

    setMessages((prev) => [...prev, entry]);
    if (entry.trace && Object.keys(entry.trace).length > 0) {
      setSelectedTrace(entry.trace);
    }
    if (data.detected_formula || entry.text) {
      setStudioTitle(`Chat: ${trimmed.slice(0, 36)}`);
      setStudioSpec(data.detected_formula || `${trimmed} -> ${data.status} -> ${data.exact_value ?? 'Verified'}`);
    }
    setBusy(false);
    if (onDataChanged) onDataChanged();
  }

  async function quickChatImageScan(file = null) {
    setBusy(true);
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
      b64 = createSampleFrame('#0f294a', '#38bdf8', 'CAM_SCAN');
    }
    setMessages((prev) => [...prev, { role: 'user', mode: 'camera/image', text: `[Image Scan] ${title}` }]);
    const { data } = await api.uploadImage({
      title,
      subject: title.toLowerCase().replace(/[^a-z0-9]+/g, '_').slice(0, 24) || 'cam_snap',
      image_b64: b64,
      attached_value: 24.0,
      attached_unit: 'VOLT',
      source_tier: 'USER_PIN',
      tier: activeTier,
      client_id: 'chat-scan',
    });
    const text = data.paused
      ? data.safe_alert
      : `${data.status}: '${data.record?.title}' retained (256b sig=${data.record?.sig_hex?.slice(0, 18)}..., RAM=${data.ram_used_pct}%, 0 B raw RGB)`;
    setMessages((prev) => [...prev, { role: 'sutra', status: data.status, text, latency: 5.0, tokens: 0, externalCalls: 0 }]);
    setBusy(false);
    if (onDataChanged) onDataChanged();
  }

  async function quickChatVideoScan() {
    setBusy(true);
    setMessages((prev) => [...prev, { role: 'user', mode: 'video-scan', text: '[Video Key-Frame Scan] Motor Telemetry Clip' }]);
    const frames = [
      { timestamp_s: 0.0, image_b64: createSampleFrame('#0a1b33', '#34d399', 'VID_T0') },
      { timestamp_s: 1.0, image_b64: createSampleFrame('#162447', '#fbbf24', 'VID_T1') },
    ];
    const { data } = await api.uploadVideo({
      title: 'Chat Live Video Scan',
      subject: 'chat_video_scan',
      duration_sec: 2.0,
      frames,
      attached_value: 420.0,
      attached_unit: 'HZ',
      source_tier: 'USER_PIN',
      tier: activeTier,
      client_id: 'chat-scan',
    });
    const text = data.paused
      ? data.safe_alert
      : `${data.status}: ${data.record?.keyframe_count} keyframes retained cleanly in SoA/CSR (RAM=${data.ram_used_pct}% < 75%, 0 B raw RGB).`;
    setMessages((prev) => [...prev, { role: 'sutra', status: data.status, text, latency: 8.0, tokens: 0, externalCalls: 0 }]);
    setBusy(false);
    if (onDataChanged) onDataChanged();
  }

  function startVoiceInput() {
    if (typeof window === 'undefined') return;
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRec) {
      setVoiceNote('Browser SpeechRecognition unavailable here — simulated Hinglish voice query injected.');
      const sample = 'prakash ki gati kitni hai?';
      setQuery(sample);
      submitQuery(sample, 'voice');
      return;
    }
    try {
      const rec = new SpeechRec();
      rec.lang = 'en-IN';
      rec.interimResults = false;
      setListening(true);
      setVoiceNote('Listening via microphone...');
      rec.onresult = (ev) => {
        const spoken = ev.results?.[0]?.[0]?.transcript || '';
        setQuery(spoken);
        setVoiceNote(`Captured voice: "${spoken}"`);
        setListening(false);
        if (spoken) submitQuery(spoken, 'voice');
      };
      rec.onerror = () => {
        setListening(false);
        setVoiceNote('Microphone capture blocked or silent — use text input or preset buttons.');
      };
      rec.onend = () => setListening(false);
      rec.start();
    } catch {
      setListening(false);
      setVoiceNote('Voice API could not start in this browser tab.');
    }
  }

  const chA = selectedTrace?.step1_receptor?.channel_a_bypass || [];
  const chB = selectedTrace?.step1_receptor?.channel_b_simhash || {};
  const l6 = selectedTrace?.step1_receptor?.l6_nl_parser || {};
  const router = selectedTrace?.step2_router || {};
  const solver = selectedTrace?.step2_solver || {};
  const lock = selectedTrace?.step3_final_lock || {};
  const procRamMb = health?.process_ram_mb ?? health?.watchdog?.rss_mb ?? 0;
  const scanAllowed = health?.media_scan_allowed !== false;

  async function handleNewChat() {
    const { ok, data } = await api.createChatSession({ title: 'New Chat' });
    const newId = ok && data.session_id ? data.session_id : `chat_${Date.now().toString(36)}`;
    setSessionId(newId);
    setMessages([]);
    setSelectedTrace(null);
    const { ok: sOk, data: sList } = await api.chatSessions();
    if (sOk && Array.isArray(sList.sessions)) setSessions(sList.sessions);
  }

  async function handleSelectSession(sid) {
    setSessionId(sid);
    const det = await api.getChatSession(sid);
    if (det.ok && Array.isArray(det.data.messages)) {
      setMessages(det.data.messages);
    }
  }

  async function handleDeleteSession(sid, ev) {
    ev.stopPropagation();
    await api.deleteChatSession(sid);
    const next = sessions.filter((s) => s.session_id !== sid);
    setSessions(next);
    if (sid === sessionId) {
      if (next.length > 0) await handleSelectSession(next[0].session_id);
      else await handleNewChat();
    }
  }

  return (
    <div className={`chat-shell ${sidebarOpen ? '' : 'collapsed'}`}>
      {sidebarOpen && (
        <aside className="chat-sidebar">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 6 }}>
            <strong style={{ fontSize: 13.5, color: 'var(--cyan)' }}>Chat History</strong>
            <button type="button" className="btn" style={{ padding: '4px 8px', fontSize: 11 }} onClick={() => setSidebarOpen(false)}>Hide</button>
          </div>
          <button type="button" className="btn btn-primary" onClick={handleNewChat}>+ New Chat</button>
          <div style={{ overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 6 }}>
            {sessions.length === 0 && <div style={{ fontSize: 12, color: 'var(--muted)' }}>Saved sessions appear here automatically.</div>}
            {sessions.map((s) => (
              <div
                key={s.session_id}
                role="button"
                tabIndex={0}
                onClick={() => handleSelectSession(s.session_id)}
                className={`session-item ${s.session_id === sessionId ? 'active' : ''}`}
              >
                <div style={{ minWidth: 0 }}>
                  <div style={{ fontSize: 12, fontWeight: 600, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                    {s.title || 'New Chat'}
                  </div>
                  <div className="mono" style={{ fontSize: 10.5, color: 'var(--muted)' }}>
                    {s.message_count ?? 0} msgs
                  </div>
                </div>
                <button type="button" className="btn" style={{ padding: '2px 6px', fontSize: 10.5 }} onClick={(ev) => handleDeleteSession(s.session_id, ev)}>x</button>
              </div>
            ))}
          </div>
        </aside>
      )}
      <div className="grid-2" style={{ alignItems: 'start' }}>
      <div className="card">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10, gap: 8, flexWrap: 'wrap' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            {!sidebarOpen && (
              <button type="button" className="btn" style={{ padding: '5px 9px', fontSize: 11.5 }} onClick={() => setSidebarOpen(true)}>History</button>
            )}
            <div>
              <h2 style={{ margin: 0, fontSize: 16 }}>Screen 1 · Natural Chat, Voice &amp; Camera/Video Scan</h2>
              <div style={{ fontSize: 12, color: 'var(--muted)' }}>
                L6 Hinglish/English + Open-Data Router (IST / Open-Meteo / Wiki / PubChem)
              </div>
            </div>
          </div>
          <span className={`pill ${scanAllowed ? 'ok' : 'err'}`}>
            SUTRA RAM: {procRamMb} / 500 MB ({scanAllowed ? 'Scan Ready' : 'Scan Paused'})
          </span>
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginBottom: 10 }}>
          {PRESET_QUERIES.map((p) => (
            <button
              key={p.label}
              className="btn"
              style={{ fontSize: 11.5, padding: '5px 9px' }}
              onClick={() => {
                setQuery(p.q);
                submitQuery(p.q, 'text');
              }}
            >
              {p.label}
            </button>
          ))}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            submitQuery(query, 'text');
          }}
          style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginBottom: 8 }}
        >
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Ask in Hindi/Hinglish/English (e.g. prakash ki gati kya hai?)..."
            style={{ flex: 1, minWidth: 220 }}
          />
          <button type="button" className="btn" onClick={startVoiceInput}>
            {listening ? 'Listening...' : 'Voice Mic'}
          </button>
          <button type="submit" className="btn btn-primary" disabled={busy}>
            {busy ? 'Solving...' : 'Execute'}
          </button>
        </form>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center', marginBottom: 8 }}>
          <label className="btn" style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
            Upload Camera/Image
            <input
              type="file"
              accept="image/*"
              capture="environment"
              style={{ display: 'none' }}
              onChange={(e) => e.target.files?.[0] && quickChatImageScan(e.target.files[0])}
            />
          </label>
          <button type="button" className="btn" onClick={() => quickChatImageScan(null)}>
            Live Image Scan
          </button>
          <button type="button" className="btn" onClick={quickChatVideoScan}>
            Live Video Scan (RAM &lt; 500 MB)
          </button>
          <button type="button" className="btn btn-primary" onClick={() => setShowStudio((v) => !v)}>
            {showStudio ? 'Hide Diagram Studio' : 'Diagram / Plot Studio (0-API)'}
          </button>
        </div>

        {voiceNote && <div style={{ fontSize: 11.5, color: 'var(--amber)', marginBottom: 8 }}>{voiceNote}</div>}

        <div
          ref={chatScrollRef}
          style={{
            minHeight: 280,
            maxHeight: 400,
            overflowY: 'auto',
            display: 'flex',
            flexDirection: 'column',
            gap: 8,
            padding: 8,
            borderRadius: 10,
            background: '#070d1b',
            border: '1px solid var(--border)',
          }}
        >
          {messages.length === 0 && (
            <div style={{ color: 'var(--muted)', fontSize: 13, padding: 14 }}>
              Ask naturally in Hindi/Hinglish or English, or run Camera/Image &amp; Video scans directly from Chat.
            </div>
          )}
          {messages.map((m, idx) => (
            <div
              key={idx}
              style={{
                padding: '9px 12px',
                borderRadius: 10,
                background: m.role === 'user' ? 'rgba(56, 189, 248, 0.12)' : 'rgba(17, 28, 53, 0.9)',
                border: `1px solid ${m.role === 'user' ? 'rgba(56,189,248,0.3)' : 'var(--border)'}`,
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11, marginBottom: 4 }}>
                <span className="mono" style={{ fontWeight: 700, color: m.role === 'user' ? 'var(--cyan)' : 'var(--emerald)' }}>
                  {m.role === 'user' ? `USER (${m.mode.toUpperCase()})` : `SUTRA BOSS · ${m.status}`}
                </span>
                {m.role === 'sutra' && (
                  <span className="mono" style={{ color: 'var(--muted)' }}>
                    {m.latency} ms | {m.tokens} tokens | External APIs: {m.externalCalls}
                  </span>
                )}
              </div>
              <div style={{ fontSize: 13, lineHeight: 1.45 }}>{m.text}</div>
              {m.newModelId && (
                <div style={{ fontSize: 11.5, color: 'var(--amber)', marginTop: 4 }}>
                  Auto-3D Model generated in 3D Engineering Lab: <span className="mono">{m.newModelId}</span>
                </div>
              )}
            </div>
          ))}
        </div>
      </div>

      <div className="card">
        <h2 style={{ margin: '0 0 10px', fontSize: 16 }}>Live L6 + Dual-Path Verification Trace</h2>
        {!selectedTrace ? (
          <div style={{ color: 'var(--muted)', fontSize: 13 }}>Run any natural query to inspect L6 NL slots, Channel-A SI8 math, Top-8 SimHash routing, and Final Lock.</div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div className="stat-box">
              <div className="stat-label">Step 1 · L6 Lightweight NL Parser &amp; Receptor</div>
              <div style={{ fontSize: 12, marginTop: 5 }}>
                <b>Style:</b> <span className="mono">{l6.language_style || 'EN'}</span> |{' '}
                <b>L6 Hints:</b> <span className="mono" style={{ color: 'var(--emerald)' }}>{(l6.concept_hints || []).join(', ') || 'None'}</span>
              </div>
              <div style={{ fontSize: 12, marginTop: 4 }}>
                <b>Channel-A Bypass:</b>{' '}
                {chA.length > 0 ? chA.map((q, i) => (
                  <span key={i} className="pill ok mono" style={{ marginRight: 5 }}>
                    {q.exact} {q.unit} (SI8#{q.si8_id})
                  </span>
                )) : <span style={{ color: 'var(--muted)' }}>No numbers</span>}
              </div>
              <div style={{ fontSize: 11.5, marginTop: 6, color: 'var(--cyan)', wordBreak: 'break-all' }}>
                <b>256-bit SimHash:</b> <span className="mono">{chB.signature_hex}</span>
              </div>
            </div>

            <div className="stat-box">
              <div className="stat-label">Step 2A · 16,384-Bucket Bitwise XOR Router (Top-8)</div>
              <div style={{ fontSize: 12, marginTop: 5 }}>
                Scanned <b>{router.buckets_total}</b> buckets in <b>{router.route_latency_ms} ms</b> → Top-8 hold <b>{router.nodes_scanned_in_top8}</b> nodes
              </div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5, marginTop: 6 }}>
                {(router.top_buckets || []).map((b) => (
                  <span key={b.bucket_id} className="pill info mono" style={{ fontSize: 11 }}>
                    B#{b.bucket_id} ({b.similarity_pct}%, n={b.node_count})
                  </span>
                ))}
              </div>
            </div>

            <div className="stat-box">
              <div className="stat-label">Step 2B · Verification &amp; Conflict Guard</div>
              <div style={{ fontSize: 12.5, marginTop: 4 }}>
                <b>Verdict:</b>{' '}
                <span className={`pill ${solver.verdict === 'DIMENSIONAL_ERROR' ? 'err' : solver.verdict === 'UNKNOWN_BOUNDED' ? 'warn' : 'ok'}`}>
                  {solver.verdict}
                </span>
              </div>
              <pre className="mono" style={{ margin: '8px 0 0', padding: 8, borderRadius: 8, background: '#050914', fontSize: 11, overflowX: 'auto', maxHeight: 140 }}>
                {JSON.stringify(solver.details, null, 2)}
              </pre>
            </div>

            <div className="stat-box">
              <div className="stat-label">Step 3 · Final Answer Lock (0 ULP • Zero External API)</div>
              <div style={{ fontSize: 13, marginTop: 5 }}>
                <b>Locked:</b> <span className="mono" style={{ color: 'var(--emerald)' }}>{lock.exact_str ?? 'NONE'} {lock.unit ?? ''}</span> |{' '}
                <b>Latency:</b> <span className="mono">{lock.total_latency_ms} ms</span>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
    {showStudio && (
      <div style={{ marginTop: 14 }}>
        <ZeroApiDiagramStudio
          defaultTitle={studioTitle}
          defaultSpec={studioSpec}
          activeTier={activeTier}
          onVaultSaved={onDataChanged}
        />
      </div>
    )}
    </div>
  );
}
