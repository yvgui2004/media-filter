# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.2.3] — 2026-11-29

### Added

- UI guardrail tests (`tests/test_ui_spec.py`) scan the UI sources for bare Qt
  controls, colour literals, sub-10px QSS sizes, off-scale font weights and
  large fixed dialog sizes. A contrast check now also enforces 4.5:1 for every
  text token on `canvas`, `surface`, `sunken`, `header` and the 10% soft tints.
  `docs/UI_SPEC.md` is now v1.2 with no open migration debt.

### Changed

- The light palette's `ink_3`, `accent`, `amber` and `green` are darker so every
  text pairing on `canvas`, `surface`, `sunken`, `header` and the 10% soft tints
  clears 4.5:1: meta text on the bars went from 4.48 to 5.03, accent text from
  4.34 to 4.90, and warning text from 4.12 to 4.85. The brand mark's default
  accent follows the token.
- The first-run mode cards drop the radio dot; the accent border already marks
  the selection, as on the settings page.
- `docs/UI_SPEC.md` is now v1.2: it records the English minimum width (1062 vs
  980 in Chinese), the scan-line/scrollbar radius exceptions, and corrects the
  note about Chinese vs English text width.
- The last colour literals in the title bar, empty state and table error text
  now come from `ui/tokens.py`; the settings page's 8–9.5px micro type is at
  least 10px (12px at the 1.15× B4 scale); every 5/7/9px corner radius was
  normalised to the spec's scale.
- `CheckRow` moved to `ui/widgets/controls.py` so other dialogs can reuse it,
  and the first-run settings minimum height dropped from 620 to 560 so it fits
  1366×768 at 125%.
- The AI setup guide row is registered in the UI spec as the one dismissible,
  non-permanent exception to the four-layer main window.

## [0.2.2] — 2026-11-28

Bug-fix release: the batch dialog updates its fields in place instead of
rebuilding the page, and the controls that did not respond now work.

### Fixed

- Picking an option on the compress page no longer rebuilds the whole form,
  which made every label flash on each change. The encoder, target container,
  output location and overwrite policy now update their dependent fields in
  place; the expanded advanced panel updates its own fields when the encoder
  changes, stays open, and keeps the scroll position. Switching containers
  also relabels the AAC row to Opus inside WebM.
- 高级选项 now expands below its row in the current scroll view, the way the
  fast-convert page does, instead of opening as a separate dialog. The panel is
  laid out before it is revealed and scrolled into view.
- Fast convert no longer flashes the whole form when picking a container,
  audio policy or subtitle policy. The compatibility note and the three-cell
  stream strip are fixed widgets that update their text and dot colour in
  place; the encoder probe also no longer rebuilds non-compress pages when it
  finishes.
- Switching from compress to fast convert no longer leaves a stray white
  box under the stream strip. The compress form puts its quality/container
  row in a `QGridLayout` added directly to the form; the old cleanup only
  detached direct widgets, so those fields stayed parented and kept painting
  beneath the next task. Clearing now recurses into nested layouts.
- Fast convert's advanced panel no longer shows the hardware CPU-fallback
  tick. That task copies the video stream and never picks an encoder, so the
  setting could not apply; the greyed-out tick read as a control that would
  not respond. The row remains in compress, where a hardware encoder exists.
- The empty state's five-frame mark keeps its top and bottom borders on the
  first paint at scaled displays. The frame border is now inset 1.5px inside
  the widget; at 125%/150% scaling Qt's opacity-effect pixmap rounds the
  widget's fractional device height down, so an edge-touching 1px stroke still
  lost its outer row until the next full repaint.
- Picking a new value in the batch dialog no longer rebuilds the form inside
  the dropdown's own click event. The rebuild deletes the field that owns the
  popup, and choosing MKV crashed Qt natively (access violation in
  Qt6Widgets). The rebuild now runs after the popup has closed, waits while any
  menu is still open (an encoder probe can finish mid-menu), and is coalesced
  so one pick triggers one rebuild.
- The bitrate column now shows its unit (`2.60 Mbps`, `128 kbps`) instead of a
  bare number that read `0.1` for a 128 kbps audio file. Tag chips that do not
  fit collapse into a `+N` chip, with the full list in the tooltip.
- The batch dialog no longer pins itself to 960×760; it clamps to the screen's
  work area, the form and summary rail scroll when space is short, and the
  target-container field is top-aligned with the quality row.
