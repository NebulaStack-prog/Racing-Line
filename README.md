# Racing Line

<img src="RL.png" width="200" alt="Racing Line emblem">

> From music to motorsport.

| Project Information | Details |
|---|---|
| Project ID | NS-026 |
| Direction | Games |
| Development Phase | Phase III |
| Version | v0.1.3 |
| Platform | Windows / Python |
| Language | Python |
| Status | Playable prototype — Windows release available |

## 📖 Overview

**Racing Line** is a pseudo-3D arcade racing game developed within the NESTIMS ecosystem. Inspired by the musical project of the same name, the game combines open-wheel motorsport, a rainy night circuit and a minimalist racing interface.

The player competes against seven computer-controlled drivers in a three-lap race, managing speed, steering and boost while navigating corners and avoiding contact with opponents.

The entire game is implemented in a single Python file. The circuit, cars, scenery and weather effects are rendered procedurally without external game assets or a dedicated 3D engine.

## 🎮 Gameplay

- Compete against seven computer-controlled rivals on a closed circuit.

- Complete three laps and achieve the highest possible finishing position.

- Manage acceleration, braking and steering through corners.

- Use rechargeable boost for temporary extra speed.

- Avoid collisions and off-track areas, which reduce speed.

- Monitor race position, lap times, speed and the circuit map.

## ✨ Key Features

- Perspective-based pseudo-3D rendering with a rear-view camera

- Formula-style racing cars and atmospheric night scenery

- Animated rain, track lighting, barriers and distance fog

- Curvature-dependent arcade handling and opponent speed

- Real-time race ranking, lap timing and best-lap tracking

- Main menu, starting countdown, pause and race results

- Three graphics quality modes: Performance, Balanced and High

- FPS counter and render/display timing diagnostics

- Resizable window and fullscreen mode with preserved aspect ratio

## 🕹 Controls

| Key | Action |
|---|---|
| `W` / Up Arrow | Accelerate |
| `S` / Down Arrow | Brake |
| `A` / Left Arrow | Steer left |
| `D` / Right Arrow | Steer right |
| Left Shift | Activate boost while accelerating |
| Enter | Start race / resume / race again |
| `P` | Pause / resume |
| `R` | Restart race |
| `M` | Return to main menu |
| F2 | Cycle graphics quality |
| F3 | Toggle performance diagnostics |
| F11 | Toggle fullscreen |
| Esc | Exit fullscreen, pause a race or close the game |

## 🧠 How It Works

| Component | Purpose |
|---|---|
| `Track` | Generates a closed circuit using Catmull–Rom interpolation and distance-based sampling |
| `Race` | Updates vehicle motion, boost, computer-controlled rivals, contact and lap timing |
| `View` | Projects the circuit into screen space, draws cars and scenery, and renders the HUD |
| `App` | Manages keyboard input, game states, window scaling and the application loop |

The renderer projects track coordinates into screen space and draws road segments from far to near. Computer-controlled rivals adjust their speed according to track curvature and follow changing lateral positions. Their behavior is rule-based, not reinforcement learning.

## ⚙ Performance

The game renders internally at 960 × 540 and targets 60 FPS. Actual performance depends on the computer.

Version v0.1.3 includes cached car sprites, cached perspective calculations within each frame, adaptive track detail, HUD caching and reuse of the Tkinter display image.

| Mode | Description |
|---|---|
| Performance | Reduced distant geometry and rain particles; nearest-neighbor display scaling |
| Balanced | Intermediate scene detail and bilinear display scaling |
| High | Increased scene detail and rain particles; bilinear display scaling |

Performance mode is enabled by default. Fullscreen scaling preserves the original 16:9 aspect ratio.

## 🛠 Technology Stack

- Python
- Tkinter
- Pillow (PIL)
- Python standard library (math, random, bisect, time, dataclasses, functools, pathlib)
- PyInstaller (Windows executable packaging)

## 💾 Installation

- Download the Windows executable from Releases: [more...](https://github.com/NebulaStack-prog/Racing-Line/releases/tag/v0.1.3)

- Direct download: [RacingLine.exe](https://github.com/NebulaStack-prog/Racing-Line/releases/download/v0.1.3/RacingLine.exe)

- Or run with Python original source code: [more...](RacingLine.py)

### Run from source

```bash
git clone https://github.com/NebulaStack-prog/Racing-Line.git
cd Racing-Line
python -m pip install pillow
python RacingLine.py
```

### Build a Windows executable

```powershell
python -m pip install pyinstaller pillow
python -m PyInstaller --clean --noconfirm --onefile --windowed --name RacingLine RacingLine.py
```

The executable is created at `dist/RacingLine.exe`.

## 🧪 Testing

The source includes a built-in self-test for viewport sizing, circuit continuity, acceleration, boost, race completion and rendering in all three graphics modes.

```bash
python RacingLine.py --self-test
```

The self-test also saves a preview image alongside the source file.

## 📊 Project Status

Racing Line v0.1.3 is a playable Phase III arcade prototype with a published Windows executable. It uses software-rendered pseudo-3D graphics and simplified vehicle dynamics, rather than a full 3D simulation. Audio and music playback are not implemented in the current version.

© NESTIMS
