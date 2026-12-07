# Camera Panel

[Türkçe](README.md) · **English**

A local panel for watching and managing your home IP cameras from a single web page. No cloud, no subscription; everything runs on your own computer.

![Camera grid](docs/screenshots/en/1-izgara.png)

<sub>Camera images in the screenshots are blurred for privacy.</sub>

## Features

- **Live view**: low latency (WebRTC), grid or single camera, fullscreen, switch cameras with ← / →.
- **TP-Link Tapo**: pan/tilt and saved positions like the mobile app, night vision, light, microphone/speaker, detection settings, **two-way talk** and **playback of SD card recordings**.
- **ONVIF**: Hikvision, Dahua, Reolink and most IP cameras. The stream address is learned from the camera; pan/tilt, presets and day/night mode are supported.
- **RTSP**: ready-made templates for XMeye/NetSurveillance recorders, Hikvision, Dahua, or an address you type yourself.
- **Views**: create your own camera groups, reorder them by dragging, choose the number of columns.
- **Asks the camera**: what each camera supports is not hard-coded. The panel asks the camera and hides settings it does not support.
- **Works on phones too.**
- **Turkish and English**: pick the language at the top right; on first visit the browser's language is used.

| Camera page and controls | Recording playback |
|---|---|
| ![Controls](docs/screenshots/en/2-kamera-kontroller.png) | ![Recordings](docs/screenshots/en/3-kayit-izleme.png) |

| Editing a view | Adding a camera | Phone |
|---|---|---|
| ![Editing a view](docs/screenshots/en/4-gorunum-duzenleme.png) | ![Add camera](docs/screenshots/en/5-kamera-ekle.png) | <img src="docs/screenshots/en/6-telefon.png" width="200" alt="Phone view"> |

## Install and run

