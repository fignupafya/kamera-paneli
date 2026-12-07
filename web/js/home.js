// Ana sayfa: görünüm sekmeleri ve seçili görünümün kamera ızgarası.

import { api } from "./api.js";
import { isArranging, setupArrange, startArrange, stopArrange } from "./arrange.js";
import { openEditor } from "./editor.js";
import { t } from "./i18n.js";
import { fillIcons } from "./icons.js";
import { createLive } from "./live.js";
import { ALL_VIEW, cameraHref, camerasOf, currentView, loadState, noLiveReason, selectView, state } from "./state.js";
import { $, busy, el } from "./ui.js";

const grid = $("#grid");

export function showHome() {
  $("#home").hidden = false;
  renderTabs();
  renderGrid(currentView());
}

/** Ana sayfadan çıkarken görüntüleri durdurur (kameralar aynı anda sınırlı bağlantı kabul eder). */
export function hideHome() {
  stopArrange();
  $("#home").hidden = true;
  grid.replaceChildren();
}

function renderTabs() {
  const active = currentView();
  $("#view-tabs").replaceChildren(...state.views.map((view) => el("button", {
    class: `view-tab${view.id === active.id ? " active" : ""}`,
    "aria-pressed": String(view.id === active.id),
    onclick: () => {
      if (isArranging()) return;
      selectView(view.id);
      showHome();
    },
  }, view.name, el("span", { class: "count" }, String(view.camera_ids.length)))));
}

function renderGrid(view) {
  const cameras = camerasOf(view);
  grid.replaceChildren(...cameras.map(makeTile));
  applyColumns(view.columns);
  showEmpty(view, cameras.length);
}

/** 0: ekran genişliğine göre otomatik, 1-4: sabit sütun sayısı. */
export function applyColumns(columns) {
  grid.style.gridTemplateColumns = columns > 0 ? `repeat(${columns}, minmax(0, 1fr))` : "";
}

function showEmpty(view, count) {
  const empty = $("#empty");
  empty.hidden = count > 0;
  if (count > 0) return;
  empty.replaceChildren(...(state.cameras.length === 0
    ? [el("p", {}, t("Henüz kamera eklenmedi.")), el("button", { class: "btn primary", onclick: () => openEditor() }, t("Kamera ekle"))]
    : [el("p", {}, t('"{name}" görünümünde kamera yok.', { name: view.name })),
       el("button", { class: "btn", onclick: () => startArrange(view) }, t("Kamera seç"))]));
}

export function makeTile(camera) {
  const node = $("#tile-template").content.firstElementChild.cloneNode(true);
  fillIcons(node);
  node.dataset.id = camera.id;
  const stream = camera.streams.sd ?? camera.streams.hd;
  node.querySelector(".tile-name").textContent = camera.name;
  node.querySelector(".tile-hit").href = cameraHref(camera);
  node.querySelector(".tile-hit").setAttribute("aria-label", t("{name} kamerasını aç", { name: camera.name }));
  if (stream) {
    node.querySelector(".tile-media").prepend(createLive(stream));
  } else {
    const note = node.querySelector(".tile-note");
    note.hidden = false;
    note.classList.toggle("problem", Boolean(camera.problem));
    note.textContent = noLiveReason(camera);
  }
  node.querySelector("[data-action=edit]").onclick = () => openEditor(camera);
  node.querySelector("[data-action=fullscreen]").onclick = () => {
    sessionStorage.setItem("fullscreen-on-open", "1");
    location.hash = cameraHref(camera);
  };
  return node;
}

// ---------------------------------------------------------------- düğmeler

$("#edit-view").addEventListener("click", () => startArrange(currentView()));

$("#new-view").addEventListener("click", (event) => busy(event.currentTarget, async () => {
  const view = await api.createView({ name: newViewName(), camera_ids: [], columns: 0 });
  await loadState();
  selectView(view.id);
  showHome();
  startArrange(currentView(), { focusName: true });
}));

function newViewName() {
  const names = new Set(state.views.map((v) => v.name));
  let name = t("Yeni görünüm");
  for (let n = 2; names.has(name); n++) name = t("Yeni görünüm {n}", { n });
  return name;
}

setupArrange({
  makeTile,
  applyColumns,
  done: async (selectId) => {
    await loadState();
    if (selectId) selectView(selectId);
    showHome();
  },
  isAllView: (view) => view.id === ALL_VIEW,
});
