# Dorinha — Design System (implementation spec)

Spec for building the Dorinha UI. Audience: coding agents (Codex) and developers.
**Source of truth order:** `dorinha_ui/tokens.py` → this file → `docs/screens/*.png` → the Claude Design canvas/PDF (visual reference only).

Entry point: `ui_main.py` (PySide6). Business logic stays in `pipeline.py`, `progress_tracker.py`, `adaptive_audio.py`, `quality_gate.py`, `credentials.py` — the UI never edits them.

---

## 0. Rules for agents (read first)

1. **Language & toolkit:** Python 3.10+ with **PySide6 (Qt 6, Qt Widgets)**. Nothing else for UI.
2. **Do not** use Tkinter, CustomTkinter, ttk, PyQt5/PyQt6, QML/Qt Quick, Kivy, Flet, Electron, web views or HTML/CSS. The PDF/canvas was drawn in HTML: **do not port HTML/CSS**; use the widgets in `dorinha_ui/`.
3. **Reuse, don't recreate.** Every component listed in §5 already exists in `dorinha_ui/widgets/`. Import it. If something is missing, add a new widget in the same folder following the same patterns.
4. **No raw values.** Colors, sizes, radii, fonts and durations come from `dorinha_ui/tokens.py`. QSS goes in `dorinha_ui/styles/dorinha.qss` using `${token}` placeholders.
5. **UI holds no business logic.** `MainWindow` only emits signals and exposes slots (§7). Whisper/DeepSeek code runs in a `QThread` worker. Never block the GUI thread. Connect worker signals to **bound slots of GUI-thread objects, never to lambdas** (a lambda runs in the worker thread and corrupts widgets).
6. **Copy is fixed.** Use the strings in `TEXT` (`main_window.py`). Short, practical, no exclamation marks, no diminutives.
6b. **API key:** stored only through `credentials.py` (Windows Credential Manager). Never in files, logs, `demanda.json` or QSettings.
7. **The mascot's eyes are GREEN** (`eye_green #46C17F`). Use `widgets/portrait.py` for every live pose. Regenerate the static artwork with `python -m tools.export_mascot`.
8. **Done = §12 checklist passes** and `python app.py` runs.

---

## 1. Stack

| Item | Choice | Notes |
|---|---|---|
| Language | Python ≥ 3.10 | type hints, `from __future__ import annotations` |
| UI toolkit | **PySide6 6.8.1** (pinned; works with PyInstaller 6.11.1) | Qt Widgets only. Modules used: `QtCore`, `QtGui`, `QtWidgets`, `QtSvg`, `QtSvgWidgets` |
| Base style | `QApplication.setStyle("Fusion")` + QSS | set by `apply_theme()` |
| Fonts | Fredoka (display) + Nunito (text) | bundled static TTFs in `assets/fonts/`, SIL OFL. Loaded with `QFontDatabase.addApplicationFont` |
| Icons | inline SVG (stroke 2px, round joins) | no icon fonts, no emoji |
| Windows 11 title bar | native, tinted with `pywinstyles` (optional) | keep native frame: snap, drag, resize, a11y |
| Threads | `QThread` + `QObject` worker + signals | see `integration_example.py` |
| Packaging | PyInstaller ≥ 6 | §11 |

Install: `pip install -r requirements-ui.txt`

## 2. Files

```
ui_main.py                 entry point: --self-test, --ui-test, JobWorker (QThread) + Controller
dorinha_ui/
  tokens.py                ALL design tokens
  theme.py                 apply_theme(app), font(), qcolor(), asset(), set_prop(), reduced_motion()
  demand.py                pure Python: files of a demand folder, quality verdict, recent demands
  main_window.py           MainWindow + TEXT (copy) + MODELS
  styles/dorinha.qss       QSS template (${token} placeholders)
  widgets/
    surfaces.py            Background, GlassCard
    sidebar.py             Sidebar (brand, Nova transcrição, Recentes, Abrir outra demanda)
    dropzone.py            DropZone (drag & drop or click; shows the chosen file)
    controls.py            ToggleSwitch, ToggleRow, SegmentedControl
    fields.py              Field, PathPicker, SecretEdit
    buttons.py             PrimaryButton, glass_button, pill_button, danger_button
    feedback.py            StatusLabel, chip, ProgressView (7 steps from progress_tracker)
    demand_view.py         DemandView, FileTile
    portrait.py            shared vector portrait, eyes, ears, paws and sound waves
    mascot.py              pose interpolation, reduced motion and visibility-aware clock
    thinking.py            progress animation and result expressions
  assets/                  app-icon.ico/.svg/.png, mascot SVGs, fonts (static weights, OFL)
tests/test_ui.py           offscreen UI tests
docs/screens/*.png         reference renders
```

## 3. Layout

