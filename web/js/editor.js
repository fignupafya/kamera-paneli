// Kamera ekleme / düzenleme formu. Alanlar sunucunun bildirdiği türlerden (kinds) üretilir.

import { api } from "./api.js";
import { t } from "./i18n.js";
import { $, el, toast } from "./ui.js";

const SECRET_MASK = "********";
let kinds = [];
let editing = null; // düzenlenen kamera; yeni kamerada null
let onSaved = () => {};

const form = $("#editor-form");
const kindOf = (kind) => kinds.find((k) => k.kind === kind);

export function setupEditor(availableKinds, afterSave) {
  kinds = availableKinds;
  onSaved = afterSave;
  $("#kind-select").replaceChildren(...kinds.map((k) => new Option(k.label, k.kind)));
}

export function openEditor(camera = null) {
  editing = camera;
  form.reset();
  $("#editor-title").textContent = camera ? t("{name} — düzenle", { name: camera.name }) : t("Yeni kamera");
  $("#delete-camera").hidden = !camera;
  showMessage();
  form.name.value = camera?.name ?? "";
  form.kind.value = camera?.kind ?? kinds[0].kind;
  renderFields(form.kind.value, camera?.settings ?? {});
  $("#editor").showModal();
}

function renderFields(kind, values) {
  const fields = kindOf(kind).fields;
  const rows = (advanced) => fields.filter((f) => f.advanced === advanced).map((f) => fieldRow(f, values[f.key]));
  const advancedRows = rows(true);
  const hasAdvancedValue = fields.some((f) => f.advanced && values[f.key]);
  const advanced = advancedRows.length
    ? [el("details", { class: "advanced", open: hasAdvancedValue }, el("summary", {}, t("Gelişmiş (isteğe bağlı)")), ...advancedRows)]
    : []; // replaceChildren `false`ı metin olarak yazar; boş liste verilmeli
  $("#kind-fields").replaceChildren(...rows(false), ...advanced);
  updateVisibility();
}

function fieldRow(field, value) {
  let input;
  if (field.type === "select") {
    input = el("select", { name: field.key, onchange: updateVisibility },
      field.options.map((o) => new Option(o.label, o.value)));
    input.value = value ?? field.default ?? field.options[0]?.value;
  } else {
    const savedSecret = field.secret && value === SECRET_MASK;
    input = el("input", {
      name: field.key,
      type: field.secret ? "password" : field.type === "number" ? "number" : "text",
      // "new-password": tarayıcı kayıtlı şifreleri bu alanlara kendiliğinden doldurmasın
      autocomplete: field.secret ? "new-password" : "off",
      placeholder: savedSecret ? t("Kayıtlı (değiştirmek için yazın)") : "",
      value: savedSecret ? "" : value ?? field.default ?? "",
    });
    input.dataset.required = field.required && !savedSecret ? "1" : "";
  }
  const row = el("label", { class: "field" }, field.label, input, field.help && el("small", {}, field.help));
  row.dataset.visibleWhen = JSON.stringify(field.visible_when ?? {});
  return row;
}

/** Bir seçime bağlı alanları (ör. RTSP şablonu) gösterir/gizler; gizli alanlar zorunlu sayılmaz. */
function updateVisibility() {
  const values = Object.fromEntries(new FormData(form));
  for (const row of $("#kind-fields").querySelectorAll("label.field")) {
    const rules = JSON.parse(row.dataset.visibleWhen);
    const visible = Object.entries(rules).every(([key, allowed]) => allowed.includes(values[key]));
    row.hidden = !visible;
    const input = row.querySelector("input, select");
    input.required = visible && input.dataset.required === "1";
  }
}

function collect() {
  const kind = form.kind.value;
  const settings = {};
  for (const field of kindOf(kind).fields) {
    const input = form.elements[field.key];
    if (!input.closest("label").hidden) settings[field.key] = input.value;
  }
  return { name: form.name.value, kind, settings };
}

function showMessage(text = "", ok = true) {
  const box = $("#editor-message");
  box.textContent = text;
  box.className = `message ${ok ? "ok" : "fail"}`;
  box.hidden = !text;
}

$("#kind-select").addEventListener("change", (event) => {
  const sameKind = editing && editing.kind === event.target.value;
  renderFields(event.target.value, sameKind ? editing.settings : {});
});

$("#test-connection").addEventListener("click", async (event) => {
  const button = event.currentTarget;
  const { kind, settings } = collect();
  button.disabled = true;
  showMessage(t("Deneniyor…"));
  try {
    const result = await api.checkDraft({ kind, settings, camera_id: editing?.id ?? null });
    const extra = Object.entries(result.details).map(([k, v]) => `${k}: ${v}`).join(" · ");
    showMessage(`${result.ok ? "✓" : "✗"} ${result.message}${extra ? `\n${extra}` : ""}`, result.ok);
  } catch (error) {
    showMessage(`✗ ${error.message}`, false);
  } finally {
    button.disabled = false;
  }
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    const body = collect();
    if (editing) await api.update(editing.id, body);
    else await api.create(body);
    $("#editor").close();
    toast(t("Kaydedildi."));
    await onSaved();
  } catch (error) {
    showMessage(error.message, false);
  }
});

$("#delete-camera").addEventListener("click", async () => {
  if (!editing || !confirm(t('"{name}" silinsin mi?', { name: editing.name }))) return;
  try {
    await api.remove(editing.id);
    $("#editor").close();
    toast(t("Silindi."));
    await onSaved();
  } catch (error) {
    toast(error.message, false);
  }
});