- The compress task's quality segment and target-container dropdown now share
  one grid row instead of two independently top-aligned blocks, so the label
  and option bar stay aligned when font metrics or display scaling differ.
- Choosing the custom output folder now reveals and focuses the target-folder
  field, so the path is visible without scrolling for it.
- Every dropdown option is now clickable. Mouse clicks moved the highlight but
  never emitted the choice (only keyboard Enter did), so the batch dialog's
  container list appeared stuck on MP4 and the custom output folder could not
  be selected at all. A rebuilt form also no longer touches the deleted field
  after the value signal returns.
- The settings tag page no longer spreads spare height between tag groups,
  which left several blank rows in the built-in tag list.

## [0.2.1] — 2026-11-21

Interaction and popover polish.

### Changed

- Ticking is now the table's only persistent selection state. Clicking a row
  ticks it; dragging shows a transient preview (blue for tick, a dashed
  outline for untick), commits on release and clears the highlight. Batch
  processing and export use ticks only, show the tick count, and are disabled
  when nothing is ticked.
- The AI mode popover now lands from the caret with a 170ms rise, three cards
  fading in 20ms apart and the 8-cell upload strips sweeping in lockstep.
  Picking a mode pulses the chosen card, swaps the mode word with a fade and
  retracts in 100ms after a short confirmation beat; the caret rotates
  instead of swapping icons. The hybrid-without-labels warning unfolds by
  height instead of popping the menu taller.
- The context menu acts on the row under the cursor without changing ticks;
  "Clear Ticks" clears every tick, including files hidden by filters.
- Portable packages now include `LICENSE` and `THIRD_PARTY_NOTICES.md`; the
  FFmpeg notice names the pinned BtbN build and links its exact source commit
  and build scripts.
- README now lists the 8 local YOLOv8n tags explicitly and marks scene,
  shot-size and technical tags as cloud-only.

### Fixed

- The AI mode popover now matches the design prototype's layout: 73px cards,
  a 35px header with the legend packed at the prototype's 5px gaps, a 24px
  warning row instead of 36px, full-height scope strips, the sliders icon and
  12px chevrons in the footer, and the prototype's wording (本地, 仅匹配,
  回退本地).
- The batch dialog's 高级选项 row could not be opened: the click target was an
  empty layout beside the actual disclosure row, so it had no size and never
  received a click. The row now wraps the line, chevron, title and summary and
  responds to mouse and keyboard.
- The portable build's version resource now tracks the release version.

## [0.2.0] — 2026-11-21

GPU-accelerated tagging and one batch-processing dialog.

### Added

- **GPU inference on Windows.** Local tagging now uses ONNX Runtime DirectML, so
  NVIDIA, AMD and Intel GPUs all accelerate the same YOLOv8n model. Advanced
  settings offers Auto / CPU / GPU, lists the detected adapter, skips the WARP
  software renderer, and falls back to CPU if the DirectML session fails.
- **Local colour tags for cats, dogs and cars.** A detected animal or vehicle
  also gets a colour prefix (`黑猫`, `白狗`, `白车`) sampled on this PC: the
  detection box is cropped to the animal centre or vehicle body band, converted
  to HSV with NumPy (no OpenCV), and voted across frames so a single odd frame
  cannot decide the result. Advanced settings has a "sample colour tags locally"
  switch (on by default); cloud-only mode disables it. Cache keys include whether
  colour sampling is on and the palette version, so toggling it re-tags instead
  of serving stale labels.
- Settings mode cards drop the radio dot; the accent border marks the selection.
  The first-run cards keep the dot.
- Tag-triggered release workflow: pushing `v*` runs tests and pyright, downloads
  the pinned FFmpeg and model inputs (SHA-256 verified), builds the portable
  zip, publishes the Release with notes and a `.sha256` file, and optionally
  opens the winget update PR. A manual dry run keeps the zip as an artifact.
- The YOLOv8n ONNX weights are published as a pinned `model-v1` release asset so
  CI builds are reproducible without committing binaries.
- **One batch-processing entry.** The separate batch-command and format-convert
  toolbar buttons are merged into a single 批量处理 dialog with three task cards
  (fast convert, compress, custom FFmpeg). It builds per-file commands for
  x265 / x264, NVIDIA NVENC and AMD AMF with a CPU fallback, plans collision-safe
  output paths, previews the exact commands, shows overall and per-file
  progress, and summarises successes, failures and size savings.

