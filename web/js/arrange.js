// Görünüm düzenleme modu: kameraları sürükleyerek ya da ◀ ▶ ile sıralama, ekleme/çıkarma, ad ve sütun.
//
// Kutular yeniden çizilmez, yalnızca yerleri değişir; böylece düzenlerken canlı görüntüler kesilmez.
// Değişiklikler "Bitti"ye basılınca kaydedilir, "Vazgeç" hepsini geri alır.

import { api } from "./api.js";
import { t } from "./i18n.js";
import { ALL_VIEW, state } from "./state.js";
import { $, busy, el, toast } from "./ui.js";

const grid = $("#grid");
const panel = $("#view-editor");
const nameInput = $("#view-name");
const columnsSelect = $("#view-columns");

let deps = null; // { makeTile, applyColumns, done, isAllView }
let draft = null; // { view, isAll }
let dragged = null;

export function setupArrange(dependencies) {
  deps = dependencies;
}

export const isArranging = () => draft !== null;

export function startArrange(view, { focusName = false } = {}) {
  draft = { view, isAll: deps.isAllView(view) };
  panel.hidden = false;
  $("#edit-view").hidden = $("#new-view").hidden = true;
  $("#empty").hidden = true;
  grid.classList.add("arranging");
  $("#view-name-field").hidden = draft.isAll; // "Tümü"nün adı değişmez
  $("#delete-view").hidden = draft.isAll;
  $("#view-add-row").hidden = draft.isAll; // "Tümü"nde zaten her kamera var
  nameInput.value = view.name;
  columnsSelect.value = String(view.columns);
  for (const tile of grid.children) prepare(tile);
  renderAddChips();
  if (focusName) {
    nameInput.focus();
    nameInput.select();
  }
}

/** Kaydetmeden çıkar (sayfa değişirken). */
export function stopArrange() {
  if (!draft) return;
  draft = null;
  panel.hidden = true;
  $("#edit-view").hidden = $("#new-view").hidden = false;
  grid.classList.remove("arranging");
  for (const tile of grid.children) tile.draggable = false;
}

const currentIds = () => [...grid.children].map((tile) => tile.dataset.id);

function prepare(tile) {
  tile.draggable = true;
  tile.querySelector("[data-remove]").hidden = draft.isAll;
  tile.querySelector('[data-move="-1"]').onclick = () => move(tile, -1);
  tile.querySelector('[data-move="1"]').onclick = () => move(tile, 1);
  tile.querySelector("[data-remove]").onclick = () => {
    tile.remove();
    renderAddChips();
  };
}

function move(tile, offset) {
  const sibling = offset < 0 ? tile.previousElementSibling : tile.nextElementSibling;
  if (!sibling) return;
  if (offset < 0) sibling.before(tile);
  else sibling.after(tile);
  tile.querySelector(`[data-move="${offset}"]`).focus();
}

function renderAddChips() {
  const shown = new Set(currentIds());
  const missing = state.cameras.filter((c) => !shown.has(c.id));
  $("#view-add").replaceChildren(...(missing.length
    ? missing.map((camera) => el("button", {
        class: "chip",
        onclick: () => {
          const tile = deps.makeTile(camera);
          grid.append(tile);
          prepare(tile);
          renderAddChips();
        },
      }, `+ ${camera.name}`))
    : [el("span", { class: "muted" }, t("Bütün kameralar bu görünümde."))]));
}

// ---------------------------------------------------------------- sürükle-bırak

grid.addEventListener("dragstart", (event) => {
  dragged = event.target.closest?.(".tile");
  if (!draft || !dragged) return;
  event.dataTransfer.effectAllowed = "move";
  event.dataTransfer.setData("text/plain", dragged.dataset.id);
  requestAnimationFrame(() => dragged?.classList.add("dragging"));
});

grid.addEventListener("dragover", (event) => {
  if (!draft || !dragged) return;
  event.preventDefault();
  const target = event.target.closest?.(".tile");
  if (!target || target === dragged) return;
  const box = target.getBoundingClientRect();
  const after = event.clientX > box.left + box.width / 2;
  if (after) target.after(dragged);
  else target.before(dragged);
});

grid.addEventListener("drop", (event) => event.preventDefault());

grid.addEventListener("dragend", () => {
  dragged?.classList.remove("dragging");
  dragged = null;
});

// ---------------------------------------------------------------- panel düğmeleri

columnsSelect.addEventListener("change", () => deps.applyColumns(Number(columnsSelect.value)));

$("#save-view").addEventListener("click", (event) => busy(event.currentTarget, async () => {
  const { view } = draft;
  await api.updateView(view.id, { name: nameInput.value, camera_ids: currentIds(), columns: Number(columnsSelect.value) });
  stopArrange();
  toast(t("Görünüm kaydedildi."));
  await deps.done();
}));

$("#cancel-view").addEventListener("click", async () => {
  stopArrange();
  await deps.done();
});

$("#delete-view").addEventListener("click", (event) => {
  const { view } = draft;
  if (!confirm(t('"{name}" görünümü silinsin mi? Kameralar silinmez.', { name: view.name }))) return;
  busy(event.currentTarget, async () => {
    await api.deleteView(view.id);
    stopArrange();
    toast(t("Görünüm silindi."));
    await deps.done(ALL_VIEW);
  });
});

nameInput.addEventListener("keydown", (event) => event.key === "Enter" && $("#save-view").click());
