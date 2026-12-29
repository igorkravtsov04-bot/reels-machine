import * as THREE from 'three';
import { TTFLoader } from 'three/examples/jsm/loaders/TTFLoader.js';
import { Font } from 'three/examples/jsm/loaders/FontLoader.js';
import { TextGeometry } from 'three/examples/jsm/geometries/TextGeometry.js';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js';

const COL = { coral: 0xff3c1c, white: 0xf6f3ee, black: 0x15151a, gold: 0xffb52e, grey: 0x8d8f99, green: 0x35c873, red: 0xe8231c, dark: 0x24242c };
const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
const eo = x => 1 - Math.pow(1 - clamp(x), 3);
const back = x => { x = clamp(x); const c = 1.6; return 1 + (c + 1) * Math.pow(x - 1, 3) + c * Math.pow(x - 1, 2); };
function rng(s) { let a = s >>> 0; return () => { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
const fonts = {};
let R, scene, cam, items, S, bgTex;

function mat(color, style = 'gloss') {
  const c = COL[color] ?? color;
  if (style === 'metal') return new THREE.MeshStandardMaterial({ color: c, metalness: 1, roughness: 0.22 });
  if (style === 'matte') return new THREE.MeshStandardMaterial({ color: c, roughness: 0.75 });
  return new THREE.MeshPhysicalMaterial({ color: c, roughness: 0.28, clearcoat: 1, clearcoatRoughness: 0.12 });
}
function geo(txt, size, depth, font, bevel = 1) {
  const g = new TextGeometry(txt, { font: fonts[font], size, depth, curveSegments: 5, bevelEnabled: bevel > 0, bevelThickness: size * 0.035 * bevel, bevelSize: size * 0.018 * bevel, bevelSegments: 3 });
  return g;
}
function adv(txt, size, font) { const f = fonts[font].data, k = size / f.resolution; let w = 0; for (const ch of txt) w += (f.glyphs[ch]?.ha ?? f.resolution * 0.3) * k; return w; }
// a line of text as separate extruded letters, centred on 0,0
function textGroup(o) {
  const font = o.font || 'osw'; let size = o.size || 2; const depth = (o.depth ?? 0.28) * size;
  const maxw = o.maxw || 9.4; const w0 = adv(o.text, size, font); if (w0 > maxw) size *= maxw / w0;
  const W = adv(o.text, size, font), g = new THREE.Group(); let x = -W / 2; const letters = [];
  const face = mat(o.color || 'white', o.style), side = mat(o.side || (o.color === 'coral' ? 0x9c1f0c : 0xb9b2a8), o.style);
  for (const ch of o.text) {
    const a = adv(ch, size, font);
    if (ch !== ' ') { const ge = geo(ch, size, depth, font); const m = new THREE.Mesh(ge, [face, side]); m.castShadow = m.receiveShadow = true;
      const p = new THREE.Group(); m.position.set(-a / 2, -size * 0.5, -depth / 2); p.add(m); p.position.x = x + a / 2; p.userData.x = p.position.x; g.add(p); letters.push(p); }
    x += a;
  }
  g.userData = { letters, W, size }; return g;
}
function flatText(txt, size, color, font = 'int', maxw = 99) { // thin text for cards
  const w = adv(txt, size, font); if (w > maxw) size *= maxw / w;
  const g = geo(txt, size, 0.02, font, 0); const m = new THREE.Mesh(g, new THREE.MeshBasicMaterial({ color: COL[color] ?? color, toneMapped: false })); m.userData.w = adv(txt, size, font); m.userData.size = size; return m;
}
const B = {
  text(o) { const g = textGroup(o); return { g, up(t, T) { const L = g.userData.letters; L.forEach((p, i) => { const k = (t - i * (o.stag ?? 0.045)) / 0.55, e = back(k);
        p.visible = k > 0; p.position.y = (o.anim === 'drop' ? 1 : -1) * (1 - e) * 2.2; p.rotation.x = (1 - eo(k)) * (o.anim === 'drop' ? -1.8 : 1.8); p.rotation.y = o.anim === 'spin' ? (1 - eo(k * 0.7)) * 5 : 0; p.scale.setScalar(Math.max(0.001, 0.4 + 0.6 * e)); }); } }; },
  bar(o) { const g = new THREE.Group(), m = new THREE.Mesh(new RoundedBoxGeometry(o.w || 2, o.h, o.d || 2, 5, 0.18), mat(o.color, o.style)); m.castShadow = m.receiveShadow = true; g.add(m);
    const lab = textGroup({ text: o.label, size: o.ls || 1, color: 'white', maxw: 3.6 }); g.add(lab); const sub = textGroup({ text: o.sub, size: 0.42, color: 'white', maxw: 3.4, depth: .15 }); sub.position.set(0, -0.55, 1.2); g.add(sub);
    return { g, up(t) { const e = eo(t / 0.9); m.scale.y = Math.max(0.01, e); m.position.y = o.h * e / 2; lab.position.y = o.h * e + 0.85; lab.scale.setScalar(Math.max(.001, back((t - .25) / .5))); sub.scale.setScalar(Math.max(.001, back((t - .1) / .4))); } }; },
  tile(o) { const w = o.w || 7.6, h = o.h || 1.5, g = new THREE.Group(), body = new THREE.Mesh(new RoundedBoxGeometry(w, h, 0.5, 5, 0.22), mat(o.color || 'white', o.style)); body.castShadow = body.receiveShadow = true; g.add(body);
    const tx = flatText(o.text, o.ts || h * 0.36, o.tc || (o.color === 'white' || !o.color ? 'black' : 'white'), 'int', w - (o.mark ? h + 0.9 : 0.8)); g.add(tx);
    tx.position.set(o.mark ? -w / 2 + h + 0.25 : -tx.userData.w / 2, -tx.userData.size * 0.37, 0.27); let mk, strike;
    if (o.mark) { mk = new THREE.Group(); const c = new THREE.Mesh(new THREE.CylinderGeometry(h * .3, h * .3, .22, 40), mat(o.mark === 'x' ? 'red' : o.mark === 'v' ? 'green' : 'coral')); c.rotation.x = Math.PI / 2; mk.add(c); const s = flatText(o.mark === 'x' ? '×' : o.mark === 'v' ? '✓' : o.mark, h * .36, 'white'); s.position.set(-s.userData.w / 2, -h * .13, .13); mk.add(s); mk.position.set(-w / 2 + h * .58, 0, .32); g.add(mk);
      if (o.mark === 'x' && o.strike !== false) { strike = new THREE.Mesh(new RoundedBoxGeometry(tx.userData.w + .3, .09, .06, 2, .03), mat('red')); g.add(strike); } }
    return { g, up(t) { const e = back(t / .55); body.parent.scale.setScalar(Math.max(.001, e)); g.rotation.x = (1 - eo(t / .7)) * 1.6; g.position.z += (1 - eo(t / .6)) * -4; if (mk) { mk.scale.setScalar(Math.max(.001, back((t - .35) / .4))); mk.rotation.y = (1 - eo((t - .35) / .7)) * 6; }
        if (strike) { const k = eo((t - .7) / .35); strike.scale.x = Math.max(.001, k); strike.position.set(tx.position.x + (tx.userData.w) * k / 2, 0, .33); } } }; },
  bubble(o) { // chat bubble; side: l|r
    const pad = .42, ts = o.ts || .46, lines = o.lines, ws = lines.map(l => adv(l, ts, 'int')), w = Math.max(...ws, 1.2) + pad * 2, h = lines.length * ts * 1.62 + pad * 1.35, g = new THREE.Group(), me = o.side === 'r';
    const b = new THREE.Mesh(new RoundedBoxGeometry(w, h, .42, 6, .2), mat(me ? 'coral' : 'white')); b.castShadow = b.receiveShadow = true; g.add(b);
    lines.forEach((l, i) => { const m = flatText(l, ts, me ? 'white' : 'black'); m.position.set(-w / 2 + pad, h / 2 - pad * .7 - ts * 1.05 - i * ts * 1.62, .23); g.add(m); });
    const px = (me ? 1 : -1) * (4.75 - w / 2); g.userData = { h, w }; return { g, h, px, up(t) { const e = back(t / .45); g.scale.setScalar(Math.max(.001, e)); g.rotation.y = (me ? -1 : 1) * (.18 + (1 - eo(t / .6)) * 1.2); g.rotation.x = -.05; g.position.x = px + (me ? 1 : -1) * (1 - eo(t / .5)) * 2; } }; },
  cup(o) { const g = new THREE.Group(); const pts = [[0, -2], [1.02, -2], [1.08, -1.95], [1.42, 1.6], [1.5, 1.66], [1.5, 1.74], [1.38, 1.76]].map(p => new THREE.Vector2(...p));
    const c = new THREE.Mesh(new THREE.LatheGeometry(pts, 64), mat('white', 'matte')); c.castShadow = c.receiveShadow = true; g.add(c);
    const sl = new THREE.Mesh(new THREE.CylinderGeometry(1.36, 1.2, 1.7, 64, 1, true), mat('coral', 'matte')); sl.position.y = -.15; sl.castShadow = true; g.add(sl);
    const lid = new THREE.Mesh(new THREE.LatheGeometry([[0, 2.12], [1.2, 2.12], [1.28, 2.06], [1.34, 1.84], [1.6, 1.82], [1.62, 1.62], [1.52, 1.6]].map(p => new THREE.Vector2(...p)), 64), mat('black')); lid.material.side = THREE.DoubleSide; lid.castShadow = true; g.add(lid);
    if (o.label) { const t = textGroup({ text: o.label, size: .8, color: 'white', maxw: 2, depth: .12 }); t.position.set(0, -.15, 1.32); g.add(t); }
    return { g, up(t) { g.scale.setScalar(Math.max(.001, back(t / .6)) * (o.scale || 1)); g.rotation.y = (1 - eo(t / 1.4)) * -7 + Math.sin(t * 1.3) * .25; g.rotation.z = Math.sin(t * 1.1) * .06 - .06; g.rotation.x = .16; } }; },
  arrow(o) { const s = new THREE.Shape(); s.moveTo(-1, -.3); s.lineTo(.2, -.3); s.lineTo(.2, -.75); s.lineTo(1.2, 0); s.lineTo(.2, .75); s.lineTo(.2, .3); s.lineTo(-1, .3); const ge = new THREE.ExtrudeGeometry(s, { depth: .35, bevelSize: .05, bevelThickness: .06, bevelSegments: 3 }); ge.translate(0, 0, -.17); const m = new THREE.Mesh(ge, mat(o.color || 'coral')); m.castShadow = true; const g = new THREE.Group(); g.add(m);
    return { g, up(t) { g.scale.setScalar(Math.max(.001, back(t / .5)) * (o.scale || 1)); m.rotation.x = (1 - eo(t / 1)) * 6; } }; },
  coins(o) { const g = new THREE.Group(), r = rng(o.seed || 1), n = o.n || 26, ge = new THREE.CylinderGeometry(.42, .42, .1, 36), ma = mat('gold', 'metal'), C = []; for (let i = 0; i < n; i++) { const m = new THREE.Mesh(ge, ma); g.add(m); C.push({ m, x: (r() - .5) * 11, z: -3 + r() * 5, v: 5 + r() * 4, d: r() * (o.spread ?? 2), a: r() * 6, w: 3 + r() * 6 }); }
    return { g, up(t) { for (const c of C) { const k = t - c.d; c.m.visible = k > 0; c.m.position.set(c.x, 11 - c.v * k * (1 + k * .5), c.z); c.m.rotation.set(c.a + c.w * k, c.a, c.w * k * .6); } } }; },
  snow(o) { const g = new THREE.Group(), r = rng(o.seed || 3), n = o.n || 120, ge = new THREE.IcosahedronGeometry(.07, 1), ma = new THREE.MeshStandardMaterial({ color: 0xffffff, emissive: 0xffffff, emissiveIntensity: .35, transparent: true, opacity: .9 }), im = new THREE.InstancedMesh(ge, ma, n), P = [], M = new THREE.Matrix4(), q = new THREE.Quaternion(); for (let i = 0; i < n; i++) P.push([(r() - .5) * 13, r() * 22, -4 + r() * 9, .8 + r() * 1.4, r() * 6, .5 + r() * 1.5]); g.add(im);
    return { g, up(t) { P.forEach((p, i) => { const y = 11 - ((p[1] + p[3] * t) % 22); M.compose(new THREE.Vector3(p[0] + Math.sin(t + p[4]) * .4, y, p[2]), q, new THREE.Vector3(p[5], p[5], p[5])); im.setMatrixAt(i, M); }); im.instanceMatrix.needsUpdate = true; } }; },
  confetti(o) { const g = new THREE.Group(), r = rng(o.seed || 5), C = [], ge = new THREE.BoxGeometry(.24, .4, .03), ms = ['coral', 'white', 'gold'].map(c => mat(c, c === 'gold' ? 'metal' : 'gloss')); for (let i = 0; i < (o.n || 90); i++) { const m = new THREE.Mesh(ge, ms[i % 3]), a = r() * Math.PI * 2, s = 6 + r() * 12; g.add(m); C.push({ m, vx: Math.cos(a) * s * .7, vy: 6 + r() * 14, vz: Math.sin(a) * s * .35, w: r() * 12, b: r() * 6 }); }
    return { g, up(t) { for (const c of C) { const f = (1 - Math.exp(-1.6 * t)) / 1.6; c.m.visible = t > 0; c.m.position.set(c.vx * f, c.vy * f - 1.9 * t * t, c.vz * f); c.m.rotation.set(c.b + c.w * t, c.w * t * .7, c.b); } } }; },
  digits(o) { // rolling year: static prefix + a digit cube that rolls from a to b
    const g = new THREE.Group(), s = o.size || 3.6, pre = textGroup({ text: o.pre, size: s, color: 'white', maxw: 99 }), a = textGroup({ text: o.a, size: s, color: 'white', maxw: 99 }), b = textGroup({ text: o.b, size: s, color: o.bc || 'coral', side: o.bc === 'gold' ? 0xb86f00 : undefined, maxw: 99 }), wP = pre.userData.W, wD = Math.max(a.userData.W, b.userData.W), tot = wP + wD; pre.position.x = -tot / 2 + wP / 2; const roll = new THREE.Group(); roll.position.x = tot / 2 - wD / 2; const R0 = s * .62; roll.position.z = -R0; a.position.z = R0; b.rotation.x = -Math.PI / 2; b.position.y = R0; roll.add(a, b); g.add(pre, roll); const k = Math.min(1, (o.maxw || 9) / tot);
    return { g, up(t) { const e = back(t / .6); g.scale.setScalar(Math.max(.001, e * k)); const q = back((t - o.roll) / .9); roll.rotation.x = clamp((t - o.roll) / .001) ? q * Math.PI / 2 : 0; a.visible = (t - o.roll) < .3; b.visible = t > o.roll; } }; },
};
window.initScene = async (spec) => {
  S = spec; if (!R) { R = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true }); document.body.appendChild(R.domElement); R.setPixelRatio(1); R.toneMapping = THREE.NeutralToneMapping; R.shadowMap.enabled = true; R.shadowMap.type = THREE.PCFSoftShadowMap; }
  R.toneMappingExposure = spec.exposure || 1.05; const W = spec.w || 1080, H = spec.h || 1920; R.setSize(W, H);
  for (const [k, u] of [['osw', 'osw.ttf'], ['int', 'int.otf']]) if (!fonts[k]) { const L = new TTFLoader(); L.reversed = k === 'int'; fonts[k] = new Font(L.parse(await (await fetch(u)).arrayBuffer())); }
  if (scene) { scene.traverse(o => { if (o.geometry) o.geometry.dispose(); const m = o.material; if (m) (Array.isArray(m) ? m : [m]).forEach(x => x.dispose()); }); scene.environment?.dispose(); bgTex?.dispose(); }
  scene = new THREE.Scene(); const pm = new THREE.PMREMGenerator(R); scene.environment = pm.fromScene(new RoomEnvironment(), .04).texture; pm.dispose(); scene.environmentIntensity = spec.env || .55;
  const fov = 30, FH = 19.2; cam = new THREE.PerspectiveCamera(fov, 1080 / 1920, .1, 100); cam.userData.d = FH / 2 / Math.tan(fov * Math.PI / 360); cam.position.z = cam.userData.d;
  if (H !== 1920 || spec.y0) cam.setViewOffset(1080, 1920, 0, spec.y0 || 0, W, H);
  const key = new THREE.DirectionalLight(0xfff1e2, 2.6); key.position.set(-5, 10, 12); key.castShadow = true; key.shadow.mapSize.set(1024, 1024); Object.assign(key.shadow.camera, { left: -8, right: 8, top: 11, bottom: -11, far: 40 }); key.shadow.radius = 6; key.shadow.bias = -.002; scene.add(key);
  const rim = new THREE.DirectionalLight(0xff5a3a, 2.2); rim.position.set(7, 3, -6); scene.add(rim);
  if (spec.bg) { const th = { dark: ['#3a1510', '#0c0b0f'], red: ['#ff5a38', '#a81d0c'], cream: ['#fffaf2', '#dcd2c4'], night: ['#2b2320', '#08070a'], wine: ['#5a1420', '#12060a'] }[spec.bg]; const c = document.createElement('canvas'); c.width = 270; c.height = 480; const x = c.getContext('2d'), gr = x.createRadialGradient(135, 190, 10, 135, 220, 330); gr.addColorStop(0, th[0]); gr.addColorStop(1, th[1]); x.fillStyle = gr; x.fillRect(0, 0, 270, 480); bgTex = new THREE.CanvasTexture(c); bgTex.colorSpace = THREE.SRGBColorSpace; scene.background = bgTex;
    const wall = new THREE.Mesh(new THREE.PlaneGeometry(40, 60), new THREE.ShadowMaterial({ opacity: .38 })); wall.position.z = -3.2; wall.receiveShadow = true; scene.add(wall); }
  items = spec.objs.map(o => { const it = B[o.type](o); it.o = o; const p = o.pos || [0, 0, 0]; it.p = p; scene.add(it.g); return it; });
  return true;
};
window.renderAt = (t, type, q) => {
  for (const it of items) { const o = it.o, tt = t - (o.at || 0), out = o.out ?? 1e9; it.g.visible = tt > 0 && t < out; if (!it.g.visible) continue;
    it.g.position.set(...it.p); it.g.rotation.set(0, 0, 0); it.up(tt);
    if (o.rot) { it.g.rotation.x += o.rot[0]; it.g.rotation.y += o.rot[1]; it.g.rotation.z += o.rot[2]; }
    if (o.sway !== 0) { it.g.rotation.y += Math.sin(t * 1.5 + (o.ph || 0)) * (o.sway ?? .16); it.g.position.y += Math.sin(t * 1.9 + (o.ph || 0)) * .06; }
    if (o.scroll) for (const [ts, dy] of o.scroll) it.g.position.y += dy * eo((t - ts) / .45);
    const k = (out - t) / .3; if (k < 1) { it.g.scale.multiplyScalar(Math.max(.001, eo(k))); it.g.rotation.y += (1 - k) * 1.2; } }
  const c = S.cam || {}; const d = cam.userData.d; cam.position.set(Math.sin(t * .5) * (c.sx ?? 1.1), Math.sin(t * .37) * .6 + (c.y || 0), d - (c.push || 0) * eo(t / S.dur)); cam.lookAt(0, 0, 0);
  R.render(scene, cam); return type ? R.domElement.toDataURL(type, q) : 1;
};
