const turn = Math.PI * 2;
const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
const forewing =
  'M1 -5 C10 -31 40 -74 83 -89 Q98 -95 95 -79 C94 -64 91 -57 86 -43 Q84 -35 79 -32 Q77 -24 69 -22 Q66 -16 58 -15 Q52 -9 41 -10 C26 -8 12 -3 1 1Z';
const hindwing =
  'M1 -2 C29 -16 57 -29 68 -15 C76 -6 67 -1 66 6 Q64 13 59 13 Q57 21 51 21 Q49 30 40 28 Q31 36 24 30 C16 34 8 18 1 0Z';

// Paint the translucent scales and the fine branches once, in local wing coordinates.
function makeWing(dark) {
  const wing = document.createElement('canvas');
  wing.width = 324;
  wing.height = 432;
  const c = wing.getContext('2d');
  c.setTransform(3, 0, 0, 3, 12, 294);
  let seed = 78831;
  const rand = () => (seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 4294967296;
  for (const outline of [hindwing, forewing]) {
    const upper = outline === forewing;
    const shape = new Path2D(outline);
    const enamel = c.createLinearGradient(2, 1, upper ? 75 : 51, upper ? -84 : 26);
    const colors = dark
      ? ['#152f64', '#4376ba', '#95daff', '#d5d6fa', '#7899e4']
      : ['#143d68', '#235d93', '#4796c6', '#afdff0', '#5b90b9'];
    colors.forEach((color, i) => enamel.addColorStop([0, 0.23, 0.57, 0.84, 1][i], color));
    c.save();
    c.clip(shape);
    c.fillStyle = enamel;
    c.fillRect(-2, -98, 110, 142);
    const lines = upper
      ? [
          [20, -48],
          [49, -74],
          [93, -90],
          [91, -64],
          [84, -42],
          [76, -30],
          [63, -18],
          [47, -12],
        ]
      : [
          [25, 31],
          [40, 28],
          [51, 21],
          [60, 12],
          [67, 3],
          [70, -11],
        ];
    for (let i = 1; i < lines.length; i++) {
      const [x, y] = lines[i],
        [a, b] = lines[i - 1];
      const cell = new Path2D();
      cell.moveTo(3, -2);
      cell.quadraticCurveTo(x * 0.44, y * 0.54 - 4, x, y);
      cell.lineTo(a, b);
      cell.quadraticCurveTo(a * 0.44, b * 0.54 - 4, 3, -2);
      c.fillStyle = i % 2 ? '#efffff28' : '#06284d35';
      c.fill(cell);
      c.strokeStyle = dark ? '#e5f4ff80' : '#e2f6ff91';
      c.lineWidth = 0.78;
      c.stroke(cell);
    }
    c.strokeStyle = dark ? '#151e4b5b' : '#143f685c';
    c.lineWidth = 7;
    c.stroke(shape);
    for (let i = 0; i < 800; i++) {
      const x = rand() * 97,
        y = upper ? -rand() * 93 : rand() * 51 - 18;
      c.fillStyle = rand() > 0.2 ? '#f0ffffa0' : '#142b7d77';
      const r = 0.3 + rand() ** 4 * 1.4;
      c.fillRect(x, y, r, r * 0.79);
    }
    c.fillStyle = '#ffedd0';
    for (const [x, y] of lines.slice(1)) {
      c.beginPath();
      c.ellipse(x * 0.93, y * 0.93, 2.9, 1.38, -0.56, 0, turn);
      c.fill();
    }
    c.restore();
    c.lineWidth = 0.84;
    c.strokeStyle = dark ? '#ceddff' : '#38618c99';
    c.stroke(shape);
  }
  return wing;
}

export function glint(c, x, y, r, alpha, dark) {
  if (alpha < 0.04 || r <= 0) return;
  c.save();
  c.translate(x, y);
  c.globalAlpha = Math.min(1, alpha);
  const halo = c.createRadialGradient(0, 0, 0, 0, 0, r * 3.8);
  halo.addColorStop(0, '#ffffff');
  halo.addColorStop(0.18, dark ? '#afeaffaf' : '#ffffffec');
  halo.addColorStop(0.42, dark ? '#86b3ff45' : '#399ae765');
  halo.addColorStop(1, dark ? '#649aff00' : '#3491d500');
  c.fillStyle = halo;
  c.fillRect(-r * 4, -r * 4, r * 8, r * 8);
  c.fillStyle = '#ffffff';
  c.beginPath();
  c.moveTo(-4 * r, 0);
  c.bezierCurveTo(-0.55 * r, -0.19 * r, -0.35 * r, -0.21 * r, 0, -3.05 * r);
  c.bezierCurveTo(0.33 * r, -0.29 * r, 0.48 * r, -0.15 * r, 4 * r, 0);
  c.bezierCurveTo(0.45 * r, 0.19 * r, 0.3 * r, 0.23 * r, 0, 3.05 * r);
  c.bezierCurveTo(-0.26 * r, 0.21 * r, -0.46 * r, 0.16 * r, -4 * r, 0);
  c.fill();
  c.restore();
}

// Use the previous flight position as the source of each trace of light.
function position(t, phase, x, y, span, altitude) {
  const hover = 1 - Math.exp((-phase * phase) / 1.12);
  const lift = hover * altitude * (0.83 + 0.15 * Math.sin(t * 1.75) + 0.06 * Math.cos(t * 2.6));
  return {
    hover,
    lift,
    flyY: y - lift - span * 0.102,
    flyX: x + span * hover * (0.48 * Math.sin(t * 1.14) + 0.27 * Math.sin(t * 1.94)),
  };
}
export function createFlight() {
  const wings = [makeWing(false), makeWing(true)];
  const sprite = document.createElement('canvas');
  sprite.width = 360;
  sprite.height = 290;
  const pen = sprite.getContext('2d');
  return function draw(c, { t, phase, x, y, span, altitude, dark }) {
    const lum = dark ? '#dae8ff' : '#16334f';
    const { hover, lift, flyX, flyY } = position(t, phase, x, y, span, altitude);
    const flap =
      0.5 + 0.5 * Math.sin(t * 8.7 + 1.46 * Math.sin(t * 2.28) + 0.64 * Math.cos(t * 3.2));
    const attitude = -0.12 + 0.16 * Math.sin(t * 1.46) + 0.11 * Math.sin(t * 0.66);
    pen.setTransform(1, 0, 0, 1, 0, 0);
    pen.clearRect(0, 0, 360, 290);
    pen.translate(180, 185);
    pen.scale(1.48, 1.48);
    pen.rotate(attitude);
    for (const side of [-1, 1]) {
      pen.save();
      const open = 0.49 + 0.49 * flap + 0.055 * side;
      pen.transform(side * open, -0.31 * (1 - flap), 0.05, 1 - 0.17 * flap, 0, 0);
      pen.globalAlpha = side < 0 ? 0.86 : 0.99;
      pen.drawImage(wings[+dark], -4, -98, 108, 144);
      pen.restore();
    }
    pen.fillStyle = lum;
    pen.strokeStyle = lum;
    pen.beginPath();
    pen.ellipse(0, -1, 3.35, 19, 0, 0, turn);
    pen.fill();
    pen.beginPath();
    pen.arc(0, -19, 4.1, 0, turn);
    pen.fill();
    pen.lineWidth = 1.35;
    for (const side of [-1, 1]) {
      pen.beginPath();
      pen.moveTo(0, -19);
      pen.quadraticCurveTo(side * 4, -35, side * 13, -39);
      pen.stroke();
    }
    // Reflected sky light travels over the scales as the wings tilt.
    if (!dark) {
      pen.save();
      pen.globalCompositeOperation = 'source-atop';
      const light = pen.createLinearGradient(-74, -85, 63, 21);
      const shift = 0.25 + 0.28 * flap;
      light.addColorStop(0, '#aad7f229');
      light.addColorStop(shift, '#ebfbff61');
      light.addColorStop(shift + 0.19, '#d9f8ff00');
      light.addColorStop(1, '#9ed3f641');
      pen.fillStyle = light;
      pen.fillRect(-130, -153, 260, 226);
      pen.restore();
    }
    const scale = span / 282;
    const dx = flyX - 180 * scale,
      dy = flyY - 185 * scale;
    c.save();
    if (!dark) {
      c.save();
      c.translate(flyX, y + lift * 0.31);
      c.scale(span * (0.6 + 0.21 * hover), span * (0.11 + 0.12 * hover));
      const shadow = c.createRadialGradient(0, 0, 0, 0, 0, 1);
      shadow.addColorStop(0, '#246699');
      shadow.addColorStop(1, '#87b4e000');
      c.globalAlpha = 0.11 + 0.18 * (1 - hover);
      c.fillStyle = shadow;
      c.fillRect(-1, -1, 2, 2);
      c.restore();
    }
    // The reflection breaks into moving strips as the wing approaches the surface.
    for (let row = 20; row < 256; row += 5) {
      const depth = (253 - row) / 220;
      c.globalAlpha =
        ((dark ? 0.25 : 0.34) + 0.17 * (1 - hover)) *
        (0.45 + 0.55 * Math.sin(row * 0.17 + t * 1.9) ** 2);
      const displacement = Math.sin(row * 0.16 + t * 2.9) * span * (0.025 + depth * 0.05);
      c.drawImage(
        sprite,
        0,
        row,
        360,
        5,
        dx + displacement,
        y + lift * (dark ? 0.41 : 0.32) + (245 - row) * scale * 0.52,
        360 * scale,
        scale * 2.95,
      );
    }
    c.globalAlpha = dark ? 1 : 0.83 + 0.085 * flap;
    c.shadowColor = dark ? '#659cfd88' : '#508fcf6b';
    c.shadowBlur = span * (dark ? 0.23 : 0.1);
    c.drawImage(sprite, dx, dy, 360 * scale, 290 * scale);
    c.restore();
    for (let i = 0; i < 39; i++) {
      const age = (t * 0.54 + 0.618 * i) % 1,
        side = i % 2 ? 1 : -1;
      const prev = position(t - age * 1.6, phase - age * 1.6, x, y, span, altitude);
      const px =
        prev.flyX +
        side * span * (0.24 + age * (0.88 + 0.37 * Math.sin(i * 7.18))) +
        Math.cos(i + age * 5) * span * 0.13;
      const py =
        prev.flyY -
        span * (0.15 + 0.19 * Math.sin(i * 3.53)) +
        age * span * (0.52 + 0.49 * Math.sin(6 * i));
      const shimmer = Math.sin(Math.PI * age) ** 1.8;
      if (i % 5 === 0) glint(c, px, py, span * 0.024, shimmer * 0.9, dark);
      else {
        c.save();
        c.globalAlpha = shimmer * 0.78;
        c.fillStyle = dark ? '#bedbff' : i % 3 === 1 ? '#487db0' : '#ffffff';
        c.beginPath();
        c.arc(px, py, span * (0.006 + (0.009 * (i % 4)) / 3), 0, turn);
        c.fill();
        c.restore();
      }
    }
    if (phase > 0 && phase < 0.94) {
      for (let i = 0; i < 22; i++) {
        const f = phase / (0.63 + 0.28 * Math.sin(3.44 * i));
        if (f >= 1) continue;
        const theta = i * 2.39996;
        const dx = span * (0.46 + 0.28 * Math.cos(4.3 * i)) * f;
        const dy = span * (0.28 + 0.12 * Math.sin(2.1 * i)) * 4 * f * (1 - f);
        const dropX = x + dx * Math.cos(theta),
          dropY = y + dx * 0.38 * Math.sin(theta) - dy;
        const a = Math.sin(f * Math.PI);
        if (i % 4 === 0) glint(c, dropX, dropY, span * 0.018, a, dark);
        else {
          c.save();
          c.globalAlpha = a * 0.85;
          c.fillStyle = dark ? '#d2efff' : '#4788bc';
          c.beginPath();
          c.ellipse(dropX, dropY, span * 0.008, span * 0.013, theta, 0, turn);
          c.fill();
          c.restore();
        }
      }
    }
    const tipX = 0.22 + 0.24 * flap,
      tipY = -0.6 + 0.22 * flap;
    glint(
      c,
      flyX + span * (tipX * Math.cos(attitude) - tipY * Math.sin(attitude)),
      flyY + span * (tipX * Math.sin(attitude) + tipY * Math.cos(attitude)),
      0.039 * span,
      0.38 + 0.52 * flap,
      dark,
    );
    glint(c, x, y, span * 0.085, Math.exp((-phase * phase) / 0.13), dark);
  };
}
