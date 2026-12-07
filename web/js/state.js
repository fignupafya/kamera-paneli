// Sayfalar arasında paylaşılan durum: kameralar, görünümler, seçili görünüm, canlı yayın sunucusunun portu.

import { api } from "./api.js";
import { t } from "./i18n.js";
import { $ } from "./ui.js";

export const ALL_VIEW = "all";
const VIEW_KEY = "kamera-paneli:view";

export const state = { cameras: [], views: [], go2rtcPort: null };

export const findCamera = (id) => state.cameras.find((c) => c.id === id);

export const currentView = () =>
  state.views.find((v) => v.id === localStorage.getItem(VIEW_KEY)) ?? state.views.find((v) => v.id === ALL_VIEW);

export const selectView = (id) => localStorage.setItem(VIEW_KEY, id);

/** Görünümdeki kameralar, görünümün sırasıyla. */
export const camerasOf = (view) => (view?.camera_ids ?? []).map(findCamera).filter(Boolean);

/** Kamera sayfasında gezinme sırası: seçili görünüm (kamera onda varsa), yoksa "Tümü". */
export function navigationOrder(cameraId) {
  const view = currentView();
  const list = camerasOf(view);
  return list.some((c) => c.id === cameraId) ? list : camerasOf(state.views.find((v) => v.id === ALL_VIEW));
}

/** Sunucudan günceller; bir şey değiştiyse true döner. */
export async function loadState() {
  const [status, cameras, views] = await Promise.all([api.status(), api.cameras(), api.views()]);
  const snapshot = JSON.stringify([state.go2rtcPort, state.cameras, state.views]);
  state.go2rtcPort = status.go2rtc_port;
  state.cameras = cameras;
  state.views = views;
  showServerStatus(status);
  return snapshot !== JSON.stringify([state.go2rtcPort, state.cameras, state.views]);
}

function showServerStatus(status) {
  const banner = $("#banner");
  if (!status.go2rtc_available) {
    banner.textContent = t("Canlı görüntü sunucusu (go2rtc) kurulu değil. Paneli baslat.bat ile açın.");
  } else if (!status.go2rtc_running) {
    banner.textContent = t("Canlı görüntü sunucusu (go2rtc) çalışmıyor. Paneli kapatıp yeniden açmayı deneyin.");
  }
  banner.hidden = status.go2rtc_available && status.go2rtc_running;
}

/** Kameranın canlı görüntüsü neden yok: sunucunun bildirdiği sorun ya da eksik bilgi. */
export const noLiveReason = (camera) =>
  camera.problem
    ? t("Yayın durduruldu: {problem}", { problem: camera.problem })
    : t("Canlı görüntü için bağlantı bilgisi eksik. Düzenle'den tamamlayın.");

export const cameraHref = (camera) => `#/kamera/${encodeURIComponent(camera.id)}`;
