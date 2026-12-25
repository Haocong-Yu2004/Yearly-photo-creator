# Yearly Photo - Annual Photo Mosaic

Yearly Photo is a local Windows desktop application for turning a collection of photos into a shareable annual photography poster. Import JPG or PNG files and the app automatically builds a staggered photo wall with an editable, dimensional year centered over it. The interface and all original-photo processing stay on your computer; photos are never uploaded.

Chinese README: [README.md](./README.md)

Product specification (Chinese): [`Yearly Photo - 最终目标与实现方案.md`](./Yearly%20Photo%20-%20最终目标与实现方案.md)  
Implementation contract: [`docs/ARCHITECTURE.md`](./docs/ARCHITECTURE.md)

## Run the Portable Build

1. Extract `dist/YearlyPhoto-Windows-x64.zip`.
2. Double-click `YearlyPhoto/YearlyPhoto.exe`.
3. Select photos, import a whole folder, or choose **Load 61 sample photos** to explore the editor immediately.
4. Adjust the year style, layout, crops, or focal points, then export JPG or PNG.

System requirements: Windows 10/11 x64 and Microsoft Edge WebView2 Runtime. WebView2 is normally included with Windows 11. If it is missing, the app displays the official installation link. The packaged build does not require Python, Node.js, or developer dependencies.

## Features

- **Chronology Studio workspace:** a dark negative-library rail on the left follows the photo order on the poster, a proofing desk occupies the center, and the right panel switches between three contextual stages: **01 Composition**, **02 Year**, and **03 Export**. Use `Alt+1 / 2 / 3` to jump directly between them. Selecting a photo exposes lock, crop, replace, and remove actions in the left rail. When the right panel is collapsed, the vertical icon rail still provides direct access to every stage.
- **Inline project naming:** use the pencil button beside the project name or choose Rename Project from the project menu. The new name is reflected in the workspace, saved `.yphoto` project, and the default export filename.
- **Import and library:** multi-select JPG, JPEG, and PNG files; recursively import folders; drag and drop files; isolate corrupt images; detect duplicates by content fingerprint; correct EXIF orientation; preserve transparent PNG alpha; support Chinese paths.
- **Automatic layouts:** staggered vertical mosaic and equal-height rows; upper, middle, and lower regions; glyph-aware active avoidance using the actual rendered year mask; full-bleed direct overlay mode. Color orders include cold-to-warm gradient, reversed order, similar-color clustering, brightness, capture time, and random ordering.
- **Color analysis without altering originals:** 320 px analysis images are used to extract Lab values, warmth, brightness, saturation, and representative colors. The original photos are never color-graded.
- **Year appearance:** eight built-in presets: Classic 3D, Minimal Gradient, Pure White, Soft Rounded Glow, Hollow Outline, Champagne Metal, Retro Print, and Digital Clock. Six glyph families, gradient/solid/outline fills, independent color stops, gradient angle, stroke, tracking, weight, opacity, bevel, sheen, shadow, glow, and per-digit coloring are supported. Custom appearances can be saved as **My Styles**.
- **Editing workflow:** drag to swap photos, lock positions, remove photos from the project, zoom and pan crops, set focal points, drag the year with center snapping, compare three candidate layouts, preview styles with `Esc` to cancel, merge continuous drags into one undo step, and undo/redo across edits.
- **Project files:** `.yphoto` stores layout placements, crops, focal points, locks, style snapshots, and export settings. Moved originals can be relocated when reopening a project. A separate automatic recovery copy is maintained.
- **High-quality export:** every output is rendered again from the original images. Supports JPG and PNG, 2K/4K/6K/8K, quality 40-100, optional file-size limits, full poster/photo-wall-only/transparent-year-layer exports, progress reporting, cancellation, and atomic temporary-file writes. Input photos are never overwritten.
- **Local and restricted by design:** pywebview with Edge WebView2 provides the desktop shell. The resource server listens only on a random `127.0.0.1` port and requires the random session token plus an opaque photo ID. It never accepts a caller-supplied filesystem path.

## Run from Source

The current development and test environment uses Python 3.10 and Node.js v24. If Windows also exposes the Microsoft Store `python` placeholder, invoke the real interpreter path explicitly.

```powershell
# Runtime and development dependencies
& 'C:\Program Files\Python310\python.exe' -m pip install -r requirements.txt

# Build the frontend on first run or after frontend changes
Set-Location frontend
npm ci
npm run build
Set-Location ..

# Launch the desktop app
& 'C:\Program Files\Python310\python.exe' desktop.py
```

Frontend-only development:

