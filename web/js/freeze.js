// Kayıt oynarken görüntünün donup donmadığını izler.
//
// Bazı tarayıcılar (özellikle donanım hızlandırmalı çözücüyle) bazı kamera kayıtlarında ilk kareden
// sonra donar: süre ilerler, ses gelir ama görüntü değişmez. Bunu iki işaretle anlarız:
//   * süre ilerlediği halde tarayıcı yeni kare çözmüyor,
//   * ya da görüntünün kendisi (kameranın bastığı saat dahil) hiç değişmiyor.

const CHECK_MS = 1000;
const FROZEN_AFTER = 4; // art arda bu kadar kontrol donuk görünürse

export function watchForFreeze(video, onFreeze) {
  const canvas = document.createElement("canvas");
  canvas.width = 96;
  canvas.height = 54;
  const context = canvas.getContext("2d", { willReadFrequently: true });
  let last = null;
  let suspicious = 0;

  const snapshot = () => {
    const quality = video.getVideoPlaybackQuality?.();
    let pixels = 0;
    try {
      context.drawImage(video, 0, 0, canvas.width, canvas.height);
      const data = context.getImageData(0, 0, canvas.width, canvas.height).data;
      for (let i = 0; i < data.length; i += 7) pixels = (pixels * 31 + data[i]) | 0;
    } catch {
      pixels = null; // çizilemiyorsa yalnızca kare sayısına bakılır
    }
    return { time: video.currentTime, frames: quality?.totalVideoFrames ?? null, pixels };
  };

  const timer = setInterval(() => {
    if (video.paused || video.seeking || video.readyState < 2) return; // durdurulmuşsa donma sayılmaz
    const now = snapshot();
    if (last && now.time - last.time > 0.5) {
      const noNewFrames = now.frames !== null && last.frames !== null && now.frames - last.frames < 2;
      const samePicture = now.pixels !== null && now.pixels === last.pixels;
      suspicious = noNewFrames || samePicture ? suspicious + 1 : 0;
      if (suspicious >= FROZEN_AFTER) {
        stop();
        onFreeze();
        return;
      }
    }
    last = now;
  }, CHECK_MS);

  function stop() {
    clearInterval(timer);
  }
  return stop;
}