### Fixed

- Switching tasks in the batch dialog resets the form to the top instead of
  leaving it scrolled halfway down the previous task.
- The advanced-options summary line hides while the panel is expanded.
- The hover row lookup in `select_field.py` is narrowed for pyright.

## [0.1.1] — 2026-11-20

Reliability release: every fix below came from reproducing the issue against a
real FFmpeg build on Windows.

### Fixed

- **Batch commands with spaces in the path.** Windows was launched through
  `shlex.split(posix=False)`, which kept the literal quotes and made FFmpeg fail
  with "Error opening input". Commands now go to `Popen` as a string on Windows,
  and `%` is escaped correctly in generated `.bat` files.
- **Silent batch failures.** Running a batch now reports succeeded / failed
  counts and the tail of each failure's stderr, and cancelling stops after the
  current file instead of racing through the rest.
- **Slow scan cancel.** Cancelling a scan now kills the running `ffprobe`
  instead of waiting for the timeout (measured 0.46 s instead of ~5 s).
- **Audio files shown as failed AI targets.** An audio-only file no longer gets
  an invented video bitrate or enters AI tagging; it shows `—` for tags.
- **Table rows after deletion.** `remove_rows` rebuilt the path → row index so
  later edits and selections act on the right file.
- **Window close during work.** `closeEvent` cancels and joins the scan / tag
  workers, with a logged fallback terminate.
- **Tag palette drift.** The local model now only emits the 8 built-in tags it
  can actually recognise; scene / shot / technical tags stay cloud-only. Cache
  keys include the enabled tag set, so changing the palette re-tags instead of
  serving stale results.
- **Cloud endpoint hard-coded to localhost.** Removed; endpoints are read from
  settings. Requests retry once without `reasoning_effort` when an
  OpenAI-compatible server rejects it with HTTP 400.
- **Deleting to the Recycle Bin without `send2trash`.** The app now explains the
  missing dependency instead of deleting in place, and only removes rows that
  were actually deleted.
- **Filter refresh on newer Qt.** Uses `beginFilterChange` / `endFilterChange`
  with an `invalidateFilter` fallback.

### Added

- Rotating log at `%LOCALAPPDATA%\media-filter-v2\mediafilter.log` (1 MB × 3)
  plus hooks for uncaught exceptions in the main thread and in workers.
- `python -m mediafilter [folder]` scans a folder on launch; the frozen
  `MediaFilter.exe <folder>` does the same.
- `docs/screenshots/` with light, dark, batch and settings captures and a demo
  GIF, generated from the real widgets by `scripts/capture_screenshots.py` and
  `scripts/capture_gif.py`.
- GitHub Actions CI (Windows): pytest + pyright on every push and pull request.
- `THIRD_PARTY_NOTICES.md` covering FFmpeg (GPL-3.0), YOLOv8 (AGPL-3.0) and
  PySide6 / Qt (LGPL-3.0); LICENSE now names the copyright holder.
- `pyrightconfig.json` is portable and tracked; `pyright` is part of the `dev`
  extra.
- Landing page source at `docs/index.html` (GitHub Pages).

### Changed

- Test suite grew from 117 to 128 cases; pyright reports zero errors.
- README: new hero with demo GIF, direct download button, log path, local vs
  cloud tag coverage, and development / CI notes.
- `使用文档.md` and the portable package note now use `%LOCALAPPDATA%` for the
  config path and document the log file.
- Removed the unused local "color tag" setting from the settings dialog and
  config.

## [0.1.0] — 2026-11-19

First public release.

### Added

- Recursive folder scan with real `ffprobe` metadata (size, duration, video /
  audio bitrate, format, modification time).
- Sortable / filterable table with checkboxes, live totals, TXT export.
- AI tagging: local YOLOv8n (ONNX Runtime), hybrid local-first + cloud, and
  cloud-only modes, with per-file caching and 26 built-in tags.
- Batch FFmpeg command generation (x265 / NVENC presets), copy / save `.bat` /
  run, plus format conversion (stream copy or re-encode).
- Light / dark / system themes, Chinese and English UI.
- Portable Windows build with Python, FFmpeg and the model bundled.