```powershell
Set-Location frontend
npm run dev

# Open http://127.0.0.1:5173/
# Empty-state preview: http://127.0.0.1:5173/?empty=1
```

Without pywebview, the frontend runs in an offline browser-demo mode. Interaction and real file-download exports work there, but native file dialogs and Open Containing Folder are available only in the desktop build.

## Verification

```powershell
# Python: import, layout, year rendering, composition, bridge, projects, export
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
& 'C:\Program Files\Python310\python.exe' -m pytest tests -q

# Frontend type checking and production build
Set-Location frontend
npm run build

# Browser interaction checks; start `npm run dev` first
node scripts/interaction-check.mjs
```

Current verification results:

- Python backend and bridge tests: `85 passed`
- Frontend `vue-tsc` and Vite production build: passed
- Playwright interaction checks: all `15` checks passed
- Viewport checks at 1440x900 and 1024x768: no horizontal overflow
- Native pywebview window and PyInstaller portable build: launched and verified locally

## Packaging

```powershell
.\build.ps1
```

The build script runs backend tests, builds the frontend, collects the one-directory PyInstaller bundle, and produces:

- `dist/YearlyPhoto/YearlyPhoto.exe`
- `dist/YearlyPhoto-Windows-x64.zip`

Use `.\build.ps1 -SkipTests` when repackaging without rerunning backend tests.

## Project Layout

| Path | Purpose |
|---|---|
| `desktop.py`, `yearly_photo/desktop.py` | Desktop entry point, WebView2 check, window lifecycle, close protection |
| `yearly_photo/api.py` | pywebview bridge for import, layout, projects, styles, and export jobs |
| `yearly_photo/server.py` | Local static server and restricted photo-resource server |
| `yearly_photo/engine/photo_library.py` | Photo import, derivative cache, color analysis |
| `yearly_photo/engine/layout.py` | Mosaic, glyph-aware placement, equal-height rows, color ordering |
| `yearly_photo/engine/year_art.py` | Digit outlines, distance-field materials, bevels, lighting |
| `yearly_photo/engine/compose.py` | Original-resolution composition, memory control, encoding |
| `yearly_photo/demo_gallery.py` | Original procedural fallback gallery that needs no external assets |
| `frontend/src/` | Vue workspace, Canvas renderers, history, and browser demo bridge |
| `resources/fonts/` | Redistributable fonts with their OFL license files |
| `tests/` | 85 backend and bridge tests |
| `frontend/screenshots/` | UI verification screenshots |

## Application Data

Normal runtime caches, automatic recovery data, custom styles, preferences, and logs are stored under `%LOCALAPPDATA%\YearlyPhoto`. The cache contains thumbnails, analysis derivatives, and metadata only. No background server remains after the application exits.

## Known Limits and Release Notes

- Custom digit outlines target `0-9`. The year field currently accepts four digits, matching the annual-poster use case.
- Active avoidance uses the actual rendered year mask to assign visible regions. Extreme aspect ratios or large numbers of panoramic photos can still produce substantial cropping. Candidate layouts are available for comparison.
- The first release does not include RAW/HEIC import, cloud sync, accounts, subject recognition, AI photo enhancement, or photography statistics.
- 8K export requires more memory and time. Actual duration depends on photo count, total pixel count, output quality, and storage speed.
- **Demo photo licensing:** the 61 sample images under `frontend/public/demo` and the packaged demo resources were downloaded during development from Lorem Picsum fixed-seed URLs; Lorem Picsum sources its library from Unsplash. They are intended for development, layout validation, and offline demonstration. Per-photographer credits and original Unsplash links were not stored. Before public, commercial, or broad redistribution, verify the Unsplash license and attribution requirements for each image or replace the set with self-created or clearly licensed material. `yearly_photo/demo_gallery.py` remains available as an original procedural fallback generator.
- **Fonts:** Archivo Black, Fredoka, Playfair Display, and Alfa Slab One are distributed under the SIL Open Font License. Their license files are included in `resources/fonts`.

## Browser Demo versus Native Build

- Native mode uses the Python engine for import, layout, project I/O, and original-photo export. Browser demo mode approximates these operations in TypeScript for UI and interaction verification.
- Canvas previews and Python exports share the same project snapshot, normalized coordinates, and style fields. Materials are implemented separately with Canvas 2D and NumPy/OpenCV, so fine bevel and sheen details can differ slightly; the final exported image is the authoritative result.
- Native file dialogs, real `.yphoto` files, relocation, and cancellable background jobs are provided by the Python bridge. The browser demo cannot open the system file manager.
