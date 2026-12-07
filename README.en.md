# <img src="docs/logo.png" width="36" alt="" align="top"> Camera Panel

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
.\start.bat
```

On first start `start.bat` installs what it needs (takes a few minutes) and opens the panel at **http://localhost:8080**:

| What | Where | Why |
|---|---|---|
| Python environment and packages | `%LOCALAPPDATA%\kamera-paneli\venv` | The app itself |
| [go2rtc](https://github.com/AlexxIT/go2rtc) | `%LOCALAPPDATA%\kamera-paneli\bin` | Carries camera video to the browser |
| [ffmpeg](https://github.com/BtbN/FFmpeg-Builds) | `%LOCALAPPDATA%\kamera-paneli\bin` | Turns camera recordings into playable video |
| Settings (`settings.env`) and data (cameras, passwords) | `%LOCALAPPDATA%\kamera-paneli` | Private to this computer |

The project folder holds only the program itself. Settings, camera details and the programs live in `%LOCALAPPDATA%\kamera-paneli`, a folder private to this computer: even if the project folder is in Google Drive/Dropbox, camera passwords and settings are not synced to the cloud, and updating the program does not touch them. Older versions kept `.env` and `data/` in the project folder; the panel moves them to the new place on first start and deletes them from the project folder.

The first start also adds a **Kamera Paneli** shortcut with the panel's icon to the Start menu and the desktop; use it from then on. (If you delete the desktop shortcut, it is not added again.) After updating the project (`git pull`), start it once with `start.bat`; it installs new packages if there are any.

The panel runs **in the background**: no window stays open and a camera icon appears next to the clock. Click the icon to open the panel; right-click for **Restart**, **Log files** and **Quit panel**. If the panel stops unexpectedly, the icon tells you and starts it again. (To run the panel in a window as before: `start.bat -Console`.)

**Console language:** the startup window and the tray icon follow the Windows language. Set `PANEL_LANG=en` (or `tr`) in `settings.env` to choose it yourself.

### Settings

Password, phone access, port and autostart are set inside the panel: click the **settings icon** (sliders) in the top bar. Changes apply right away; no file editing needed.

- **Panel password:** set, change or remove it (at least 8 characters). It is stored in `settings.env` as a PBKDF2 hash, not as plain text. Changing it asks for the current password.
- **Network:** turning on "Access from phones and other devices" opens the panel to your home network and shows the computer's address (e.g. `http://192.168.1.20:8080`). This needs a password. The port is changed here too; the panel restarts itself on the new port and the page moves there.
- **Start automatically:**
  - *Off:* you start the panel yourself (`start.bat` or the shortcut).
  - *When I sign in:* starts in the background with the icon next to the clock when you sign in to Windows. No administrator rights needed.
  - *When the computer starts:* starts in the background even if nobody signs in (for a home server). When you sign in, the tray icon still appears, but instead of starting its own panel it attaches to the background one: it opens the panel, shows whether it is running, and restarts or quits it. A panel quit from the icon does not start by itself again until the next boot; until then `start.bat` or the shortcut runs the panel with the icon. If the port changes while the panel runs in the background and Windows Firewall does not allow the new port, the icon tells you; right-click it and choose **Allow network access**.

**Administrator approval is asked only when needed.** The panel runs with normal user rights. Windows asks for approval for just two things: setting up the "when the computer starts" task the first time, and opening the port in Windows Firewall for network access. The approval is used for that one step only and dropped when it ends. If the rule already exists, nothing is asked. Firewall rules apply to **private** networks only.

Settings can only be changed on that computer itself or by someone signed in with the password; without a password, other devices cannot change settings.

With a password set:

- A sign-in screen appears. Until you sign in the server answers nothing: the API returns `401`, pages redirect to the sign-in screen, and no live video connection is made.
- After signing in once on a device you stay signed in until you press **Sign out** (even if the browser closes). Changing the password signs out every device.
- After repeated wrong attempts the wait doubles each time (30 s, 1 min, 2 min … at most 15 min).
- Changing the password signs out every other session.
- **Forgot the password:** open the panel **on the computer it runs on**; the sign-in screen shows **Forgot password** and you set a new one. This option does not appear or work on other devices (or through a proxy such as Tailscale). Anyone using that computer could edit the settings file anyway, so it grants no extra access.

<img src="docs/screenshots/en/7-giris.png" width="640" alt="Sign-in screen">

#### Other

- **Uninstall:** `uninstall.bat` removes everything the panel added to Windows: the "when the computer starts" task, the firewall rules and the shortcuts. It asks for administrator approval once. Your cameras and settings are kept; to remove everything, delete the project folder and `%LOCALAPPDATA%\kamera-paneli` afterwards.
- Logs: `%LOCALAPPDATA%\kamera-paneli\logs`, rewritten each time the panel starts.
- Recordings you watch from the SD card are cached up to 5 GB; older ones are deleted (`RECORDING_CACHE_MAX_GB` in `settings.env`).
- For "when the computer starts", keep the project in a normal folder such as `C:\kamera-paneli`, not in a place that is only mounted after sign-in (like Google Drive's virtual G: drive).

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

- Camera details and passwords are kept only on this computer, in `%LOCALAPPDATA%\kamera-paneli\data`; being outside the project folder, they are never synced or added to git. Passwords are never sent to the browser.
- Optional **panel password** (see above): no endpoint answers before sign-in.
- The video server (go2rtc) is only reachable from this computer; the browser gets live video through the panel's own (password-protected) address. Camera addresses and passwords cannot be read from the network, and only streams saved in the panel can be opened.
- **Lockout protection:** Tapo cameras lock themselves after failed logins. The panel does not save a wrong password, does not retry a rejected one, stays away for the lock time the camera reports, and stops a camera's stream if its password later becomes invalid (even while it is being watched). This applies to every brand: if the live view server reports a wrong password, that password is not tried again.
- **No camera traffic when nobody is watching:** video is pulled only while someone is watching, and several viewers of one camera share a single connection to it. Passwords are checked only for watched cameras, when viewing starts and once a minute while watching.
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

All settings (port, folders, console language `PANEL_LANG`) are in `.env.example`; copy it to `%LOCALAPPDATA%\kamera-paneli\settings.env` to change them.

## License

[MIT](LICENSE). [go2rtc](https://github.com/AlexxIT/go2rtc) (MIT) and [FFmpeg](https://ffmpeg.org/legal.html) (GPL build), downloaded during setup, are distributed under their own licenses and are not part of this repository.