Requirements: Windows, [Python 3.11+](https://www.python.org/downloads/).

```powershell
git clone https://github.com/fignupafya/kamera-paneli.git
cd kamera-paneli
.\baslat.bat
```

On first start `baslat.bat` installs what it needs (takes a few minutes) and opens the panel at **http://localhost:8080**:

| What | Where | Why |
|---|---|---|
| Python environment and packages | `%LOCALAPPDATA%\kamera-paneli\venv` | The app itself |
| [go2rtc](https://github.com/AlexxIT/go2rtc) | `%LOCALAPPDATA%\kamera-paneli\bin` | Carries camera video to the browser |
| [ffmpeg](https://github.com/BtbN/FFmpeg-Builds) | `%LOCALAPPDATA%\kamera-paneli\bin` | Turns camera recordings into playable video |

The programs are installed outside the project folder, so large files are not synced even if the folder lives in Dropbox/Drive.

The panel runs **in the background**: no window stays open and a camera icon appears next to the clock. Click the icon to open the panel; right-click for **Restart**, **Log files** and **Quit panel**. If the panel stops unexpectedly, the icon tells you and starts it again. (To run the panel in a window as before: `baslat.bat -Console`.)

**Opening from a phone:** first set a panel password (below), then copy `.env.example` to `.env`, set `HOST=0.0.0.0` and open `http://<computer's-IP>:8080` on the phone.

**Console language:** the startup window and `sifre-belirle.bat` follow the Windows language. Set `PANEL_LANG=en` (or `tr`) in `.env` to choose it yourself.

### Start automatically at boot (optional)

For an always-on computer such as a home server. The panel starts in the background when the computer boots, **without a window or browser**, even if nobody signs in.

1. Start the panel once with `baslat.bat` (so everything gets installed).
2. To open it from other devices: set a panel password and set `HOST=0.0.0.0` in `.env`.
3. Run **`otomatik-baslat.bat`** and accept the administrator prompt.

There is no tray icon in this mode (it runs before anyone signs in); open the panel with `baslat.bat` or its address as usual. A Windows Task Scheduler task is added: it starts the panel 30 s after boot (so the network is up) and restarts it every minute if it stops. Your password is not stored. If the panel is open to the network, the needed ports are allowed in Windows Firewall for **private** networks only. The panel starts right away; no reboot needed.

- Status: `otomatik-baslat.bat --status` · Turn off: `otomatik-baslat.bat --off`
- Logs: `%LOCALAPPDATA%\kamera-paneli\logs`
- Keep the project in a normal folder such as `C:\kamera-paneli`, not in a place that is only mounted after sign-in (like Google Drive's virtual G: drive).

### Panel password (optional)

Set a password with **`sifre-belirle.bat`**. It is not written to `.env` as plain text but as a PBKDF2 hash. After restarting the panel:

- A sign-in screen appears. Until you sign in the server answers nothing: the API returns `401`, pages redirect to the sign-in screen, and no live video connection is made.
- With "Remember me" the session lasts 30 days; otherwise it ends when the browser closes.
- After repeated wrong attempts the wait doubles each time (30 s, 1 min, 2 min … at most 15 min).
- Changing the password signs out every open session.
- To remove it: `sifre-belirle.bat --off`.

<img src="docs/screenshots/en/7-giris.png" width="640" alt="Sign-in screen">

If the panel is open to the network (`HOST=0.0.0.0`) a password is recommended; the panel warns at startup if there is none.

## Adding cameras

**Add camera** at the top right. **Test connection** tries the details without saving and tells you what to do if something is wrong.

### TP-Link Tapo
- The **IP address** and **TP-Link account password** (the password of the account you use in the Tapo app) are enough. No e-mail is asked: the Tapo app itself connects to the camera on the home network with the user `admin` and this password.
- First enable **Me → Third-Party Services → Third-Party Compatibility** in the Tapo app (under *Tapo Lab* in some versions). While it is off, cameras with newer firmware reject even the correct password.
- Giving the camera a **fixed IP** in your router is recommended.

### ONVIF
- IP, ONVIF port (80 on most; 2020 on Tapo), username and password. ONVIF may need to be enabled in the camera's web interface.

### RTSP
- Pick your device from **Address template** (the address is built from IP, user, password and channel) or type the RTSP address yourself. Adding a template takes one line in the `TEMPLATES` list in `app/adapters/rtsp.py`.

## Usage

- **Shortcuts** (camera page): ← / → previous/next camera, **F** fullscreen, **Esc** back to the grid.
- **Views:** create a group with **New view**; with **Edit** reorder by dragging or with ◀ ▶, add or remove cameras, choose the column count. "All" contains every camera.
- **Recordings (Tapo):** pick a day and recordings are listed hour by hour; when one ends the next plays. If your browser freezes while playing a recording, the panel notices and continues in a 720p format that plays in every browser.
- **Talk (Tapo):** the **Talk** button over the video. Browsers only allow the microphone over a secure connection, so open the panel via `localhost`.

## Security and privacy

- Camera details and passwords are kept only on this computer, in the `data/` folder, and are never added to git. Passwords are never sent to the browser.
- Optional **panel password** (see above): no endpoint answers before sign-in.
- The video server (go2rtc) is only reachable from this computer; the browser gets live video through the panel's own (password-protected) address. Camera addresses and passwords cannot be read from the network, and only streams saved in the panel can be opened.
- **Lockout protection:** Tapo cameras lock themselves after failed logins. The panel does not save a wrong password, does not retry a rejected one, stays away for the lock time the camera reports, and stops a camera's stream if its password later becomes invalid.
- By default the panel is only reachable from this computer. Do not expose it to the internet; use a VPN such as Tailscale for remote access.

## Architecture

```
browser (web/) ──/api──▶ app/api.py ──▶ CameraService ─┬─▶ CameraRepository (JSON)
   │                                                    ├─▶ StreamServer (go2rtc)
   │                                                    └─▶ camera kinds (app/adapters/)
   │                                                          ├─ tapo  ─▶ integrations/tapo.py (pytapo)
   │                                                          ├─ onvif ─▶ integrations/onvif.py (SOAP)
   │                                                          └─ rtsp  (templates)
   └──────────── live video (go2rtc, WebRTC/MSE) ─────┘
```

| Part | Role |
|---|---|
| `app/adapters/` | Camera kinds: what the form asks, how the stream address is built, how the connection is tested, which capabilities exist. |
| `app/capabilities.py` | Shared interfaces for non-video capabilities: `ControlPanel` (settings, commands, PTZ), `RecordingSource` (the camera's recordings). |
| `app/integrations/` | Vendor APIs. Only these files know pytapo and ONVIF. |
| `app/service.py`, `app/views.py` | Business rules: cameras, protecting passwords, syncing streams, views. |
| `app/streaming.py`, `app/live_proxy.py` | The go2rtc process (local only) and relaying live video through the panel. |
| `app/auth.py`, `app/auth_web.py` | Optional panel password: hash, signed session cookie, attempt limit, guard layer. |
| `app/media.py`, `app/recording_cache.py` | Making recordings browser-friendly, and their cache. |
| `app/i18n.py`, `app/translations/`, `web/js/i18n*.js` | Languages. Texts are written in Turkish in the code; translations live in "Turkish text → translation" dictionaries. Server messages are translated as the API response leaves (based on the `X-Lang` header), UI texts in the browser. |
| `web/js/` | UI modules; the control panel is drawn from the list the server reports, the UI knows no brands. |

**New language:** add a dictionary under `app/translations/` and `web/js/i18n-<code>.js`, and list them in `app/i18n.py` and `web/js/i18n.js`. `tests/test_i18n.py` catches missing translations.

**New brand:** write an API client under `app/integrations/` and a `CameraAdapter` subclass under `app/adapters/`, then add it to the list in `app/adapters/__init__.py`. The form and control panel are built automatically.

## Development

```powershell
& "$env:LOCALAPPDATA\kamera-paneli\venv\Scripts\python.exe" -m pip install -r requirements-dev.txt
& "$env:LOCALAPPDATA\kamera-paneli\venv\Scripts\python.exe" -m pytest
```

All settings (port, folders, console language `PANEL_LANG`) are in `.env.example`.

## License

[MIT](LICENSE). [go2rtc](https://github.com/AlexxIT/go2rtc) (MIT) and [FFmpeg](https://ffmpeg.org/legal.html) (GPL build), downloaded during setup, are distributed under their own licenses and are not part of this repository.