```
Background (margins 20, gap 20)
├── Sidebar (GlassCard, 236 px)
│     Mascot 58 + "Dorinha"
│     [nav] Nova transcrição
│     RECENTES — up to 8 demands found in "Salvar em" (dot color = quality)
│     stretch
│     [pill] Abrir outra demanda
└── GlassCard (fills) — QStackedWidget
      0 Nova transcrição: h1 · DropZone · Salvar em · Modelo (segmented) · ReviewBox (toggle; key + Salvar/Remover) · status + CTA
      1 Transcrevendo:    mascot (listening) · ETAPA n DE 7 · detail message · bar · % · elapsed · 7 steps in 2 columns
      2 Demanda:          kicker · video name · folder · date · quality chip · banner · file tiles (2 cols) · "Detalhes técnicos" · Abrir pasta / Abrir documento
```

There is no permanent "Arquivos" panel: files belong to a demand and are shown on page 2, after a job ends or when a demand is opened.

## 4. Behaviour

- Defaults: review OFF, model `medium`, output folder `~/Documents` (same as before).
- CTA rules (status text): no file → "Escolha um arquivo." · file missing → "Arquivo não encontrado." · invalid folder → "Escolha uma pasta válida para salvar." · review ON without key → "Informe a chave da API ou desligue a revisão." · otherwise "Pronto para transcrever."
- Review ON: key row appears; CTA becomes "Transcrever e revisar"; on start a confirmation dialog explains that the selected provider receives text and technical quality data; the key is saved with `credentials.save_key`.
- Running: sidebar disabled; progress page shows `progress_tracker` events (`step_index`, `stage_label`, `detail_message`, `percent`, `eta_seconds`, `step_statuses` with `pendente|em_andamento|concluido|pulado|falhou`). Elapsed time ticks every second. The decorative waves are independent of the audio and progress values.
- Done: opens the demand page ("TRANSCRIÇÃO CONCLUÍDA"), recent list refreshed. Quality chip from `avaliacao_qualidade.json`: Aprovada / Com ressalvas / Confira o áudio, with a banner for the last two.
- Failure: if the demand folder already exists, opens it with a red banner "Não foi possível concluir: {etapa}. {mensagem} Os arquivos já salvos estão abaixo."; otherwise back to the form with a red status.
- Files: `dorinha_ui/demand.py` mirrors the names written by `pipeline.run_job`. If the pipeline adds a file, add it to `FILES` there.

## 5. Components

See the module docstrings. Dynamic QSS properties change through `theme.set_prop()`. Worker signals connect to bound slots of GUI-thread objects, never to lambdas.

## 6. Accessibility
- Text contrast ≥ 4.5:1 (tokens already comply; don't put `muted` text on darker fills).
- Every control reachable by Tab; focus ring = 2 px `sky`. Enter on a list row opens the file.
- `setAccessibleName` on icon-only buttons and on the mascot; labels use `setBuddy` (done in `Field`).
- Respect `reduced_motion()` for any new animation. Keep the sidebar still. Use the attentive pose for flagged results, the smiling pose for clean results and the concerned pose for failures. Pause the clock while hidden.
- Minimum hit target 40 px.

## 7. Qt limits (decided, don't fight them)
- QSS has no transitions, transforms, `backdrop-filter`, or gradient text → those effects are painted in Python (`PrimaryButton`, `ToggleSwitch`, `GlassCard`). Cards are translucent over the painted background; there is **no real blur** inside the window. That is intentional.
- Hover "lift" of the primary button is expressed as a bigger shadow, not movement (moving widgets inside layouts causes jitter).
- Title bar stays native. Do not make the window frameless.

## 8. Packaging (Windows)
`build.ps1` builds `app.py` with `--icon dorinha_ui\assets\app-icon.ico`, `--add-data` for `dorinha_ui\assets` and `dorinha_ui\styles`, and runs `--self-test` (dependencies, Qt, SVG plugin, fonts, icon) and `--ui-test`. `installer.iss` uses the same icon.
`theme.asset()` resolves paths both from source and from the PyInstaller bundle (`sys._MEIPASS`).

## 9. Acceptance checklist
- [ ] `python ui_main.py` opens the window with the Dorinha icon (title bar, taskbar, .exe, installer).
- [ ] Layout matches `docs/screens/*.png`; no permanent files panel.
- [ ] CTA enabled/disabled and status text follow §4.
- [ ] Review toggle shows/hides the key row, changes the CTA, asks for confirmation before sending.
- [ ] Key saved/removed only through `credentials.py`.
- [ ] Long jobs never freeze the window; progress shows the 7 steps, skipped steps marked "Pulada".
- [ ] Done → demand page with quality chip; failure → demand page with red banner (or form if no folder yet).
- [ ] Recent demands list the folders inside "Salvar em".
- [ ] `python -m unittest discover -s tests` green; `build.ps1` self-test and ui-test green.
- [ ] Mascot eyes green everywhere; no hard-coded colors outside `tokens.py` / `dorinha.qss`.
