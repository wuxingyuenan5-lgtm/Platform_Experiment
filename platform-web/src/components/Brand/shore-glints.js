import { coastPath } from './atlas-data.js';

// Continuous material, sampled by the same moving water grains at rest and on contact.
// A blurred shelf carries the larger shapes. Broken shore highlights keep the edge porous.
export function makeShoreMaterial() {
  const w = 1000,
    h = 466,
    canvas = document.createElement('canvas');
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext('2d', { willReadFrequently: true }),
    land = new Path2D(coastPath);
  function coverage(r) {
    ctx.clearRect(0, 0, w, h);
    ctx.filter = 'blur(' + r + 'px)';
    ctx.fill(land);
    return ctx.getImageData(0, 0, w, h).data;
  }
  const near = coverage(2.6),
    far = coverage(9.5),
    map = new Float32Array(w * h);
  const fade = (t) => Math.max(0, Math.min(1, t));
  for (let y = 18; y < 404; y++)
    for (let x = 30; x < 981; x++) {
      const i = y * w + x,
        solid = near[4 * i + 3] / 255,
        soft = far[4 * i + 3] / 255;
      const fringe = Math.max(0, solid - soft);
      const breaks =
        0.68 +
        0.22 * Math.sin(x * 0.041 + y * 0.038) +
        0.17 * Math.cos(x * 0.022 - y * 0.067) +
        0.09 * Math.sin(x * 0.095 + y * 0.016);
      const visibility =
        fade((y - 18) / 55) * fade((398 - y) / 35) * fade((x - 40) / 65) * fade((980 - x) / 48);
      map[i] = visibility * Math.max(0.14, breaks) * (0.6 * solid + 0.14 * soft + 1.85 * fringe);
    }
  return (x, y) => {
    const ix = Math.floor(x),
      iy = Math.floor(y);
    if (ix < 0 || iy < 0 || ix >= w - 1 || iy >= h - 1) return 0;
    const i = iy * w + ix,
      fx = x - ix,
      fy = y - iy;
    return (
      (1 - fy) * ((1 - fx) * map[i] + fx * map[i + 1]) +
      fy * ((1 - fx) * map[i + w] + fx * map[i + w + 1])
    );
  };
}
