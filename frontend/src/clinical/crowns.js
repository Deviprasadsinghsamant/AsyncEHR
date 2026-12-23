// Parametric surfaces in local crown coordinates. These are visual aids only.
const tau = 2 * Math.PI;
function crown(i) {
  const incisor = i < 2,
    canine = i === 2,
    premolar = i >= 3 && i < 5;
  const w = [21, 19, 18, 19, 20, 22, 22, 21][i],
    d = [13, 13, 18, 21, 22, 23, 23, 21][i];
  const sides = 48;
  function vertex(k, r, height, top) {
    const theta = (k * tau) / sides;
    const x0 = Math.cos(theta),
      y0 = Math.sin(theta);
    const square = (Math.abs(x0) ** 3.1 + Math.abs(y0) ** 3.1) ** (-1 / 3.1);
    const lobes = incisor
      ? 1 + 0.08 * y0
      : canine
        ? 1 + 0.065 * Math.cos(theta * 3)
        : 1 + 0.036 * Math.cos(theta * (premolar ? 2 : 4) + 0.3);
    const shape = r * (canine ? 1 : square) * lobes;
    const x = shape * x0,
      y = shape * y0;
    let z = height;
    if (top) {
      const cusp = (a, b) => Math.exp(-((x - a) ** 2 + (y - b) ** 2) / 0.17);
      const groove = (v) => Math.exp(-((v / 0.075) ** 2));
      if (incisor) z += 4.3 * Math.exp(-((y + 0.15) ** 2) / 0.16) * (1 - x * x);
      else if (canine) z += 6 * cusp(0, -0.13) + 2 * cusp(0, 0.5);
      else if (premolar)
        z +=
          5 * cusp(0.04, -0.48) +
          4 * cusp(-0.08, 0.47) -
          1.6 * groove(y + 0.07 * Math.sin(x * 6)) * (1 - x * x);
      else
        z +=
          4.4 * cusp(0.43, 0.41) +
          4.2 * cusp(0.47, -0.44) +
          5 * cusp(-0.44, -0.43) +
          3.9 * cusp(-0.47, 0.45) -
          1.5 *
            (groove(y + 0.08 * Math.sin(x * 5)) +
              groove(x + 0.08 * Math.cos(y * 4))) *
            Math.max(0, 1 - r * r);
      z -= 5 * r ** 5;
    }
    return [x * w, y * d, z];
  }
  const rings = [
    [0.62, 0],
    [0.8, 4],
    [0.94, 9],
    [1, 14],
    ...Array.from({ length: 13 }, (_, j) => [1 - j / 12, 21, true]),
  ];
  return rings.map((r) =>
    Array.from({ length: sides }, (_, k) => vertex(k, ...r)),
  );
}
const models = Array.from({ length: 8 }, (_, i) => crown(i));

export function renderCrown(ctx, t, cx, cy, tilt, selected, marked) {
  const ca = Math.cos(t.angle),
    sa = Math.sin(t.angle),
    ct = Math.cos(tilt),
    st = Math.sin(tilt);
  const rings = models[t.index].map((r) =>
    r.map(([x, y, z]) => {
      const y1 = x * sa + y * ca;
      return [
        cx + x * ca - y * sa,
        cy + y1 * ct - (z - 15) * st,
        y1 * st + z * ct,
      ];
    }),
  );
  ctx.save();
  ctx.translate(cx, cy);
  ctx.shadowBlur = 10;
  ctx.shadowColor = "#51283575";
  ctx.shadowOffsetY = 5;
  ctx.beginPath();
  ctx.ellipse(0, 2, 22, (t.index < 2 ? 15 : 22) * ct, t.angle, 0, tau);
  ctx.fillStyle = "#985b5b";
  ctx.fill();
  ctx.restore();
  const faces = [];
  for (let j = 1; j < rings.length; j++) {
    const r = rings[j],
      prev = rings[j - 1];
    for (let k = 0; k < r.length; k++) {
      const next = (k + 1) % r.length;
      const a = prev[k],
        b = prev[next],
        c = r[k],
        d = r[next];
      const u = b.map((n, l) => n - a[l]),
        v = c.map((n, l) => n - a[l]);
      const x = u[1] * v[2] - u[2] * v[1],
        y = u[2] * v[0] - u[0] * v[2],
        z = u[0] * v[1] - u[1] * v[0];
      const length = Math.hypot(x, y, z) || 1;
      const diffuse = (-x * 0.35 - y * 0.46 + z * 0.82) / length;
      const shine =
        Math.max(0, (-x * 0.21 - y * 0.26 + z * 0.94) / length) ** 12;
      const light = Math.max(
        46,
        Math.min(99, 72 + diffuse * 23 + shine * 9 - (j < 5 ? 6 : 0)),
      );
      const color = selected
        ? "hsl(252 75% " + (light - 27) + "%)"
        : marked
          ? "hsl(37 92% " + (light - 16) + "%)"
          : "hsl(41 40% " + light + "%)";
      faces.push({ a, b, c, d, color, z: a[2] + b[2] + c[2] + d[2] });
    }
  }
  faces.sort((a, b) => a.z - b.z);
  ctx.lineWidth = 0.65;
  ctx.lineJoin = "round";
  for (const { a, b, c, d, color } of faces) {
    ctx.fillStyle = ctx.strokeStyle = color;
    ctx.beginPath();
    ctx.moveTo(a[0], a[1]);
    ctx.lineTo(b[0], b[1]);
    ctx.lineTo(d[0], d[1]);
    ctx.lineTo(c[0], c[1]);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
  }
}
