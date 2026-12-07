// Kameranın kendi hafızasındaki (SD kart) kayıtlar: gün seçimi, saat saat liste, sırayla oynatma.

import { api } from "./api.js";
import { t } from "./i18n.js";
import { $, clock, dayLabel, duration, el, pad } from "./ui.js";

/**
 * @param container  kayıt panelinin kökü
 * @param camera     açık kamera
 * @param player     sahne: { play(recording, urlFor(compatible), {hasPrev, hasNext}) -> Promise<bool>, live() }
 */
export function createRecordings(container, camera, player) {
  const daySelect = $("#recording-day", container);
  const list = $("#recording-list", container);
  let days = null; // en yeni gün başta
  let items = []; // seçili günün kayıtları, eskiden yeniye
  let playing = -1;

  async function load() {
    if (days) return; // aynı kamerada sekmeler arası geçişte yeniden yükleme
    daySelect.replaceChildren(new Option(t("Yükleniyor…"), ""));
    list.replaceChildren();
    try {
      days = await api.recordingDays(camera.id);
    } catch (error) {
      days = null;
      return showError(error);
    }
    if (!days.length) {
      daySelect.replaceChildren(new Option(t("Kayıt yok"), ""));
      list.replaceChildren(el("p", { class: "muted pad" }, t("Kameranın hafızasında kayıt bulunamadı.")));
      return;
    }
    daySelect.replaceChildren(...days.map((d) => new Option(dayLabel(d), d)));
    await openDay(days[0]);
  }

  async function openDay(day) {
    daySelect.value = day;
    const index = days.indexOf(day);
    $("#day-prev", container).disabled = index >= days.length - 1; // daha eski gün yok
    $("#day-next", container).disabled = index <= 0;
    list.replaceChildren(el("p", { class: "muted pad" }, t("Yükleniyor…")));
    try {
      items = await api.recordings(camera.id, day);
    } catch (error) {
      return showError(error);
    }
    playing = -1;
    render();
  }

  function render() {
    if (!items.length) {
      list.replaceChildren(el("p", { class: "muted pad" }, t("Bu gün kayıt yok.")));
      return;
    }
    const byHour = new Map();
    items.forEach((rec, index) => {
      const hour = new Date(rec.start * 1000).getHours();
      if (!byHour.has(hour)) byHour.set(hour, []);
      byHour.get(hour).push([rec, index]);
    });
    const hours = [...byHour.keys()].sort((a, b) => b - a); // en yeni saat üstte
    list.replaceChildren(...hours.map((hour) => el("section", { class: "hour" },
      el("h4", { class: "hour-title" }, `${pad(hour)}:00`),
      ...byHour.get(hour).reverse().map(([rec, index]) => el("button", {
        class: `recording${index === playing ? " playing" : ""}`,
        dataset: { index },
        onclick: () => play(index),
      }, el("span", { class: "time" }, clock(rec.start)), el("span", { class: "muted" }, duration(rec.end - rec.start)))))));
  }

  async function play(index) {
    if (index < 0 || index >= items.length) return;
    playing = index;
    markPlaying(items[index]);
    const ok = await player.play(items[index], (compatible) => api.recordingUrl(camera.id, items[index], compatible), {
      hasPrev: index > 0,
      hasNext: index < items.length - 1,
    });
    if (!ok) markPlaying(null);
  }

  function markPlaying(recording) {
    if (!recording) playing = -1;
    for (const button of list.querySelectorAll(".recording")) {
      const active = Number(button.dataset.index) === playing;
      button.classList.toggle("playing", active);
      if (active) button.scrollIntoView({ block: "nearest" });
    }
  }

  function showError(error) {
    list.replaceChildren(el("p", { class: "message fail" }, error.message));
  }

  daySelect.onchange = () => openDay(daySelect.value);
  $("#day-prev", container).onclick = () => openDay(days[days.indexOf(daySelect.value) + 1]);
  $("#day-next", container).onclick = () => openDay(days[days.indexOf(daySelect.value) - 1]);

  return {
    load,
    markPlaying,
    playNext: () => (playing < items.length - 1 ? play(playing + 1) : player.live()),
    playPrevious: () => play(playing - 1),
  };
}
