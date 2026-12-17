'use client';

import { useEffect, useRef, useState } from 'react';
import { api } from '../lib/api';
import ZeroApiDiagramStudio from './ZeroApiDiagramStudio';

export default function EngineeringLab3D({ models, activeTier, onRefresh }) {
  const [selectedId, setSelectedId] = useState(models?.[0]?.model_id || null);
  const [title, setTitle] = useState('Custom Ohm + Power Harmonic Core');
  const [expr, setExpr] = useState('P = V * I * sin(omega * t)');
  const [snapNote, setSnapNote] = useState('');
  const hostRef = useRef(null);

  const activeModel = models.find((m) => m.model_id === selectedId) || models[0] || null;

  useEffect(() => {
    if (!activeModel && models.length > 0) {
      setSelectedId(models[0].model_id);
    }
  }, [models, activeModel]);

  useEffect(() => {
    const host = hostRef.current;
    if (!host || !activeModel || typeof window === 'undefined' || !window.THREE) return;

    const THREE = window.THREE;
    host.innerHTML = '';
    const w = host.clientWidth || 720;
    const h = 420;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x050a14);
    scene.fog = new THREE.FogExp2(0x050a14, 0.035);

    const camera = new THREE.PerspectiveCamera(48, w / h, 0.1, 120);
    const camPos = activeModel.camera?.pos || [6.5, 5.2, 7.2];
    camera.position.set(camPos[0], camPos[1], camPos[2]);

    const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
    renderer.setSize(w, h);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    host.appendChild(renderer.domElement);

    let controls = null;
    if (THREE.OrbitControls) {
      controls = new THREE.OrbitControls(camera, renderer.domElement);
      controls.enableDamping = true;
      const tgt = activeModel.camera?.target || [0, 0.8, 0];
      controls.target.set(tgt[0], tgt[1], tgt[2]);
    }

    scene.add(new THREE.AmbientLight(0x94a3b8, 0.85));
    const dir1 = new THREE.DirectionalLight(0xe0f2fe, 1.25);
    dir1.position.set(8, 12, 8);
    scene.add(dir1);
    const dir2 = new THREE.DirectionalLight(0x34d399, 0.7);
    dir2.position.set(-8, 6, -6);
    scene.add(dir2);

    const grid = new THREE.GridHelper(12, 16, 0x1e3a5f, 0x0f172a);
    grid.position.y = -1.2;
    scene.add(grid);

    const root = new THREE.Group();
    scene.add(root);

    // Render nodes from blueprint
    (activeModel.primitives || []).forEach((p) => {
      let geo;
      if (p.shape === 'octahedron') geo = new THREE.OctahedronGeometry(0.62);
      else if (p.shape === 'cylinder') geo = new THREE.CylinderGeometry(0.55, 0.55, 0.85, 20);
      else if (p.shape === 'torus') geo = new THREE.TorusGeometry(0.5, 0.17, 14, 28);
      else geo = new THREE.BoxGeometry(p.scale?.[0] || 1.0, p.scale?.[1] || 0.75, p.scale?.[2] || 1.0);

      const mat = new THREE.MeshStandardMaterial({
        color: p.color || '#38bdf8',
        emissive: p.color || '#38bdf8',
        emissiveIntensity: 0.28,
        metalness: 0.45,
        roughness: 0.3,
      });
      const mesh = new THREE.Mesh(geo, mat);
      mesh.position.set(p.pos[0], p.pos[1], p.pos[2]);
      root.add(mesh);
    });

    // Render bus links
    (activeModel.links || []).forEach((lk) => {
      const pts = [
        new THREE.Vector3(lk.from[0], lk.from[1], lk.from[2]),
        new THREE.Vector3(lk.to[0], lk.to[1], lk.to[2]),
      ];
      const lineGeo = new THREE.BufferGeometry().setFromPoints(pts);
      const lineMat = new THREE.LineBasicMaterial({ color: lk.color || '#34d399' });
      root.add(new THREE.Line(lineGeo, lineMat));
    });

    // Render parametric manifold curve
    const curvePts = (activeModel.manifold_curve || []).map((v) => new THREE.Vector3(v[0], v[1], v[2]));
    if (curvePts.length >= 2) {
      const curve = new THREE.CatmullRomCurve3(curvePts);
      const tubeGeo = new THREE.TubeGeometry(curve, Math.max(20, curvePts.length * 2), 0.075, 10, false);
      const tubeMat = new THREE.MeshStandardMaterial({
        color: 0xfbbf24,
        emissive: 0xf59e0b,
        emissiveIntensity: 0.45,
        metalness: 0.3,
        roughness: 0.25,
      });
      root.add(new THREE.Mesh(tubeGeo, tubeMat));
    }

    let raf = 0;
    const animate = () => {
      raf = requestAnimationFrame(animate);
      root.rotation.y += 0.0028;
      if (controls) controls.update();
      renderer.render(scene, camera);
    };
    animate();

    const onResize = () => {
      if (!host) return;
      const nw = host.clientWidth || 720;
      camera.aspect = nw / h;
      camera.updateProjectionMatrix();
      renderer.setSize(nw, h);
    };
    window.addEventListener('resize', onResize);

    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener('resize', onResize);
      renderer.dispose();
    };
  }, [activeModel]);

  async function handleGenerate(e) {
    e.preventDefault();
    const { data } = await api.generate3d({
      title,
      expression: expr,
      tier: activeTier,
    });
    setSelectedId(data.model_id);
    onRefresh();
  }

  function captureWebglSnapshot() {
    const glCanvas = hostRef.current?.querySelector('canvas');
    if (!glCanvas || !activeModel) return;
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
    ctx.fillText(activeModel.title || 'SUTRA 3D Blueprint', 22, 30);
    ctx.fillStyle = '#fbbf24';
    ctx.font = '13px monospace';
    ctx.fillText(activeModel.expression || '', 22, 52);
    ctx.fillStyle = '#34d399';
    ctx.font = '12px monospace';
    ctx.fillText(`Model: ${activeModel.model_id} | 0-API WebGL Snapshot`, 22, 550);
    ctx.fillStyle = '#94a3b8';
    ctx.fillText((activeModel.summary_report || '').slice(0, 96), 22, 576);
    const a = document.createElement('a');
    a.href = out.toDataURL('image/png');
    a.download = `sutra_3d_${activeModel.model_id}.png`;
    a.click();
    setSnapNote(`Downloaded 3D Snapshot PNG (${activeModel.model_id}).`);
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
    <div className="grid-2" style={{ alignItems: 'start' }}>
      <div className="card">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
          <div>
            <h2 style={{ margin: 0, fontSize: 16 }}>Screen 4 · Auto-Generated 3D Engineering Lab (WebGL)</h2>
            <div style={{ fontSize: 12, color: 'var(--muted)' }}>
              Drag to rotate • Scroll to zoom • Synthesized automatically from verified laws &amp; equations
            </div>
          </div>
          {activeModel && <span className="pill ok mono">{activeModel.model_id}</span>}
        </div>

        <div
          ref={hostRef}
          style={{
            width: '100%',
            height: 420,
            borderRadius: 12,
            overflow: 'hidden',
            border: '1px solid var(--border)',
            background: '#050a14',
          }}
        />

        {activeModel && (
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginTop: 10, alignItems: 'center' }}>
            <button type="button" className="btn btn-primary" onClick={captureWebglSnapshot}>
              Capture Live 3D Snapshot Card (PNG)
            </button>
            {snapNote && <span className="pill ok">{snapNote}</span>}
          </div>
        )}

        {activeModel && (
          <div className="stat-box" style={{ marginTop: 10 }}>
            <div className="stat-label">{activeModel.title} — Engineering Summary Report</div>
            <div className="mono" style={{ fontSize: 12, color: 'var(--amber)', marginTop: 4 }}>{activeModel.expression}</div>
            <div style={{ fontSize: 12.5, marginTop: 6 }}>{activeModel.summary_report}</div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginTop: 8 }}>
              {(activeModel.primitives || []).map((p) => (
                <span key={p.id} className="pill info" style={{ fontSize: 11 }}>
                  <span style={{ width: 8, height: 8, borderRadius: '50%', background: p.color, display: 'inline-block' }} />
                  {p.label} ({p.metric})
                </span>
              ))}
            </div>
          </div>
        )}
      </div>

      <div className="card">
        <h3 style={{ margin: '0 0 8px', fontSize: 15 }}>Synthesize Custom Equation into 3D Model</h3>
        <form onSubmit={handleGenerate} style={{ display: 'flex', flexDirection: 'column', gap: 8, marginBottom: 14 }}>
          <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Blueprint title" />
          <input value={expr} onChange={(e) => setExpr(e.target.value)} placeholder="Mathematical equation / relation" />
          <button type="submit" className="btn btn-primary">Generate 3D WebGL Model + Summary</button>
        </form>

        <h3 style={{ margin: '0 0 8px', fontSize: 15 }}>Stored 3D Blueprints ({models.length})</h3>
        <div style={{ maxHeight: 330, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 7 }}>
          {models.map((m) => (
            <button
              key={m.model_id}
              onClick={() => setSelectedId(m.model_id)}
              className="stat-box"
              style={{
                textAlign: 'left',
                cursor: 'pointer',
                borderColor: activeModel?.model_id === m.model_id ? 'var(--cyan)' : 'var(--border)',
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <strong style={{ fontSize: 13 }}>{m.title}</strong>
                <span className="pill info mono">{m.tier}</span>
              </div>
              <div className="mono" style={{ fontSize: 11.5, color: 'var(--amber)', marginTop: 3 }}>{m.expression}</div>
            </button>
          ))}
        </div>
      </div>
    </div>

    <ZeroApiDiagramStudio
      defaultTitle={activeModel?.title || title}
      defaultSpec={activeModel?.expression || expr}
      activeTier={activeTier}
      onVaultSaved={onRefresh}
    />
    </div>
  );
}
