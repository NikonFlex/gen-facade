// One live project at a time. The original studio link never changes.
let active;
const hint = '↔ 360°';

export function closeOrbit() {
  if (!active) return;
  const { frame, badge, timer, tick } = active;
  active = undefined;
  clearTimeout(timer);
  cancelAnimationFrame(tick);
  frame.remove();
  badge.textContent = hint;
}

function render(view) {
  if (!view.draw || view.tick) return;
  view.tick = requestAnimationFrame(() => {
    view.tick = 0;
    view.draw(view.x, view.y);
    view.frame.hidden = false;
  });
}

function open(scene, href) {
  if (active?.scene === scene) return active;
  closeOrbit();
  const badge = scene.querySelector('.orbit');
  const frame = document.createElement('iframe');
  const view = active = { scene, frame, badge, x: 0, y: 0 };
  const fail = () => {
    if (active !== view) return;
    closeOrbit();
    badge.textContent = '3D недоступно · Потяните ещё раз';
  };
  badge.textContent = 'Загрузка 3D…';
  frame.tabIndex = -1;
  frame.title = 'Дом с участком';
  frame.hidden = true;
  view.timer = setTimeout(fail, 25000);
  frame.addEventListener('orbiterror', fail);
  frame.addEventListener('orbitready', event => {
    if (active !== view) return;
    clearTimeout(view.timer);
    badge.textContent = hint;
    view.draw = event.detail;
    render(view);
  });
  const url = new URL(href);
  url.searchParams.set('orbit', '1');
  frame.src = url;
  scene.prepend(frame);
  return view;
}

export function attachOrbit(link) {
  const scene = link.querySelector('.scene');
  let drag, suppressClick = false;
  link.draggable = false;
  link.querySelector('img').draggable = false;
  scene.onpointerdown = e => {
    if (!e.isPrimary || e.button !== 0) return;
    suppressClick = false;
    drag = { id: e.pointerId, x: e.clientX, y: e.clientY };
    scene.setPointerCapture(e.pointerId);
  };
  scene.onpointermove = e => {
    if (drag?.id !== e.pointerId) return;
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    if (!suppressClick && Math.hypot(dx, dy) < 6) return;
    if (!suppressClick && e.pointerType === 'touch' && Math.abs(dx) < Math.abs(dy)) return;
    suppressClick = true;
    const view = open(scene, link.href);
    view.x += dx * Math.PI * 2 / scene.clientWidth;
    view.y = Math.max(-.61, Math.min(.8, view.y + dy * 2 / scene.clientHeight));
    drag.x = e.clientX;
    drag.y = e.clientY;
    render(view);
  };
  scene.onlostpointercapture = scene.onpointercancel = () => { drag = undefined; };
  scene.onclick = e => {
    if (suppressClick) e.preventDefault();
    suppressClick = false;
  };
  link.onkeydown = e => {
    if (!['ArrowLeft', 'ArrowRight'].includes(e.key) || e.altKey || e.ctrlKey || e.metaKey) return;
    e.preventDefault();
    const view = open(scene, link.href);
    view.x += (e.key === 'ArrowLeft' ? -1 : 1) * Math.PI / 6;
    render(view);
  };
}
