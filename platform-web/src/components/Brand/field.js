import { makeShoreMaterial } from './shore-glints.js';
import { createFlight, glint } from './flight.js';

const tau = Math.PI * 2;
const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
const smooth = (x) => {
  x = clamp(x);
  return x * x * (3 - 2 * x);
};
function noise(seed) {
  return () => (seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 4294967296;
}
let geography;
const flight = createFlight();

function glow(c, x, y, rx, ry, tint, opacity) {
  c.save();
  c.translate(x, y);
  c.scale(rx, ry);
  const wash = c.createRadialGradient(0, 0, 0, 0, 0, 1);
  wash.addColorStop(0, tint);
  wash.addColorStop(1, tint + '00');
  c.globalAlpha = opacity;
  c.fillStyle = wash;
  c.fillRect(-1, -1, 2, 2);
  c.restore();
}

// The origin and elapsed distance of a wave are shared by the water, reflections
// and coastline material. A section of coast has no separate reveal animation.
export function mountLake(canvas, home = false) {
  const ctx = canvas.getContext('2d');
  const base = document.createElement('canvas'),
    sky = base.getContext('2d');
  const particles = document.createElement('canvas'),
    dust = particles.getContext('2d');
  const reduce = matchMedia('(prefers-reduced-motion: reduce)');
  const firstContact = 2.15,
    interval = 11.8;
  let nextContact = firstContact,
    time = 0,
    last = 0,
    frame = 0,
    alive = true,
    visible = true,
    paused = false;
  let w, h, dpr, originX, originY, planeWidth, planeDepth, compact, dark;
  let high = [],
    grains = [],
    sparks = [],
    mist = [],
    ripples = [],
    energy,
    colors,
    image,
    packed,
    sw,
    sh;
  const root = document.documentElement;
  geography ??= makeShoreMaterial();

  function palette() {
    dark = root.dataset.theme === 'dark';
    colors = new Uint32Array(256);
    for (let i = 1; i < 256; i++) {
      const v = i / 255;
      const r = dark ? 61 + 182 * v : 45 - 38 * v,
        g = dark ? 132 + 114 * v : 141 - 58 * v,
        b = dark ? 217 + 38 * v : 211 - 42 * v;
      colors[i] = (i << 24) | (Math.round(b) << 16) | (Math.round(g) << 8) | Math.round(r);
    }
    sky.setTransform(dpr, 0, 0, dpr, 0, 0);
    sky.clearRect(0, 0, w, h);
    sky.fillStyle = dark ? (home ? '#07090f' : '#020409') : home ? '#f6f9fc' : '#eff5fa';
    sky.fillRect(0, 0, w, h);
    const x = originX,
      y = originY;
    if (home && !dark) {
      // Pearl-grey, the same temperature as the platform's original paper and chrome.
      glow(sky, x + 0.1 * w, y - 0.06 * h, 0.43 * w, h * 0.85, '#cddbeb', 0.72);
      glow(sky, x, y + 0.13 * h, w * 0.32, 0.32 * h, '#9eb7d1', 0.64);
      glow(sky, x, y - 0.1 * h, 0.19 * w, 0.32 * h, '#fffdf9', 0.97);
      glow(sky, x, y, w * 0.15, h * 0.13, '#ffffff', 0.93);
      glow(sky, 0, h * 0.26, w * 0.39, h * 0.87, '#ffffff', 0.94);
    } else if (dark) {
      if (!home) {
        glow(sky, w * 0.24, h * 0.21, w * 0.41, h * 0.59, '#141f33', 0.33);
        glow(sky, 0, h * 0.8, w * 0.42, h * 0.37, '#1f3857', 0.29);
        glow(sky, w * 0.69, h * 0.44, w * 0.41, h * 0.57, '#09182e', 0.76);
        glow(sky, w * 0.91, h * 0.09, w * 0.25, h * 0.32, '#121a2d', 0.26);
      }
      glow(sky, x, y - 0.076 * h, w * 0.36, h * 0.42, '#1a3660', 0.45);
      glow(sky, x - 0.14 * w, y + 0.09 * h, w * 0.32, h * 0.27, '#252b55', 0.32);
      glow(sky, x + 0.17 * w, y - 0.1 * h, w * 0.26, h * 0.29, '#282242', 0.3);
      glow(sky, x, y, w * 0.24, h * 0.105, '#155e89', 0.39);
      glow(sky, x, y, w * 0.105, h * 0.018, '#9ccffb', 0.3);
    } else {
      if (!compact) {
        glow(sky, 0, h * 0.73, w * 0.42, h * 0.38, '#a6c7e4', 0.42);
        glow(sky, w * 0.19, h * 0.94, w * 0.33, h * 0.23, '#b7cde5', 0.47);
        glow(sky, w * 0.036, h * 0.19, w * 0.22, h * 0.33, '#bfd4ed', 0.4);
      }
      glow(sky, x, y - 0.21 * h, 0.43 * w, 0.53 * h, '#cbe1f5', 0.78);
      glow(sky, x + 0.15 * w, y - 0.07 * h, 0.34 * w, 0.45 * h, '#9bbfe0', 0.58);
      glow(sky, x, y + 0.1 * h, 0.41 * w, 0.29 * h, '#719ec5', 0.58);
      glow(sky, x - 0.03 * w, y - 0.13 * h, 0.23 * w, 0.31 * h, '#fffdf6', 0.94);
      glow(sky, x, y - 0.08 * h, 0.31 * w, 0.1 * h, '#ffffff', 0.91);
      glow(sky, x - 0.13 * w, y + 0.08 * h, 0.22 * w, 0.24 * h, '#a4d4e3', 0.4);
      glow(sky, x + 0.12 * w, y + 0.19 * h, 0.29 * w, 0.18 * h, '#b0bdda', 0.41);
      glow(sky, x, y, w * 0.24, h * 0.09, '#ffffff', 0.95);
    }
  }
  function seed() {
    const rand = noise(14276);
    const count = Math.round(clamp(planeWidth * planeDepth * 0.57, 6000, 72500));
    grains = [];
    mist = [];
    sparks = [];
    high = [];
    if (!home && !compact) {
      const speck = noise(6954);
      for (let i = 0; i < Math.min(800, (w * h) / 1900); i++) {
        const x = speck(),
          y = speck() * 0.73;
        if (x > 0.085 && x < 0.44 && y > 0.168) continue;
        const r = 0.3 + speck() ** 4 * 0.98;
        high.push({
          x: x * w,
          y: y * h,
          r,
          phase: speck() * tau,
          rate: 0.36 + speck() * 0.97,
          power: (0.32 + 0.57 * speck()) * (x > 0.42 && y > 0.3 ? 0.38 : 1),
          bright: r > 1.18,
        });
      }
    }
    for (let i = 0; i < count; i++) {
      const u = rand() * 2.32 - 1.16,
        v = rand() * 2.07 - 0.98;
      const x = originX + u * planeWidth,
        y = originY + v * planeDepth;
      if (x < 0 || x > w || y > h || y < 0) continue;
      const fall = smooth((1.14 - Math.abs(u)) / 0.33) * smooth((1.05 - Math.abs(v)) / 0.44);
      const ease = 0.27 + 0.73 * smooth((Math.hypot(u, v * 0.67) - 0.06) / 0.29);
      const coast =
        ease *
        geography(531 + u * 534 + 2.6 * Math.sin(v * 8), 206 + v * 209 + 2.4 * Math.sin(u * 13));
      const current =
        0.46 * Math.sin(5 * u + 4 * v) +
        0.19 * Math.sin(16 * u - 2 * v) +
        0.11 * Math.sin(24 * u + 10 * v);
      const strand = 0.5 + 0.5 * Math.sin(v * 38 + current * 5.7 + 1.6 * Math.sin(v * 13 + u * 4));
      const slope = 0.5 + 0.5 * Math.sin(8 * u - 3 * v + current);
      const weight = rand() ** 2,
        phase = rand() * tau;
      const gain = fall * (0.12 + 1.75 * weight);
      const ambient = (0.015 + strand ** 3 * (0.22 + 0.66 * slope)) * (0.33 + 0.67 * rand());
      const g = { x, y, u, v, ambient, phase, coast, gain, current, weight };
      grains.push(g);
      if (rand() < 0.013) sparks.push(g);
    }
    const n = 240;
    for (let i = 0; i < n; i++) {
      const a = rand() * tau,
        r = Math.sqrt(rand());
      const x = originX + Math.cos(a) * r * planeWidth * 1.03,
        y = originY - h * 0.18 + Math.sin(a) * r * h * 0.41;
      mist.push({ x, y, size: rand() ** 3, phase: rand() * tau, fall: 1 - r * 0.66 });
    }
  }
  function resize() {
    if (!alive) return;
    const rect = canvas.getBoundingClientRect();
    if (rect.width < 2 || rect.height < 2) return;
    w = rect.width;
    h = rect.height;
    compact = w <= 720;
    dpr = Math.min(2, window.devicePixelRatio || 1, 2250 / w);
    canvas.width = base.width = Math.round(w * dpr);
    canvas.height = base.height = Math.round(h * dpr);
    originX = w * (home ? (compact ? 0.71 : 0.472) : compact ? 0.51 : 0.721);
    originY = h * (home ? 0.665 : compact ? 0.566 : 0.611);
    planeWidth = Math.min(w * (home ? 0.3 : compact ? 0.55 : 0.318), h * 1.14);
    planeDepth = Math.min(h * (compact ? 0.315 : 0.287), planeWidth * 0.435);
    sw = particles.width = Math.ceil(w * Math.min(dpr, 1.45, 1580 / w));
    sh = particles.height = Math.ceil((h * sw) / w);
    image = dust.createImageData(sw, sh);
    packed = new Uint32Array(image.data.buffer);
    energy = new Float32Array(sw * sh);
    palette();
    seed();
    draw();
  }

  function wavefronts() {
    return ripples.map((e) => {
      const age = time - e.at;
      const x = e.u * w,
        y = e.v * h;
      const radius = 0.054 * age + 0.348 * Math.log(1 + age * 0.91);
      return {
        x,
        y,
        age,
        radius,
        front: 0.043 + 0.012 * age,
        trail: 0.22 + 0.029 * age,
        power: smooth(age / 0.28) * smooth((9.6 - age) / 4.6) * e.power,
        vertical: planeDepth / planeWidth,
      };
    });
  }
  function add(x, y, power) {
    if (power < 0.014) return;
    const sx = (x * sw) / w,
      sy = (y * sh) / h,
      ix = Math.floor(sx),
      iy = Math.floor(sy);
    if (ix < 0 || iy < 0 || ix >= sw - 1 || iy >= sh - 1) return;
    const fx = sx - ix,
      fy = sy - iy,
      index = iy * sw + ix;
    energy[index] += power * (1 - fx) * (1 - fy);
    energy[index + 1] += power * fx * (1 - fy);
    energy[index + sw] += power * (1 - fx) * fy;
    energy[index + sw + 1] += power * fx * fy;
  }
  function dustField(events) {
    energy.fill(0);
    const speed = time * 0.51;
    for (const g of grains) {
      const flutter = Math.sin(g.phase + speed * 1.8);
      const wind = Math.sin(speed + g.current * 4 + g.v * 7);
      let wave = 0,
        lift = 0,
        shore = 0;
      for (const e of events) {
        const dx = (g.x - e.x) / planeWidth,
          dz = (g.y - e.y) / planeDepth;
        const distance = Math.sqrt(dx * dx + dz * dz);
        const lag = e.radius - distance;
        if (lag < -e.front || lag > e.trail * 3.6) continue;
        const env = e.power * smooth(1 + lag / e.front) * Math.exp(-Math.max(lag, 0) / e.trail);
        const bump = Math.cos((lag * 62) / (1 + 0.06 * e.age) + g.current * 0.75);
        const shear = 0.54 + 0.46 * Math.sin(3.8 * g.u - 5 * g.v + wind);
        lift += env * bump;
        wave += env * (0.07 + 0.84 * (0.5 + 0.5 * bump) ** 3) * (0.28 + 0.72 * shear);
        // Keep the first patches lit while the crest moves on to the next.
        // Each patch decays from its own crossing time, leaving gaps in the land.
        const gleam = e.power * smooth(1 + lag / e.front) * smooth((1.04 - lag) / 0.82);
        shore = Math.max(shore, gleam * g.coast * (0.7 + 0.3 * flutter));
      }
      const fleck = 0.42 + 0.48 * g.weight + 0.17 * flutter + 0.12 * wind;
      const latent = g.coast * fleck * (dark ? 0.7 : 0.85);
      const reflect = latent + shore * (0.7 + 0.3 * wind) * (dark ? 3.85 : 3.7);
      const light =
        g.gain * (g.ambient * (0.7 + 0.31 * flutter) + wave * 0.57 + reflect * (home ? 0.6 : 1));
      const px = g.x + wind * (0.46 + g.weight),
        py = g.y + (0.38 * flutter + wind * 0.95 + lift * 1.94) * 1.35;
      add(px, py, light * (dark ? 1.95 : 1.56));
      if (g.weight > 0.9) add(px + 1, py, light * 0.44);
      if (g.coast > 0.08 && g.weight > 0.48)
        add(px + 0.6, py + 0.7, (latent * 0.41 + shore * 0.91) * (home ? 0.48 : 1));
      g.currentX = px;
      g.currentY = py;
      g.highlight = wave * 0.73 + shore * 0.84 + latent * 0.52;
    }
    for (let k = 0; k < energy.length; k++) {
      const e = energy[k];
      packed[k] = e > 0 ? colors[Math.round((255 * e) / (e + 0.84))] : 0;
    }
    dust.putImageData(image, 0, 0);
    ctx.drawImage(particles, 0, 0, w, h);
    for (const g of sparks) {
      const sparkle = Math.max(0, Math.sin(time * (1.05 + g.weight * 0.77) + g.phase)) ** 10;
      const power = Math.min(1, g.gain * (sparkle + g.highlight * 0.68));
      if (power < 0.2) continue;
      glint(ctx, g.currentX, g.currentY, 0.75 + g.weight * 1.09, power, dark);
    }
  }
  // A fine upper arc and dispersed field catch the same light as the lake.
  // Leave a clean reading column around the two lines of type.
  function highSky() {
    if (home || compact) return;
    ctx.save();
    const chroma = dark ? '#a8c9ff' : '#517fac';
    const fade = ctx.createLinearGradient(0, 0, w, 0);
    for (const [p, a] of [
      [0, '83'],
      [0.14, '30'],
      [0.34, '0a'],
      [0.51, '7d'],
      [0.71, '24'],
      [0.88, '00'],
    ])
      fade.addColorStop(p, chroma + a);
    const level = (f, offset) =>
      h *
      (0.51 -
        0.52 * Math.sin(Math.PI * (f + 0.073)) +
        0.105 * f +
        0.028 * Math.sin(6.7 * f - 0.23) +
        offset * (0.68 - f));
    for (const k of [0, 0.014, 0.082]) {
      ctx.beginPath();
      for (let j = 0; j <= 165; j++) {
        const f = j / 180;
        ctx.lineTo(f * w, level(f, k));
      }
      ctx.setLineDash(k === 0.014 ? [1, 5] : []);
      ctx.globalAlpha = k === 0 ? 0.44 : 0.24;
      ctx.lineWidth = 0.78;
      ctx.strokeStyle = fade;
      ctx.stroke();
    }
    ctx.setLineDash([]);
    for (const [i, f] of [0.038, 0.078, 0.492, 0.551, 0.634, 0.708].entries()) {
      const at = f + 0.0037 * Math.sin(time * 0.12 + i * 1.83);
      const px = at * w,
        py = level(at, 0),
        t = 0.51 + 0.49 * Math.cos(time * 0.84 + i * 1.51);
      ctx.globalAlpha = 0.24 + t * 0.64;
      ctx.fillStyle = chroma;
      ctx.beginPath();
      ctx.arc(px, py, i % 2 ? 1.15 : 1.54, 0, tau);
      ctx.fill();
      if (i === 3 || !i) glint(ctx, px, py, 2.25, 0.49 + t * 0.51, dark);
    }
    for (const s of high) {
      const u = 0.5 + 0.5 * Math.sin(s.phase + time * s.rate),
        power = s.power * (0.28 + 0.72 * u * u);
      const x = s.x + 1.4 * Math.sin(time * 0.16 + s.phase),
        y = s.y + 1.5 * Math.sin(time * 0.19 + s.phase * 2);
      if (s.bright) glint(ctx, x, y, s.r * 1.43, power, dark);
      ctx.fillStyle = chroma;
      ctx.globalAlpha = power;
      ctx.beginPath();
      ctx.arc(x, y, s.r, 0, tau);
      ctx.fill();
    }
    ctx.restore();
  }
  function stars() {
    ctx.save();
    for (const m of mist) {
      const breath = 0.5 + 0.5 * Math.sin(m.phase + time * (0.74 + m.size * 0.81));
      const a = (0.14 + 0.77 * breath ** 4) * m.fall;
      const x = m.x + Math.sin(m.phase + time * 0.26) * 3.8,
        y = m.y + Math.cos(m.phase + time * 0.35) * 3;
      if (m.size > 0.7 && breath > 0.72) {
        glint(ctx, x, y, 1.85 * m.size, a, dark);
      }
      ctx.fillStyle = dark ? '#c1ddff' : m.size > 0.62 ? '#ffffff' : '#4986bb';
      ctx.globalAlpha = a * (dark ? 0.98 : 0.8);
      ctx.beginPath();
      ctx.arc(x, y, 0.34 + m.size * 0.96, 0, tau);
      ctx.fill();
    }
    ctx.restore();
  }
  // Each family of lines is one gently lifted sheet. Adjacent curves drift
  // together, so a fold can leave the water and dissolve into the horizon.
  function silks() {
    const width = planeWidth,
      depth = planeDepth;
    ctx.save();
    ctx.translate(originX, originY);
    const setCount = 3;
    for (let group = 0; group < setCount; group++) {
      const lines = 32;
      const grad = ctx.createLinearGradient(-width * 1.17, 0, width * 1.29, 0);
      const blue = dark ? '#79aeec' : home ? '#7a9dba' : '#357faf',
        indigo = dark ? '#9dacf1' : home ? '#8394ae' : '#4e6ea8';
      grad.addColorStop(0, blue + '00');
      grad.addColorStop(0.21, blue);
      grad.addColorStop(0.46, dark ? '#b6e7ff' : '#68adc1');
      grad.addColorStop(0.69, indigo);
      grad.addColorStop(0.9, blue);
      grad.addColorStop(1, blue + '00');
      ctx.strokeStyle = grad;
      const speed = time * 0.33 + group * 1.1;
      for (let j = 0; j < lines; j++) {
        const f = j / (lines - 1),
          spread = f - 0.5;
        ctx.lineWidth = j % 9 === 0 ? 0.92 : 0.58;
        ctx.globalAlpha =
          (dark ? 0.166 : home ? 0.154 : 0.207) *
          (0.35 + 0.65 * Math.sin(f * Math.PI)) *
          (group === 2 ? 0.72 : 1);
        ctx.beginPath();
        const steps = 144;
        for (let k = 0; k <= steps; k++) {
          const u = (k / steps) * 2.46 - 1.17;
          const lobe = Math.sin(4.45 * u + 1.34 * group + 0.79 * Math.sin(speed) + spread * 1.46);
          const bend = 0.13 * Math.sin(8 * u + 1.84 * group + speed * 0.66 + spread * 2.4);
          const margin = 0.05 + 0.95 * smooth(Math.abs(u) * 1.27);
          let v;
          if (group === 0)
            v =
              -0.55 - 0.5 * margin + 0.32 * spread + margin * (0.47 * lobe + bend + spread * 0.42);
          if (group === 1)
            v = -0.16 + 0.28 * spread + margin * (0.46 * lobe + bend + spread * 0.2 - 0.26);
          if (group === 2) v = 0.6 + 0.45 * spread + (0.18 + 0.38 * margin) * lobe + bend * 0.92;
          const x = u * width,
            y = depth * v;
          if (k === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        ctx.stroke();
      }
    }
    ctx.restore();
  }
  function rings(x, y, radius, alpha, angle, weight = 1) {
    if (radius < 2 || alpha < 0.012) return;
    const ry = (radius * planeDepth) / planeWidth;
    ctx.save();
    ctx.translate(x, y);
    const sheen = ctx.createLinearGradient(-radius, 0, radius, 0);
    const cold = dark ? '#80caff' : '#2569a4',
      pale = dark ? '#c6eaff' : '#ffffff';
    sheen.addColorStop(0, cold + '00');
    sheen.addColorStop(0.16, cold);
    sheen.addColorStop(0.37, pale);
    sheen.addColorStop(0.55, cold + '2c');
    sheen.addColorStop(0.81, cold);
    sheen.addColorStop(1, cold + '00');
    ctx.lineWidth = weight;
    ctx.strokeStyle = sheen;
    ctx.globalAlpha = alpha;
    ctx.beginPath();
    ctx.ellipse(0, 0, radius, ry, 0, 0, tau);
    ctx.stroke();
    ctx.strokeStyle = dark ? '#d2eaff' : '#ffffff';
    ctx.globalAlpha = alpha * 0.82;
    for (let i = 0; i < 3; i++) {
      const a = angle + i * 2.26;
      ctx.beginPath();
      ctx.ellipse(0, 1.4, radius, ry, 0, a, a + 0.41 + 0.13 * Math.sin(angle + i));
      ctx.stroke();
    }
    ctx.restore();
  }
  function waveLight(events) {
    for (const e of events) {
      const r = e.radius * planeWidth;
      for (let j = 0; j < 5; j++) {
        const radius = r - j * (0.033 + 0.0044 * e.age) * planeWidth;
        const strength = (e.power * (0.68 - j * 0.096)) / (1 + e.age * 0.32);
        rings(e.x, e.y, radius, strength, 1.4 * j + time * 0.3, j === 0 ? 1.55 : 0.97);
      }
      for (let i = 0; i < 12; i++) {
        const a = i * 2.39996 + time * 0.051;
        const x = e.x + r * Math.cos(a),
          y = e.y + r * e.vertical * Math.sin(a);
        const p = (e.power * (0.55 + 0.45 * Math.cos(i * 3.7 + e.age * 1.9))) / (1 + e.age * 0.16);
        glint(ctx, x, y, 2.1, p, dark);
      }
    }
  }
  // A low return current wraps beneath the text and rejoins the same water.
  // Its leading edge is displaced by the actual time and origin of each touch.
  function undertow(events) {
    if (compact) return;
    const len = originX * 1.084;
    const tint = dark ? '#7699bd' : home ? '#84a2c2' : '#3579ae',
      iris = dark ? '#92a9d5' : home ? '#8ca0b7' : '#657abb';
    ctx.save();
    const shade = ctx.createLinearGradient(0, 0, len, 0);
    shade.addColorStop(0, tint);
    shade.addColorStop(0.37, iris);
    shade.addColorStop(0.78, tint);
    shade.addColorStop(1, tint + '00');
    for (let layer = 0; layer < 2; layer++) {
      const base = home ? 0.86 : 0.838;
      const phase = 0.39 * time + layer * 1.94;
      const sample = (u, k) => {
        const f = u / len,
          curl = 0.16 * Math.exp(-f * 7);
        const front = Math.sin(7 * f + phase * 0.62 + k * 2);
        let wave = 0;
        for (const e of events) {
          const lag = e.radius - (e.x - u) / planeWidth;
          wave += Math.exp(-lag * lag * 58) * 0.023 * e.power;
        }
        const a = layer === 0 ? 0.14 : -0.24;
        const v =
          base +
          0.094 * (layer - 0.5) +
          a * front * (0.28 + 0.46 * k) +
          0.065 * Math.sin(10.6 * f + phase + k * 2.4) +
          k * (0.14 + 0.16 * Math.cos(f * 6 + phase)) -
          0.14 * fadeEnd(f) -
          curl * (1.2 + k) +
          wave;
        return h * v;
      };
      for (let j = 0; j <= 34; j++) {
        const k = j / 34 - 0.5;
        ctx.beginPath();
        for (let l = 0; l <= 110; l++) {
          const x = (l / 110) * len;
          ctx.lineTo(x, sample(x, k));
        }
        ctx.strokeStyle = shade;
        ctx.lineWidth = j % 7 ? 0.59 : 0.98;
        ctx.globalAlpha =
          (home ? 0.59 : 1) * (0.056 + 0.144 * Math.cos(k * Math.PI)) * (layer ? 0.86 : 1);
        ctx.stroke();
      }
      for (let j = 0; j < 480; j++) {
        const f = (j * 0.618033 + tide(j)) % 1,
          x = f * len;
        const a = (0.5 + 0.5 * Math.sin(j * 43.53 + time * (0.57 + 0.29 * Math.sin(j)))) ** 3;
        const y = sample(x, Math.sin(j * 6.185) * 0.46) + Math.sin(j * 22.31) * h * 0.03;
        if (j % 31 === 0) glint(ctx, x, y, 1.75, a * (1 - f * 0.72), dark);
        else {
          ctx.fillStyle = j % 4 ? tint : '#fff';
          ctx.globalAlpha = a * (0.53 - 0.42 * f);
          ctx.fillRect(x, y, 1.2, 1.2);
        }
      }
    }
    // Extremely light specks sit outside the type's reading column.
    for (let j = 0; j < 81; j++) {
      const u = (j * 0.61803) % 1,
        x = w * 0.42 * u,
        y = h * (0.44 + 0.415 * Math.sin(j * 4.8 + time * 0.015));
      const a = (0.5 + 0.5 * Math.sin(j * 1.84 + time)) ** 3;
      if (x > w * 0.086 && y > h * 0.18) continue;
      glint(ctx, x, y, j % 7 === 0 ? 1.81 : 0.64, a * 0.74, dark);
    }
    ctx.restore();
    function fadeEnd(f) {
      return smooth((f - 0.54) / 0.46);
    }
    function tide(j) {
      return 0.02 + 0.018 * Math.sin(time * 0.27 + 3 * j);
    }
  }
  function draw() {
    if (!alive || !w) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    ctx.drawImage(base, 0, 0, w, h);
    const events = wavefronts();
    highSky();
    undertow(events);
    stars();
    silks();
    dustField(events);
    const focus = clamp(planeWidth * 0.27, 38, 141);
    glow(
      ctx,
      originX,
      originY,
      focus * 1.4,
      focus * 0.34,
      dark ? '#72b9ff' : '#ffffff',
      dark ? 0.19 : 0.76,
    );
    for (let i = 0; i < 4; i++) {
      const f = (time * 0.159 + i * 0.25) % 1;
      const r = focus * (0.096 + 1.06 * f);
      rings(
        originX,
        originY,
        r,
        smooth(f * 6) * (0.88 - 0.68 * f) * smooth(4 - 4 * f),
        0.42 * time + i,
        1.12,
      );
    }
    waveLight(events);
    const span = home ? clamp(h * 0.171, 36, 75) : clamp(Math.min(w * 0.076, h * 0.19), 44, 92);
    const phase = time - firstContact - Math.round((time - firstContact) / interval) * interval;
    flight(ctx, {
      t: time,
      phase,
      x: originX,
      y: originY,
      span,
      altitude: Math.min(h * 0.28, span * 1.14),
      dark,
    });
  }
  function touch(u = originX / w, v = originY / h) {
    const event = {
      u: clamp(u, 0, 1),
      v: clamp(v, 0, 1),
      at: time - (paused || reduce.matches ? 1.3 : 0.16),
      power: 1,
    };
    ripples.push(event);
    ripples = ripples.slice(-4);
    draw();
  }
  function tick(now) {
    frame = 0;
    if (!alive || paused || reduce.matches || document.hidden || !visible) return;
    if (!last || now - last >= 31) {
      if (last) time += Math.min((now - last) / 1000, 0.16);
      last = now;
      if (time >= nextContact) {
        ripples.push({ u: originX / w, v: originY / h, at: nextContact, power: 1 });
        nextContact += interval;
      }
      ripples = ripples.filter((e) => time - e.at < 9.6);
      draw();
    }
    frame = requestAnimationFrame(tick);
  }
  function sync() {
    if (frame) cancelAnimationFrame(frame);
    frame = 0;
    last = 0;
    if (alive && !paused && !reduce.matches && !document.hidden && visible)
      frame = requestAnimationFrame(tick);
  }
  const size = new ResizeObserver(resize);
  size.observe(canvas);
  const inView = new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    sync();
  });
  inView.observe(canvas);
  const theme = new MutationObserver(() => {
    if (w) {
      palette();
      draw();
    }
  });
  theme.observe(root, { attributes: true, attributeFilter: ['data-theme'] });
  document.addEventListener('visibilitychange', sync);
  reduce.addEventListener('change', sync);
  resize();
  sync();
  return {
    touch,
    setPaused(value) {
      paused = Boolean(value);
      sync();
    },
    destroy() {
      alive = false;
      sync();
      size.disconnect();
      inView.disconnect();
      theme.disconnect();
      document.removeEventListener('visibilitychange', sync);
      reduce.removeEventListener('change', sync);
    },
  };
}
