// Kameranın kendi ayarları ve komutları. Liste sunucudan gelir (sunucu da kameraya sorar);
// arayüz markayı ya da modeli bilmez, yalnızca kontrol tiplerini (aç/kapa, seçim, kaydırıcı, komut) çizer.
// Ayar adları ve grupları sunucudan seçili dilde gelir.

import { api } from "./api.js";
import { t } from "./i18n.js";
import { icon } from "./icons.js";
import { busy, el, toast } from "./ui.js";

export async function renderControls(container, camera) {
  container.replaceChildren(el("p", { class: "muted pad" }, t("Kamera ayarları okunuyor…")));
  let state;
  try {
    state = await api.controls(camera.id);
  } catch (error) {
    container.replaceChildren(
      el("p", { class: "message fail" }, error.message),
      el("button", { class: "btn small", onclick: () => renderControls(container, camera) }, t("Tekrar dene")),
    );
    return;
  }
  const refresh = () => renderControls(container, camera);
  const settings = state.controls.filter((c) => c.type !== "action");
  const actions = state.controls.filter((c) => c.type === "action");
  const sections = [
    state.ptz && group(t("Yön"), ptzPad(camera)),
    state.ptz && group(t("Kayıtlı konumlar"), presets(camera, state.presets, refresh)),
    ...groupBy(settings).map(([title, items]) => group(title, el("div", { class: "rows" }, items.map((c) => row(camera, c))))),
    actions.length > 0 && group(t("Komutlar"), el("div", { class: "actions-grid" }, actions.map((c) => actionButton(camera, c, refresh)))),
  ];
  // replaceChildren `false`ı metin olarak yazar: desteklenmeyen bölümler atılır
  container.replaceChildren(...sections.filter(Boolean));
  if (!container.children.length) container.append(el("p", { class: "muted pad" }, t("Bu kameranın ayarlanabilir bir özelliği yok.")));
}

/** Sunucunun verdiği sırayı koruyarak gruplar. */
function groupBy(controls) {
  const groups = new Map();
  for (const control of controls) {
    if (!groups.has(control.group)) groups.set(control.group, []);
    groups.get(control.group).push(control);
  }
  return [...groups];
}

const group = (title, ...children) => el("section", { class: "group" }, el("h3", { class: "group-title" }, title), ...children);

const row = (camera, control) =>
  ({ toggle: toggleRow, choice: choiceRow, range: rangeRow })[control.type](camera, control);

/** Değişikliği kameraya yazar; başarısız olursa eski değere döner. */
async function apply(camera, control, input, value, restore) {
  input.disabled = true;
  try {
    await api.setControl(camera.id, control.key, value());
    return true;
  } catch (error) {
    restore();
    toast(error.message, false);
    return false;
  } finally {
    input.disabled = false;
  }
}

function toggleRow(camera, control) {
  const input = el("input", { type: "checkbox", role: "switch", checked: control.value });
  input.addEventListener("change", () =>
    apply(camera, control, input, () => input.checked, () => (input.checked = !input.checked)));
  return el("label", { class: "row switch" }, el("span", {}, control.label), input);
}

function choiceRow(camera, control) {
  const select = el("select", {}, control.options.map((o) => new Option(o.label, o.value)));
  select.value = control.value;
  let saved = select.value;
  select.addEventListener("change", async () => {
    if (await apply(camera, control, select, () => select.value, () => (select.value = saved))) saved = select.value;
  });
  return el("label", { class: "row" }, el("span", {}, control.label), select);
}

function rangeRow(camera, control) {
  const output = el("output", {}, String(control.value));
  const input = el("input", { type: "range", min: control.min, max: control.max, step: control.step, value: control.value });
  let saved = control.value;
  input.addEventListener("input", () => (output.textContent = input.value));
  input.addEventListener("change", async () => { // bırakınca kaydet
    const ok = await apply(camera, control, input, () => Number(input.value), () => {
      input.value = saved;
      output.textContent = String(saved);
    });
    if (ok) saved = Number(input.value);
  });
  return el("label", { class: "row range" }, el("span", {}, control.label), el("div", { class: "range-input" }, input, output));
}

function actionButton(camera, control, refresh) {
  return el("button", {
    class: "btn small",
    onclick: (e) => (!control.confirm || confirm(control.confirm)) && busy(e.currentTarget, async () => {
      try {
        await api.runAction(camera.id, control.key);
        toast(t("{label}: tamam.", { label: control.label }));
      } catch (error) {
        refresh(); // kamera desteklemiyorsa düğme listeden kalkar
        throw error;
      }
    }),
  }, control.label);
}

function ptzPad(camera) {
  const size = el("select", { class: "step", title: t("Bir basışta dönme miktarı") },
    [5, 15, 30, 60].map((n) => new Option(`${n}°`, n)));
  size.value = "15";
  const arrow = (name, dx, dy, label) => el("button", {
    class: `ptz-btn ${name}`, title: label, "aria-label": label,
    onclick: (e) => busy(e.currentTarget, () => api.move(camera.id, dx * size.value, dy * size.value)),
  }, icon(name));
  return el("div", { class: "ptz" },
    arrow("up", 0, 1, t("Yukarı")), arrow("left", -1, 0, t("Sola")), size,
    arrow("right", 1, 0, t("Sağa")), arrow("down", 0, -1, t("Aşağı")));
}

function presets(camera, list, refresh) {
  const name = el("input", { placeholder: t("Bu konuma bir ad verin"), maxLength: 40 });
  const save = el("button", {
    class: "btn small",
    onclick: (e) => busy(e.currentTarget, async () => {
      if (!name.value.trim()) return toast(t("Konum için bir ad yazın."), false);
      await api.savePreset(camera.id, name.value.trim());
      toast(t("Konum kaydedildi."));
      refresh();
    }),
  }, t("Kaydet"));
  const items = list.map((p) => el("div", { class: "preset" },
    el("button", { class: "preset-go", onclick: (e) => busy(e.currentTarget, () => api.gotoPreset(camera.id, p.id)) }, p.name),
    el("button", {
      class: "icon-btn subtle", title: t('"{name}" konumunu sil', { name: p.name }),
      onclick: (e) => confirm(t('"{name}" konumu silinsin mi?', { name: p.name })) &&
        busy(e.currentTarget, async () => { await api.deletePreset(camera.id, p.id); refresh(); }),
    }, icon("trash"))));
  return el("div", { class: "presets" },
    items.length ? items : el("p", { class: "muted" }, t("Henüz kayıtlı konum yok.")),
    el("div", { class: "inline" }, name, save));
}
