import { renderCrown } from "./crowns";
import { teeth } from "./teeth";

export function drawTeeth(canvas, active, marked, mode, tilt, pick) {
  const ctx = canvas.getContext("2d"),
    w = 600,
    h = 776;
  canvas.width = 2 * w;
  canvas.height = 2 * h;
  ctx.scale(2, 2);
  const a = (tilt * Math.PI) / 180,
    ct = Math.cos(a);
  const points = teeth.map((t) => {
    const upper = t.id < 30,
      s = t.x > 0 ? 1 : -1;
    const x = w / 2 + t.x,
      y = h / 2 + (t.y - 342) * ct;
    const angle = Math.abs(t.angle);
    return {
      t,
      x,
      y,
      lx: x + s * Math.sin(angle) * 48,
      ly: y + (upper ? -1 : 1) * Math.cos(angle) * 45,
    };
  });
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  for (const start of [0, 16]) {
    const arch = [
      ...points.slice(start, start + 8).reverse(),
      ...points.slice(start + 8, start + 16),
    ];
    ctx.beginPath();
    for (const { x, y } of arch) ctx.lineTo(x, y);
    for (const [width, color] of [
      [65, "#d9939a"],
      [61, "#edabb0"],
      [54, "#f6bec0"],
      [47, "#ec9ea7"],
    ]) {
      ctx.lineWidth = width;
      ctx.strokeStyle = color;
      ctx.stroke();
    }
  }
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  for (const { t, x, y, lx, ly } of points) {
    const focus = active === t.id,
      found = marked.has(t.id);
    renderCrown(ctx, t, x, y, a, focus, found);
    if (focus || found) {
      ctx.fillStyle = focus ? "#5842c9" : "#ffe3a6";
      ctx.beginPath();
      ctx.arc(lx, ly, 18, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.font = "bold 19px system-ui";
    ctx.fillStyle = focus ? "white" : found ? "#803b03" : "#4b5871";
    ctx.fillText(mode === "FDI" ? t.id : t.universal, lx, ly + 1);
  }
  ctx.strokeStyle = "#d5dbeb";
  ctx.lineWidth = 1.5;
  ctx.setLineDash([4, 7]);
  ctx.beginPath();
  ctx.moveTo(300, 160);
  ctx.lineTo(300, 610);
  ctx.stroke();
  ctx.setLineDash([]);
  ctx.font = "600 18px system-ui";
  ctx.fillStyle = "#566384";
  ctx.fillText("Patient’s right", 186, 388);
  ctx.fillText("Patient’s left", 410, 388);
  for (const [label, y] of [
    ["UPPER", 238],
    ["LOWER", 538],
  ]) {
    ctx.fillStyle = "#e9edf7";
    ctx.beginPath();
    ctx.roundRect(242, y - 20, 116, 40, 20);
    ctx.fill();
    ctx.fillStyle = "#506080";
    ctx.font = "bold 17px system-ui";
    ctx.fillText(label, 300, y + 1);
  }
  canvas.onclick = (e) => {
    const b = canvas.getBoundingClientRect(),
      x = ((e.clientX - b.left) * w) / b.width,
      y = ((e.clientY - b.top) * h) / b.height;
    const near = points
      .map((p) => ({
        id: p.t.id,
        d: Math.min(
          Math.hypot(p.x - x, p.y - y),
          Math.hypot(p.lx - x, p.ly - y),
        ),
      }))
      .sort((a, b) => a.d - b.d)[0];
    if (near.d < 32) pick(near.id);
  };
}
