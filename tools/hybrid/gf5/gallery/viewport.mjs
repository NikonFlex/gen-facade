import { REFUSAL_CODES, VIEW_SIDES } from './schema.mjs';
import { buildStudioHref } from './state.mjs';

export function createSyncCameraController(onStatusChange) {
  const slots = new Map();
  let camera = { dx: 0, dy: 0 };
  let loadSeq = 0;

  function applyCameraAll() {
    for (const slot of slots.values()) {
      if (slot.draw) slot.draw(camera.dx, camera.dy);
    }
  }

  function setSide(sideId) {
    const preset = VIEW_SIDES[sideId] || VIEW_SIDES.street;
    camera = { dx: preset.dx, dy: preset.dy };
    applyCameraAll();
  }

  function nudgeCamera(deltaDx, deltaDy) {
    camera = {
      dx: camera.dx + deltaDx,
      dy: Math.max(-0.45, Math.min(1.05, camera.dy + deltaDy)),
    };
    applyCameraAll();
  }

  function attachDrag(overlay) {
    let pointer = null;
    overlay.addEventListener('pointerdown', (e) => {
      pointer = { id: e.pointerId, x: e.clientX, y: e.clientY };
      overlay.setPointerCapture(e.pointerId);
      overlay.classList.add('dragging');
    });
    overlay.addEventListener('pointermove', (e) => {
      if (!pointer || e.pointerId !== pointer.id) return;
      const dx = (e.clientX - pointer.x) * 0.009;
      const dy = (e.clientY - pointer.y) * 0.007;
      pointer.x = e.clientX;
      pointer.y = e.clientY;
      nudgeCamera(dx, dy);
    });
    const endDrag = (e) => {
      if (!pointer || e.pointerId !== pointer.id) return;
      pointer = null;
      overlay.classList.remove('dragging');
    };
    overlay.addEventListener('pointerup', endDrag);
    overlay.addEventListener('pointercancel', endDrag);
  }

  function mountSlot(slotId, stageEl, key, project) {
    const prev = slots.get(slotId);
    if (prev && prev.key === key && prev.iframe && prev.iframe.isConnected && !prev.failed) {
      if (prev.draw) prev.draw(camera.dx, camera.dy);
      return;
    }
    stageEl.replaceChildren();
    const status = document.createElement('div');
    status.className = 'vp-status';
    status.textContent = 'Загрузка 3D-сцены…';

    const iframe = document.createElement('iframe');
    iframe.className = 'vp-frame';
    iframe.title = `3D-просмотр: ${slotId}`;
    iframe.loading = 'eager';

    const overlay = document.createElement('div');
    overlay.className = 'vp-drag';
    overlay.title = 'Потяните, чтобы синхронно повернуть все 3D-сцены';
    attachDrag(overlay);

    const record = { key, iframe, draw: null, failed: false };
    slots.set(slotId, record);

    iframe.addEventListener('orbitready', (ev) => {
      if (slots.get(slotId) !== record) return;
      record.draw = ev.detail;
      record.failed = false;
      status.hidden = true;
      stageEl.dataset.ready = 'true';
      record.draw(camera.dx, camera.dy);
      if (onStatusChange) onStatusChange(slotId, 'ready');
    });

    iframe.addEventListener('orbiterror', () => {
      if (slots.get(slotId) !== record) return;
      record.failed = true;
      stageEl.dataset.ready = 'error';
      status.hidden = false;
      status.classList.add('is-error');
      status.textContent = REFUSAL_CODES.webgl_error;
      if (onStatusChange) onStatusChange(slotId, 'error');
    });

    stageEl.dataset.ready = 'loading';
    stageEl.append(iframe, overlay, status);
    const seq = ++loadSeq;
    iframe.src = buildStudioHref(project, `?orbit&v=${seq}`);
  }

  function unmountSlot(slotId, stageEl) {
    slots.delete(slotId);
    if (stageEl) {
      stageEl.replaceChildren();
      delete stageEl.dataset.ready;
    }
  }

  return { mountSlot, unmountSlot, setSide, nudgeCamera, getCamera: () => ({ ...camera }) };
}
