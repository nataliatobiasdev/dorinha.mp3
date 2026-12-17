# Dorinha — offline lecture and audio transcription for Windows

[Português](README.md) · **English**

Dorinha is a free Windows app that turns videos and audio recordings of lectures, classes, meetings, podcasts and interviews into text, right on your computer. Transcription runs locally with OpenAI's Whisper (faster-whisper), so **your audio never leaves your machine**. If you want, you can turn on a review step where DeepSeek AI fixes punctuation and rates the quality of the transcript.

> Dorinha is made for **Portuguese-language recordings**: transcription is set to Portuguese, and the interface is in Brazilian Portuguese.

![Demand page with quality badge](docs/screens/5-demanda-ressalvas.png)

## Download

**[⬇ Download the Dorinha installer for Windows](https://github.com/nataliatobiasdev/dorinha.mp3/releases/latest/download/Dorinha-Instalador.exe)**

This link always gives you the latest version. You can see every version and its release notes on the [releases page](https://github.com/nataliatobiasdev/dorinha.mp3/releases).

- Windows 10 or 11, 64-bit.
- No admin rights and no Python needed: everything comes with the installer.
- The first time you use each model, Dorinha downloads it from the internet (about 75 MB to 3 GB, depending on the model).
- If Windows says "Windows protected your PC", click **More info** → **Run anyway**. The warning shows up because the installer is not code-signed yet.

## How to use

1. **Drag the video or audio file** onto the drop area ("Arraste o vídeo ou áudio aqui"), or click it to choose the file. It accepts MP4, MKV, MOV, AVI, WEBM, MP3, M4A, WAV, FLAC, OGG, AAC, WMA and OPUS. If the file is on Google Drive, download it first.
2. Under **Salvar em** (Save to), choose where transcripts are saved. The default is Documents.
3. Pick a **Modelo** (model):

   | Model | When to use it |
   |---|---|
   | `tiny` | Fastest, least accurate. |
   | `base` | Fast. Good for testing. |
   | `small` | Light and balanced. |
   | `medium` | Balanced. **Recommended.** |
   | `large-v3` | Most accurate and slowest. Uses more memory. Good for hard recordings. |

4. If you want, turn on **Revisar com DeepSeek** (Review with DeepSeek). See [below](#ai-review-with-deepseek-optional).
5. Click **Transcrever** (Transcribe).

![Form ready to transcribe](docs/screens/3-pronto.png)

### Progress in 7 steps

While it works, the screen shows the current step, the total percentage and an estimate of the time left:

1. Audio extraction
2. Quality analysis
3. Noise cleanup
4. Volume adjustment
5. Transcription
6. AI review
7. Final document

Dorinha only cleans up noise and adjusts the volume when the audio needs it. When it doesn't, those steps show as skipped. The review step also shows as skipped when it is turned off. The time estimate is approximate and appears once there is enough data to calculate it.

![Progress in 7 steps](docs/screens/4-progresso.png)

### The demand page

Each transcription becomes a **demand**: its own folder, named with the date and the file name. When the work finishes, the demand page opens with:

- **Quality badge** (only when the review is on):
  - **Aprovada** (approved): the review found no problems.
  - **Com ressalvas** (with caveats): some parts should be checked against the audio.
  - **Confira o áudio** (check the audio): the transcript may be unreliable, so no revised text is produced.
- The main **files**: the Word document, the revised text, the original transcript and the processed audio.
- **Detalhes técnicos** (technical details): the audio diagnosis, samples from the beginning, middle and end, confidence per segment, the AI assessment and the time each step took.
- **Abrir documento** (open document) and **Abrir pasta** (open folder) buttons.

### Sidebar

- **Nova transcrição** (new transcription) goes back to the form.
- **Recentes** (recent) lists the demands in the "Salvar em" folder, newest first.
- **Abrir outra demanda** (open another demand) opens a demand stored in another folder.

## AI review with DeepSeek (optional)

The review is **off by default**. When it is on, Dorinha sends **only the transcript text** (never the audio) to the [DeepSeek](https://www.deepseek.com/) API. DeepSeek normalizes punctuation, flags passages that don't make sense and gives the quality badge. Dorinha asks you to confirm before sending anything.

With the review off, nothing goes online except the model downloads.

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
   1. Turn on **Revisar com DeepSeek**.
   2. Paste the key into **Chave da API** (API key).
   3. Click **Salvar** (Save).

### Where the key is stored

- The key is stored in **Windows Credential Manager**, for your Windows user only. Dorinha fills it in for you next time.
- It is never written to files, logs or the demand folder.
- To delete the key from your computer, click **Remover** (Remove).
- If your key leaks, delete it under [API keys](https://platform.deepseek.com/api_keys) and create a new one.

## Tips and limits

- **Always check against the audio.** The transcript may have errors, omissions or sensitive data. The quality badge is a suggestion, not a guarantee.
- **NVIDIA GPU:** if there is a CUDA-capable card, Dorinha uses the GPU. If the GPU fails, it carries on on the CPU without losing what it already transcribed.
- **"Unable to open file 'model.bin'" right after installing:** close Dorinha, open it again and transcribe again. The downloaded model stays on your computer.
- **Weak or noisy audio:** Dorinha measures loudness and noise and only fixes them when the whole file and the samples agree. It does not fix echo, robotic voice or codec artifacts.
- **Very repetitive text or very low confidence:** Dorinha skips the online review, at no cost, and delivers the raw text with a warning.
- WAV files are uncompressed and can get large. You can delete them afterwards if you don't need them.

## For developers

<details>
<summary>Run from source, tests and build</summary>

The project uses Python 3.11 and PySide6 (Qt Widgets). The UI lives in `dorinha_ui/` (design system in `docs/DESIGN_SYSTEM.md`). Processing lives in `pipeline.py`, `adaptive_audio.py`, `quality_gate.py` and `model_runtime.py`.

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe app.py
```

Tests (no windows open):

```powershell
$env:QT_QPA_PLATFORM='offscreen'; .venv\Scripts\python.exe -m unittest discover -s tests -v
```

Installer: with Inno Setup 6 installed, run `powershell -ExecutionPolicy Bypass -File .\build.ps1`. The output is `installer-output\Dorinha-Instalador.exe`. The build runs the tests, packages `app.py` with PyInstaller, runs `--self-test` and `--ui-test` on the executable and builds the installer. GitHub Actions does the same on every push.

</details>

**Keywords:** Portuguese transcription, offline transcription, speech to text, Whisper GUI for Windows, transcribe lectures, transcribe video to text, audio to Word document, local AI transcription, free transcription software.
