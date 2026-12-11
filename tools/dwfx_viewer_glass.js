// Run in the page of https://www.innerscene.com/tools/dwf-viewer after the user has dropped the .dwfx (Project A v10, 9 Dec 2026).
// 1) find the three.js scene through the React fiber of the canvas' ancestors, 2) collect every transparent (glass) mesh,
// 3) merge panes per wall plane into rectangles, 4) return 'AX,plane,a0,a1,y0,y1;...' for windows_from_3d.py
// (plane/a0/a1 in 100 mm, y in 50 mm; Revit mm frame: x = plan x, z = -plan y, y = height). The user must load the file.
(() => {
  let scn = null; const seen = new WeakSet();
  const scan = (o, d) => { if (scn || !o || typeof o !== 'object' || d > 25 || seen.has(o)) return; seen.add(o);
    if (o.isScene) { scn = o; return; } let ks; try { ks = Object.keys(o) } catch (e) { return }
    for (const k of ks) { if (k === '_owner') continue; let v; try { v = o[k] } catch (e) { continue } if (v && typeof v === 'object') scan(v, d + 1); if (scn) return; } };
  let el = document.querySelector('canvas'); while (el && !scn) { for (const k of Object.keys(el)) if (k.startsWith('__react')) scan(el[k], 0); el = el.parentElement; }
  const v = new (scn.position.constructor)(); const G = new Map(); scn.updateMatrixWorld(true);
  scn.traverse(m => { if (!m.isMesh) return; const mat = Array.isArray(m.material) ? m.material[0] : m.material;
    if (!mat || !(mat.transparent || (mat.opacity ?? 1) < 0.95)) return; let b; try { if (!m.geometry.boundingBox) m.geometry.computeBoundingBox(); b = m.geometry.boundingBox } catch (e) { return } if (!b) return;
    let mn = [1e30, 1e30, 1e30], mx = [-1e30, -1e30, -1e30];
    for (const x of [b.min.x, b.max.x]) for (const y of [b.min.y, b.max.y]) for (const z of [b.min.z, b.max.z]) { v.set(x, y, z).applyMatrix4(m.matrixWorld);
      mn = [Math.min(mn[0], v.x), Math.min(mn[1], v.y), Math.min(mn[2], v.z)]; mx = [Math.max(mx[0], v.x), Math.max(mx[1], v.y), Math.max(mx[2], v.z)]; }
    const dx = mx[0] - mn[0], dz = mx[2] - mn[2]; if (Math.min(dx, dz) > 400) return; let ax, pl, a0, a1;
    if (dx <= dz) { ax = 'X'; pl = Math.round((mn[0] + mx[0]) / 200); a0 = mn[2]; a1 = mx[2]; } else { ax = 'Z'; pl = Math.round((mn[2] + mx[2]) / 200); a0 = mn[0]; a1 = mx[0]; }
    const k = [ax, pl, Math.round(mn[1] / 50), Math.round(mx[1] / 50)].join('|'); if (!G.has(k)) G.set(k, []); G.get(k).push([a0, a1]); });
  const R = []; for (const [k, iv] of G) { iv.sort((a, b) => a[0] - b[0]); let cur = null; for (const q of iv) { if (cur && q[0] <= cur[1] + 250) cur[1] = Math.max(cur[1], q[1]); else { if (cur) R.push([k, cur]); cur = [...q]; } } if (cur) R.push([k, cur]); }
  let L = R.map(([k, iv]) => { const [ax, pl, y0, y1] = k.split('|'); return { ax, pl: +pl, a0: Math.round(iv[0] / 100), a1: Math.round(iv[1] / 100), y0: +y0, y1: +y1 }; });
  const byP = {}; for (const r of L) (byP[r.ax + '|' + r.pl] = byP[r.ax + '|' + r.pl] || []).push(r); const out = [];
  for (const p in byP) { const A = byP[p]; let ch = true; while (ch) { ch = false; outer: for (let i = 0; i < A.length; i++) for (let j = i + 1; j < A.length; j++) { const a = A[i], b = A[j];
      const ov = Math.min(a.a1, b.a1) - Math.max(a.a0, b.a0), w = Math.min(a.a1 - a.a0, b.a1 - b.a0), gap = Math.max(a.y0, b.y0) - Math.min(a.y1, b.y1);
      if (ov >= 0.5 * w && gap <= 4) { a.a0 = Math.min(a.a0, b.a0); a.a1 = Math.max(a.a1, b.a1); a.y0 = Math.min(a.y0, b.y0); a.y1 = Math.max(a.y1, b.y1); A.splice(j, 1); ch = true; break outer; } } }
    for (const r of A) out.push([r.ax, r.pl, r.a0, r.a1, r.y0, r.y1].join(',')); }
  return out.join(';');
})()
