// @ts-check
// Камера смотрит от точки на орбите к центру. Вперёд — по лучу взгляда,
// вправо — вдоль экрана, подъём всегда по мировой вертикали.
export function flightDelta({ azimuth, elevation }, forward, right, up, step) {
  const horizontal = forward * Math.cos(elevation);
  const x = right * Math.cos(azimuth) - horizontal * Math.sin(azimuth);
  const y = up * 0.75 - forward * Math.sin(elevation);
  const z = -right * Math.sin(azimuth) - horizontal * Math.cos(azimuth);
  const scale = step / Math.max(1, Math.hypot(x, y, z));
  return { x: x * scale, y: y * scale, z: z * scale };
}

// Приращения от предыдущего события позволяют сразу отвести взгляд от предела.
export function turnView(view, dx, dy) {
  const sensitivity = 0.0025;
  view.azimuth -= dx * sensitivity;
  view.elevation = Math.min(1.5, Math.max(-1.5, view.elevation + dy * sensitivity));
}
