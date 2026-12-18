# Dorinha — offline lecture and audio transcription for Windows

[Português](README.md) · **English**

Dorinha is a free Windows app that turns videos and audio recordings of lectures, classes, meetings, podcasts and interviews into text, right on your computer. Transcription runs locally with OpenAI's Whisper (faster-whisper), so **your audio never leaves your machine**. The text comes out as flowing paragraphs with punctuation fixed on your computer, plus a version with timestamps. If you want, an AI (Gemini or DeepSeek) can review the text and rate the quality of the transcript.

> Dorinha is made for **Portuguese-language recordings**: transcription is set to Portuguese, and the interface is in Brazilian Portuguese.

![Dorinha blinking and changing expression during transcription](docs/screens/dorinha.gif)

[**Download for Windows**](https://github.com/nataliatobiasdev/dorinha.mp3/releases/latest/download/Dorinha-Instalador.exe) · [How to use](#how-to-use) · [AI review](#ai-review-area-optional)

## What’s new in 0.4.3

- **Recoverable review.** If the AI is unavailable or review fails, the local transcript remains accessible. Retry review using the saved text without transcribing audio again.
- **Clearer messages.** Dorinha explains known access, connection, rate-limit and provider availability errors.
- **Windows icon.** Window and shortcut icon handling has been strengthened for the taskbar.

### What’s new in 0.4.2

- **Speech preserved.** Suspect phrases remain available for checking. Treatment comparison uses the correct audio and reports any fallback to automatic treatment.
- **Safer review.** Large changes, altered numbers or negations keep the original passage and mark the review incomplete. Always check the result against the audio.
- **Stopping and files.** Interrupted jobs retain their status, document writes protect the previous version, and entries can be removed from recent jobs without deleting files.
- **Clearer results.** The dashboard distinguishes original and treated audio, displays warnings, and labels speech coverage as an estimate when available.

## Download

**[⬇ Download the Dorinha installer for Windows](https://github.com/nataliatobiasdev/dorinha.mp3/releases/latest/download/Dorinha-Instalador.exe)**

This link always gives you the latest version. You can see every version and its release notes on the [releases page](https://github.com/nataliatobiasdev/dorinha.mp3/releases).

- Windows 10 or 11, 64-bit.
- No admin rights and no Python needed: everything comes with the installer.
- The first time you use each model, Dorinha downloads it from the internet (about 1.5 GB to 3 GB, depending on the model).
- If Windows says "Windows protected your PC", click **More info** → **Run anyway**. The warning shows up because the installer is not code-signed yet.

### Updating Dorinha

Since version 0.4.0, Dorinha checks GitHub for updates. You choose when to install them.

- When it opens, it looks for a new version (at most once a day). If there is one, an **Atualizar para X** button shows up at the bottom of the sidebar. You can also click **Procurar atualização** there.
- The button shows the release notes. On **Atualizar agora**, it downloads the installer, checks its size and the SHA-256 published by GitHub, closes, installs silently and opens again, already updated.
- Updating is not available during a transcription.
- Demands, downloaded models and API keys stay where they are.
- The only thing sent is a public request to GitHub. To turn off the automatic check, untick the option in the update window.

If you are on 0.3.3 or earlier, install the latest version once from the link above. From then on, use the button.

## How to use

![New transcription before selecting a file](docs/screens/1-nova-vazia.png)

1. **Drag the video or audio file** onto the drop area ("Arraste um vídeo ou áudio aqui"), or click it to choose the file. It accepts MP4, MKV, MOV, AVI, WEBM, MP3, M4A, WAV, FLAC, OGG, AAC, WMA and OPUS. If the file is on Google Drive, download it first.
2. Under **Salvar em** (Save to), choose where transcripts are saved. The default is Documents.
3. Choose a **Modelo de transcrição** (transcription model).

   | Model | When to use it |
   |---|---|
   | `medium` | Balanced. **Recommended.** |
   | `large-v3` | Most accurate and slowest. Uses more memory. |
   | `large-v3-turbo` | Close to `large-v3` accuracy, lighter. Good for hard recordings. |

   The first time you use a model, Dorinha downloads it: about 1.5 GB (`medium`), 3 GB (`large-v3`) or 1.6 GB (`large-v3-turbo`).

4. Pick the **Tratamento do áudio** (audio treatment) mode. See [below](#audio-treatment).
5. If you want, turn on the **Revisão com IA** (AI review area) and choose Gemini or DeepSeek. See [below](#ai-review-area-optional).
6. Click **Transcrever** (Transcribe) or **Transcrever e revisar** (Transcribe and review).

![Form ready to transcribe](docs/screens/3-pronto.png)

### Progress in 7 steps

While it works, the screen shows the current step, the total percentage and the elapsed time:

1. Audio extraction
2. Quality analysis
3. Noise cleanup
4. Volume adjustment
5. Transcription
6. AI review
7. Final document

Dorinha only cleans up noise and adjusts the volume when the audio needs it. When it doesn't, those steps show as skipped. The review step also shows as skipped when it is turned off.

The waves beside Dorinha are decorative. The bar and percentage show actual progress. For a still mascot, turn off Windows animation effects in Accessibility settings before starting Dorinha, or set the environment variable `DORINHA_REDUCED_MOTION=1`. The steps, percentage and clock will still update.

![Progress in 7 steps](docs/screens/4-progresso.png)

To stop, click **Interromper**. Confirm to stop at the next safe point or choose **Continuar** to keep transcribing. Files already saved stay in the folder.

![Confirmation before stopping transcription](docs/screens/2-confirmacao.png)

### The demand page

Each transcription becomes a **demand**: its own folder, named with the date and the file name. When the work finishes, the demand page opens with:

- **Quality badge** (only when the review is on):
  - **Aprovada** (approved): the review found no problems.
  - **Com ressalvas** (with caveats): some parts should be checked against the audio.
  - **Confira o áudio** (check the audio): the transcript may be unreliable. If the online review finished, the revised text is also available.
  - **Revisão incompleta** (incomplete review): one or more returned passages had major differences. Dorinha preserved those passages from the original text.
- The main **files**: the Word document, the revised text, the flowing text, the timestamped text and the processed audio.
- **Summary and transcription details** show the information recorded during processing.
  - audio length, word count and completed steps,
  - an estimated speech coverage when sufficient data is available, Whisper's average confidence, speaking pace and transcription speed;
  - a minute-by-minute confidence chart, with the minutes worth a listen marked in pink (hover to see each minute);
  - what Dorinha noticed in the audio and what she did about it;
  - the AI review score and the first passages flagged for checking.
  Dorinha smiles when the job finishes without warnings. She looks attentive when the review flags a passage or confidence is low, and concerned when a job fails. The error panel explains the problem and how to retry. See `erro.txt` for details. A transcription you stopped does not count as an error. Whisper's confidence is an indicator for comparing passages, not an accuracy percentage.
- **Detalhes técnicos** (technical details): the audio diagnosis, up to five distinct samples, confidence per segment, the AI assessment and the time each step took.
- **Abrir documento** (open document) and **Abrir pasta** (open folder) buttons.

![Summary with passages to check](docs/screens/5-demanda-ressalvas.png)

<details>
<summary>See examples of an approved transcript and a quality warning</summary>

![Approved transcript](docs/screens/7-concluida.png)

![Result flagged for an audio check](docs/screens/6-demanda-reprovada.png)

![Incomplete review with original text preserved](docs/screens/8-revisao-incompleta.png)

</details>

### Sidebar

- **Nova transcrição** (new transcription) goes back to the form.
- **Recentes** (recent) lists the demands in the "Salvar em" folder, newest first.
- **Abrir outra demanda** (open another demand) opens a demand stored in another folder.
- **Gerenciar** (manage) shows two actions on each demand. The **×** removes it from the recent list and keeps the files. The trash button asks for confirmation and moves the whole folder to the Windows Recycle Bin when that can be done safely. Folders containing extra files or redirects are preserved.
- While transcribing, **Interromper** (stop) ends the job at the next safe point and keeps the files already saved. Closing the window with the X asks for confirmation.

## Flowing text (always, on your computer)

Every transcript produces `transcricao.txt` and `transcricao.docx` as **flowing text**. Segments are joined with paragraphs at long pauses and adjustments to spacing, capitalization, punctuation and repeated words. Phrases suspected of being generated during silence are retained and flagged for checking. `transcricao_original.txt` keeps the raw output, one segment per line.

## Timestamped version

Each demand also has `transcricao_com_tempos.txt`, and the same version is at the end of `transcricao.docx`: short blocks, each starting with the moment in the audio, such as `[12:34]` or `[1:02:15]`, so you can find a passage to check quickly.

## What's in the demand folder

| File | What it is |
|---|---|
| `transcricao.docx` | The single Word document: alerts, audio quality, AI-revised text (when reviewed), flowing text and the timestamped version |
| `transcricao.txt` | Flowing text in paragraphs, normalized on your computer |
| `transcricao_com_tempos.txt` | Transcript in blocks with `[mm:ss]` timestamps |
| `transcricao_original.txt` | Raw Whisper output, one segment per line |
| `texto_normalizado.txt` | Text after review, with original passages preserved when the review is incomplete. Absent if review was off, skipped or failed before returning text. |
| `audio_original.wav` | Audio extracted from the video |
| `audio_melhorado.wav` | Treated audio. Only when a treatment was applied; otherwise the extracted audio is transcribed. |
| `amostras/` | Up to five distinct clips, each up to 15 s |
| `diagnostico_audio.json`, `segmentos.jsonl`, `confianca_transcricao.json`, `avaliacao_qualidade.json`, `tempos_processamento.json` | Technical details |
| `demanda.json` | Demand summary with the filename and selected options. The video is not copied. Older demands may contain the original path. |

Demands made before version 0.3.2 may also have `transcricao_e_avaliacao.docx` and `transcricao_com_tempos.docx`. That content is now all in `transcricao.docx`.

## Audio treatment

**Tratamento do áudio** (audio treatment) on the form has three modes:

| Mode | What it does |
|---|---|
| **Automático** (automatic, default) | Measures the recording and applies only the filters it needs. |
| **Testar e escolher** (test and choose) | Compares treatments on up to three 20 s passages using the same Whisper model. If comparison fails, it reports the fallback to automatic treatment. Takes a few extra minutes. |
| **Desligado** (off) | Transcribes the audio as it came from the file. |

**What is measured** (in `diagnostico_audio.json`): channels, loudness, clipping, noise, hum, bandwidth and signs of muffled or unclear speech. Up to five 15 s samples help compare points in the recording. Identical samples in short files are analyzed once.

**Possible treatments**, each with its reason recorded: channel choice, high-pass (70 or 100 Hz), hum notch filters, clipping repair, noise reduction tuned to the contrast, consonant-band boost, dynamic levelling between speakers, normalization to -18 LUFS and a limiter. The summary also goes into the Word documents.

Room echo cannot be removed reliably without an audio AI model; it is only flagged.

## AI review area (optional)

The review is **off by default**. When it is on, Dorinha sends **the transcript and technical quality data** (such as confidence indicators and audio filters) to the AI you pick. It fixes punctuation and spelling, organizes paragraphs, flags passages that don't make sense and gives the quality badge. Dorinha asks you to confirm before sending anything. Each tab has a **Como configurar** (how to set up) button with a step-by-step guide.

If review cannot finish, the local transcript remains available. The message explains known errors, and **Tentar revisão novamente** (retry review) sends the saved text after confirmation. The audio is not extracted or transcribed again. If the provider is temporarily unavailable, wait before retrying.

![Unavailable review with the retry option](docs/screens/9-revisao-indisponivel.png)

Dorinha checks each response for signs of substantial differences from the submitted text. When it finds them, it preserves the original passage and marks the review incomplete. This check cannot guarantee fidelity, so listen to the recording as well.

- **Gemini (first tab):** free, no credit card, through [Google AI Studio](https://aistudio.google.com/apikey). The free tier has per-minute and per-day limits, per project. The daily quota resets at midnight Pacific time. See your limits at [aistudio.google.com/rate-limit](https://aistudio.google.com/rate-limit). When the per-minute limit is hit, Dorinha waits and retries. On the free tier, Google may use the text you send to improve its products.
- **DeepSeek:** pay as you go, with a prepaid balance (details below).

With review off, the transcript stays on your computer. Model downloads and update checks may still use the internet.

### DeepSeek

### Why do you need account balance?

The DeepSeek API is a **pay-as-you-go** service, separate from the free DeepSeek chat website and app. Each review uses *tokens* (pieces of text), and the cost comes out of a **prepaid balance** on your developer platform account. With a zero balance, the API rejects the request with error **402 Insufficient Balance** and the review fails. Your original transcript is still saved.

The cost is low: a one-hour lecture usually costs a few US cents. See current prices on [Models & Pricing](https://api-docs.deepseek.com/quick_start/pricing).

### Step by step: create the account and the API key

1. Go to **[platform.deepseek.com](https://platform.deepseek.com/)** and sign up (or sign in). This is the developer platform, not the chat.
2. **Add balance:**
   1. Open **Top up** ([platform.deepseek.com/top_up](https://platform.deepseek.com/top_up)).
   2. Choose an amount. A few dollars cover many reviews.
   3. Pay with one of the methods offered on the page (credit card, PayPal or others, depending on your country).
   4. Check your balance under **Usage** / **Billing**. It may take a few minutes to show up.
3. **Create the key:**
   1. Open **API keys** ([platform.deepseek.com/api_keys](https://platform.deepseek.com/api_keys)).
   2. Click **Create new API key**.
   3. Give it a name, such as `Dorinha`, and confirm.
4. **Copy the key right away.** It starts with `sk-`, and DeepSeek shows the full key only once. If you lose it, delete that key and create a new one.
5. In Dorinha:
   1. Turn on the **Revisão com IA** and pick the **DeepSeek** tab.
   2. Paste the key into **Chave da API** (API key).
   3. Click **Salvar** (Save).

### Where the key is stored

- The key is stored in **Windows Credential Manager**, for your Windows user only. Each provider has its own key. Dorinha fills them in for you next time.
- It is never written to files, logs or the demand folder.
- To delete the key from your computer, click **Remover** (Remove).
- If your key leaks, delete it under [API keys](https://platform.deepseek.com/api_keys) and create a new one.

## Tips and limits

- **Always check against the audio.** The transcript may have errors, omissions or sensitive data. The quality badge is a suggestion, not a guarantee.
- **NVIDIA GPU:** if there is a CUDA-capable card, Dorinha uses the GPU. If the GPU fails, it carries on on the CPU without losing what it already transcribed.
- **Models** are stored in `%LOCALAPPDATA%\Dorinha\modelos`. A model already in the Hugging Face cache can be reused. If a file repeatedly fails to open, Dorinha prepares a replacement before replacing the existing copy.
- **If something fails,** the `erro.txt` file in the demand folder has the technical details.
- **Weak, muffled or noisy audio:** see [Audio treatment](#audio-treatment). For hard recordings, the `large-v3` or `large-v3-turbo` model helps most. Echo and robotic voice are flagged, not removed.
- **Part of the speech has no text:** an estimated coverage below 80% produces a warning. The estimate may be unavailable. Check the recording using the timestamped version.
- **Very repetitive text or very low confidence:** Dorinha skips the online review, at no cost, and delivers the raw text with a warning.
- WAV files are uncompressed and can get large. You can delete them afterwards if you don't need them.

## For developers

<details>
<summary>Run from source, tests and build</summary>

The project uses Python 3.12 and PySide6 (Qt Widgets). The UI lives in `dorinha_ui/` (design system in `docs/DESIGN_SYSTEM.md`). Processing lives in `pipeline.py`, `adaptive_audio.py`, `quality_gate.py` and `model_runtime.py`.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt -c requirements-windows.lock
.venv\Scripts\python.exe app.py
```

Tests (no windows open):

```powershell
$env:QT_QPA_PLATFORM='offscreen'; .venv\Scripts\python.exe -m unittest discover -s tests -v
```

Installer: with Inno Setup 6 installed, run `powershell -ExecutionPolicy Bypass -File .\build.ps1`. The output is `installer-output\Dorinha-Instalador.exe`. The build runs the tests, packages `app.py` with PyInstaller, runs `--self-test` and `--ui-test` on the executable and builds the installer. GitHub Actions does the same on every push.

</details>

**Keywords:** Portuguese transcription, offline transcription, speech to text, Whisper GUI for Windows, transcribe lectures, transcribe video to text, audio to Word document, local AI transcription, free transcription software.
