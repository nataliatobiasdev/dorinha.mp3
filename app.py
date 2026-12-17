import os
import json
import queue
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import wave
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

# O executável empacotado precisa testar suas próprias dependências, sem abrir
# diálogos que possam mascarar erros durante a compilação automatizada.
if len(sys.argv) == 3 and sys.argv[1] == '--self-test':
    import traceback
    try:
        import numpy as np
        import imageio_ffmpeg as ffmpeg
        import requests as _requests
        import docx as _docx
        from faster_whisper import WhisperModel as _WhisperModel
        assert np.array([1, 2]).sum() == 3
        result = subprocess.run([ffmpeg.get_ffmpeg_exe(), '-version'], capture_output=True,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), timeout=30)
        if result.returncode:
            raise RuntimeError('FFmpeg não iniciou corretamente')
        Path(sys.argv[2]).write_text('OK', encoding='utf-8')
    except Exception:
        Path(sys.argv[2]).write_text(traceback.format_exc(), encoding='utf-8')
        sys.exit(1)
    sys.exit(0)

import imageio_ffmpeg
import requests
import credentials
from docx import Document
from faster_whisper import WhisperModel


PROMPT = ("Você revisa transcrições de palestras em português. Corrija gramática, pontuação, "
          "coesão, siglas e nomes próprios somente quando houver evidência no texto. Preserve "
          "todo o conteúdo e significado, sem resumir nem inventar informações. Mantenha "
          "incertezas e trechos incompreensíveis. Retorne apenas o texto revisado.")


def chunks(text, limit=5000):
    """Divide sem perder caracteres, inclusive em transcrições sem pontuação."""
    while len(text) > limit:
        cut = text.rfind(' ', 0, limit + 1)
        if cut < limit // 2:
            cut = limit
        yield text[:cut]
        text = text[cut:]
    if text:
        yield text


def normalize(text, key, progress):
    pieces = list(chunks(text))
    output = []
    for index, piece in enumerate(pieces, 1):
        progress({'stage': 'review', 'action': f'Revisando trecho {index} de {len(pieces)} com DeepSeek.', 'fraction': (index - 1) / len(pieces), 'detail': f'{index - 1} de {len(pieces)} trechos concluídos · tempo restante indisponível'})
        response = requests.post('https://api.deepseek.com/chat/completions',
            headers={'Authorization': f'Bearer {key}'},
            json={'model': 'deepseek-chat', 'temperature': 0.2, 'max_tokens': 8192,
                  'messages': [{'role': 'system', 'content': PROMPT},
                               {'role': 'user', 'content': piece}]}, timeout=(15, 300))
        response.raise_for_status()
        choice = response.json()['choices'][0]
        if choice.get('finish_reason') != 'stop' or not choice['message'].get('content', '').strip():
            raise ValueError('A revisão retornou incompleta ou vazia. A transcrição original foi preservada.')
        output.append(choice['message']['content'].strip())
        progress({'stage': 'review', 'action': 'Revisão em andamento.', 'fraction': index / len(pieces), 'detail': f'{index} de {len(pieces)} trechos concluídos · tempo restante indisponível'})
    return '\n\n'.join(output)


def run_job(video, folder, key, model, progress, job_created=None, review=True):
    destination = Path(folder)
    # Cada execução recebe sua própria pasta para não sobrescrever resultados anteriores.
    job = Path(tempfile.mkdtemp(prefix=Path(video).stem + '_', dir=destination))
    (job / 'demanda.json').write_text(json.dumps({'video_original': str(Path(video).resolve()), 'revisao_ia': review},
                                                   ensure_ascii=False, indent=2), encoding='utf-8')
    if job_created:
        job_created(job)
    raw_path = job / 'transcricao_original.txt'
    progress({'stage': 'prepare', 'action': 'Extraindo e melhorando o áudio.', 'fraction': None, 'detail': 'Tempo restante ainda indisponível.'})
    # O áudio faz parte da demanda e permanece disponível para auditoria.
    with tempfile.TemporaryDirectory(prefix='dorinha_audio_', dir=job) as temp:
        wav = str(Path(temp) / 'audio.wav')
        command = [imageio_ffmpeg.get_ffmpeg_exe(), '-nostdin', '-y', '-i', video,
                   '-vn', '-af', 'highpass=f=80,lowpass=f=7500,afftdn=nf=-25,loudnorm',
                   '-ac', '1', '-ar', '16000', '-c:a', 'pcm_s16le', wav]
        result = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if result.returncode:
            raise RuntimeError('Não foi possível extrair o áudio. Verifique se o arquivo contém áudio válido.')
        audio_path = job / 'audio_melhorado.wav'
        os.replace(wav, audio_path)
        progress({'stage': 'model', 'action': 'Carregando o modelo local. No primeiro uso, ele será baixado.', 'fraction': None, 'detail': 'Tempo restante ainda indisponível.'})
        whisper = WhisperModel(model, device='cpu', compute_type='int8')
        with wave.open(str(audio_path), 'rb') as source_audio:
            duration = source_audio.getnframes() / source_audio.getframerate()
        transcribe_start = time.monotonic()
        progress({'stage': 'transcribe', 'action': 'Transcrevendo no computador.', 'fraction': 0, 'detail': 'Estimando o tempo da transcrição…'})
        segments, _ = whisper.transcribe(str(audio_path), language='pt', beam_size=5, vad_filter=True,
                                        condition_on_previous_text=False)
        # Grava incrementalmente: se a transcrição falhar, os trechos já processados permanecem.
        with raw_path.open('w', encoding='utf-8') as out:
            for segment in segments:
                out.write(segment.text.strip() + '\n')
                out.flush()
                fraction = min(max(segment.end / duration, 0), 1) if duration else None
                detail = f'{format_time(segment.end)} de {format_time(duration)} de áudio'
                elapsed = time.monotonic() - transcribe_start
                if fraction and fraction >= 0.05 and elapsed >= 10:
                    remaining = elapsed * (1 - fraction) / fraction
                    detail += f' · cerca de {format_remaining(remaining)} para terminar esta etapa'
                else:
                    detail += ' · calculando tempo restante'
                progress({'stage': 'transcribe', 'action': 'Transcrevendo no computador.', 'fraction': fraction, 'detail': detail})
    text = raw_path.read_text(encoding='utf-8').strip()
    if not text:
        raise ValueError('Nenhuma fala foi reconhecida. Confira o áudio e tente outro modelo.')
    revised = None
    if review:
        revised = normalize(text, key, progress)
        (job / 'texto_normalizado.txt').write_text(revised, encoding='utf-8')
    progress({'stage': 'save', 'action': 'Salvando os arquivos da demanda.', 'fraction': None, 'detail': 'Preparando o documento.'})
    doc = Document()
    doc.add_heading('Transcrição da palestra', 0)
    doc.add_paragraph('Arquivo: ' + Path(video).name)
    doc.add_heading('Transcrição original', level=1)
    for paragraph in text.splitlines():
        doc.add_paragraph(paragraph)
    if revised is not None:
        doc.add_page_break()
        doc.add_heading('Texto normalizado', level=1)
        for paragraph in revised.split('\n'):
            if paragraph.strip():
                doc.add_paragraph(paragraph)
    doc.save(job / ('transcricao_e_texto_normalizado.docx' if review else 'transcricao.docx'))
    return job


def format_time(seconds):
    seconds = max(0, int(seconds))
    h, remainder = divmod(seconds, 3600)
    m, s = divmod(remainder, 60)
    return f'{h}:{m:02d}:{s:02d}' if h else f'{m}:{s:02d}'


def format_remaining(seconds):
    return f'{max(1, round(seconds / 60))} min' if seconds >= 60 else 'menos de 1 min'


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('Dorinha')
        self.geometry('1080x760')
        self.minsize(850, 680)
        self.configure(bg='#f6effb')
        self.events = queue.Queue()
        self.video = tk.StringVar()
        self.folder = tk.StringVar(value=str(Path.home() / 'Documents'))
        self.key = tk.StringVar()
        self.review = tk.BooleanVar(value=False)
        self.model = tk.StringVar(value='medium')
        self.busy = False
        self.current_stage = None
        style = ttk.Style(self)
        style.theme_use('clam')
        style.configure('TFrame', background='#fbf8fd')
        style.configure('TLabel', background='#fbf8fd', foreground='#2d2544', font=('Nunito', 10))
        style.configure('Title.TLabel', font=('Fredoka', 20, 'bold'))
        style.configure('Heading.TLabel', font=('Fredoka', 15, 'bold'))
        style.configure('Hint.TLabel', foreground='#706580', font=('Nunito', 9))
        style.configure('TButton', background='#f2eafd', foreground='#2d2544', borderwidth=0, padding=(12, 8), font=('Fredoka', 10, 'bold'))
        style.map('TButton', background=[('active', '#e9ddfa'), ('disabled', '#eeeaf2')])
        style.configure('Primary.TButton', background='#6b46d9', foreground='#ffffff', padding=(20, 10))
        style.map('Primary.TButton', background=[('active', '#2a6fc4'), ('disabled', '#c8bed9')], foreground=[('disabled', '#6e6680')])
        style.configure('TCheckbutton', background='#f1e8fc', foreground='#2d2544', font=('Nunito', 10, 'bold'))
        style.map('TCheckbutton', background=[('active', '#f1e8fc')])
        style.configure('Treeview', background='#ffffff', fieldbackground='#ffffff', foreground='#2d2544', rowheight=30, font=('Nunito', 10), borderwidth=0)
        style.map('Treeview', background=[('selected', '#e8ddfa')], foreground=[('selected', '#2d2544')])
        style.configure('Miau.Horizontal.TProgressbar', troughcolor='#e8e0f7', background='#6b46d9', borderwidth=0, thickness=10)
        shell = tk.Frame(self, bg='#f6effb', padx=18, pady=12)
        shell.pack(fill='both', expand=True)
        tk.Label(shell, text='◕  Dorinha', bg='#f6effb', fg='#2d2544', font=('Fredoka', 14, 'bold')).pack(anchor='w', pady=(0, 10))
        content = tk.Frame(shell, bg='#f6effb')
        content.pack(fill='both', expand=True)
        content.columnconfigure(0, weight=3, uniform='columns')
        content.columnconfigure(1, weight=2, uniform='columns')
        content.rowconfigure(0, weight=1)
        box = ttk.Frame(content, padding=20)
        box.grid(row=0, column=0, sticky='nsew', padx=(0, 8))
        box.columnconfigure(0, weight=1)
        ttk.Label(box, text='Nova transcrição', style='Title.TLabel').grid(row=0, column=0, columnspan=2, sticky='w', pady=(0, 15))
        ttk.Label(box, text='Arquivo').grid(row=1, column=0, sticky='w')
        ttk.Entry(box, textvariable=self.video).grid(row=2, column=0, sticky='ew', pady=5, ipady=5)
        ttk.Button(box, text='Procurar', command=self.choose_video).grid(row=2, column=1, padx=(6, 0))
        ttk.Label(box, text='Vídeo ou áudio no PC. Do Drive, baixe antes.', style='Hint.TLabel').grid(row=3, column=0, columnspan=2, sticky='w', pady=(0, 10))
        ttk.Label(box, text='Salvar em').grid(row=4, column=0, sticky='w')
        ttk.Entry(box, textvariable=self.folder).grid(row=5, column=0, sticky='ew', pady=5, ipady=5)
        ttk.Button(box, text='Procurar', command=self.choose_folder).grid(row=5, column=1, padx=(6, 0))
        ttk.Label(box, text='Modelo').grid(row=6, column=0, sticky='w', pady=(8, 0))
        ttk.Combobox(box, textvariable=self.model, values=('tiny', 'base', 'small', 'medium', 'large-v3'), state='readonly', width=14).grid(row=7, column=0, sticky='w', pady=5)
        ttk.Label(box, text='Modelos maiores podem ser mais precisos e mais lentos.', style='Hint.TLabel').grid(row=8, column=0, columnspan=2, sticky='w')
        review_box = ttk.Frame(box, padding=12, style='Review.TFrame')
        style.configure('Review.TFrame', background='#f1e8fc')
        style.configure('Review.TLabel', background='#f1e8fc', foreground='#2d2544', font=('Nunito', 9))
        review_box.grid(row=9, column=0, columnspan=2, sticky='ew', pady=(14, 8))
        review_box.columnconfigure(0, weight=1)
        ttk.Checkbutton(review_box, text='Revisar com DeepSeek', variable=self.review, command=self.update_review_controls).grid(row=0, column=0, columnspan=3, sticky='w')
        ttk.Label(review_box, text='Opcional. Envia somente o texto para revisão.', style='Review.TLabel').grid(row=1, column=0, columnspan=3, sticky='w', pady=(2, 8))
        ttk.Label(review_box, text='Chave da API · salva no Windows', style='Review.TLabel').grid(row=2, column=0, columnspan=3, sticky='w')
        self.key_entry = ttk.Entry(review_box, textvariable=self.key, show='•')
        self.key_entry.grid(row=3, column=0, sticky='ew', pady=(4, 0), ipady=4)
        ttk.Button(review_box, text='Salvar', command=self.save_key).grid(row=3, column=1, padx=4)
        ttk.Button(review_box, text='Remover', command=self.delete_key).grid(row=3, column=2)
        self.button = ttk.Button(box, text='Transcrever', command=self.start, style='Primary.TButton')
        self.button.grid(row=10, column=0, columnspan=2, sticky='e', pady=(15, 0))
        files_box = ttk.Frame(content, padding=20)
        files_box.grid(row=0, column=1, sticky='nsew', padx=(8, 0))
        files_box.columnconfigure(0, weight=1)
        files_box.rowconfigure(2, weight=1)
        ttk.Label(files_box, text='Arquivos', style='Heading.TLabel').grid(row=0, column=0, sticky='w')
        ttk.Button(files_box, text='Abrir demanda', command=self.choose_job).grid(row=0, column=1, sticky='e')
        self.files_hint = ttk.Label(files_box, text='Nenhuma demanda aberta. Transcreva ou abra uma demanda.', style='Hint.TLabel', wraplength=300)
        self.files_hint.grid(row=1, column=0, columnspan=2, sticky='w', pady=(4, 10))
        self.tree = ttk.Treeview(files_box, show='tree', selectmode='browse', height=6)
        self.tree.grid(row=2, column=0, columnspan=2, sticky='nsew')
        self.tree.bind('<Double-1>', self.open_selected)
        ttk.Button(files_box, text='Abrir', command=self.open_selected).grid(row=3, column=1, sticky='e', pady=(10, 0))
        player = tk.Frame(shell, bg='#ffffff', padx=18, pady=10, highlightbackground='#e4d9f6', highlightthickness=1)
        player.pack(fill='x', pady=(12, 0))
        player.columnconfigure(0, weight=1)
        self.status = tk.Label(player, text='Pronto para transcrever.', bg='#ffffff', fg='#2d2544', font=('Fredoka', 11, 'bold'), anchor='w')
        self.status.grid(row=0, column=0, sticky='ew')
        self.stage_label = tk.Label(player, text='Preparar  ·  Transcrever  ·  Revisão opcional  ·  Salvar', bg='#ffffff', fg='#706580', font=('Nunito', 9), anchor='e')
        self.stage_label.grid(row=0, column=1, sticky='e')
        self.bar = ttk.Progressbar(player, style='Miau.Horizontal.TProgressbar', maximum=100, mode='determinate')
        self.bar.grid(row=1, column=0, columnspan=2, sticky='ew', pady=(8, 5))
        self.progress_detail = tk.Label(player, text='Escolha um arquivo para começar.', bg='#ffffff', fg='#706580', font=('Nunito', 9), anchor='w')
        self.progress_detail.grid(row=2, column=0, columnspan=2, sticky='ew')
        self.current_job = None
        self.tree_paths = {}
        try:
            self.key.set(credentials.load_key())
        except (OSError, ValueError) as exc:
            messagebox.showerror('Credenciais do Windows', f'Não foi possível carregar a chave salva: {exc}')
        self.update_review_controls()
        self.after(200, self.poll)

    def save_key(self):
        key = self.key.get().strip()
        if not key:
            messagebox.showerror('Chave necessária', 'Informe a chave antes de salvá-la.')
            return False
        try:
            credentials.save_key(key)
        except (OSError, ValueError) as exc:
            messagebox.showerror('Credenciais do Windows', f'Não foi possível salvar a chave: {exc}')
            return False
        messagebox.showinfo('Chave salva', 'A chave foi salva no Gerenciador de Credenciais do Windows.')
        return True

    def delete_key(self):
        try:
            credentials.delete_key()
        except OSError as exc:
            messagebox.showerror('Credenciais do Windows', f'Não foi possível remover a chave: {exc}')
            return
        self.key.set('')
        messagebox.showinfo('Chave removida', 'A chave salva foi removida deste usuário do Windows.')

    def update_review_controls(self):
        enabled = self.review.get()
        self.key_entry.config(state='normal' if enabled else 'disabled')
        self.button.config(text='Transcrever e revisar' if enabled else 'Transcrever')

    def update_progress(self, event):
        stage = event['stage']
        self.current_stage = stage
        labels = {'prepare': 'Preparar áudio', 'model': 'Carregar modelo', 'transcribe': 'Transcrever',
                  'review': 'Revisar com DeepSeek', 'save': 'Salvar arquivos'}
        name = labels.get(stage, stage)
        self.status.config(text=f'{name} · {event["action"]}', fg='#2d2544')
        stages = ['prepare', 'transcribe', 'review', 'save']
        active = 'transcribe' if stage == 'model' else stage
        active_index = stages.index(active)
        titles = ['Preparar', 'Transcrever', 'Revisar', 'Salvar']
        parts = []
        for index, title in enumerate(titles):
            if index == 2 and not self.active_review:
                parts.append('Revisão pulada')
            elif index < active_index:
                parts.append(title + ' ✓')
            elif index == active_index:
                parts.append(title + ' agora')
            else:
                parts.append(title)
        self.stage_label.config(text='  ·  '.join(parts))
        fraction = event.get('fraction')
        if fraction is None:
            if str(self.bar.cget('mode')) != 'indeterminate':
                self.bar.stop()
                self.bar.config(mode='indeterminate')
                self.bar.start(14)
            detail = event['detail']
        else:
            self.bar.stop()
            self.bar.config(mode='determinate', value=max(0, min(100, fraction * 100)))
            detail = f'{fraction * 100:.0f}% desta etapa · {event["detail"]}'
        self.progress_detail.config(text=detail)

    def choose_video(self):
        name = filedialog.askopenfilename(title='Selecione o vídeo ou áudio')
        if name:
            self.video.set(name)

    def choose_folder(self):
        name = filedialog.askdirectory()
        if name:
            self.folder.set(name)

    def choose_job(self):
        name = filedialog.askdirectory(title='Selecione a pasta da demanda')
        if name:
            path = Path(name)
            known = ('audio_melhorado.wav', 'transcricao_original.txt', 'texto_normalizado.txt', 'transcricao_e_texto_normalizado.docx', 'transcricao.docx')
            if not any((path / item).is_file() for item in known):
                messagebox.showerror('Pasta inválida', 'Selecione uma pasta de demanda criada pelo Dorinha.')
                return
            self.show_job(path)

    def show_job(self, path):
        self.current_job = Path(path)
        self.tree.delete(*self.tree.get_children())
        self.tree_paths = {}
        title = self.current_job.name
        review = True
        try:
            metadata = json.loads((self.current_job / 'demanda.json').read_text(encoding='utf-8'))
            title = f"Vídeo: {Path(metadata['video_original']).name} — {title}"
            review = metadata.get('revisao_ia', True)
        except (OSError, ValueError, KeyError, TypeError):
            pass
        root = self.tree.insert('', 'end', text=title, open=True)
        self.files_hint.config(text=title)
        self.tree_paths[root] = self.current_job
        files = [('audio_melhorado.wav', 'Áudio melhorado'), ('transcricao_original.txt', 'Transcrição original')]
        if review:
            files.extend([('texto_normalizado.txt', 'Texto normalizado'),
                          ('transcricao_e_texto_normalizado.docx', 'Documento reunido')])
        else:
            files.append(('transcricao.docx', 'Documento da transcrição'))
        for name, label in files:
            target = self.current_job / name
            suffix = '' if target.is_file() else ' — ainda não gerado'
            item = self.tree.insert(root, 'end', text=f'{label}: {name}{suffix}')
            if target.is_file():
                self.tree_paths[item] = target

    def open_selected(self, event=None):
        selected = self.tree.selection()
        target = self.tree_paths.get(selected[0]) if selected else None
        if target is None:
            messagebox.showinfo('Selecione um arquivo', 'Selecione um arquivo existente na árvore da demanda.')
            return
        try:
            os.startfile(str(target))
        except OSError as exc:
            messagebox.showerror('Não foi possível abrir', str(exc))

    def start(self):
        video, folder, key, model = self.video.get().strip(), self.folder.get().strip(), self.key.get().strip(), self.model.get()
        review = self.review.get()
        if not Path(video).is_file() or not Path(folder).is_dir():
            messagebox.showerror('Dados incompletos', 'Selecione um arquivo e uma pasta válidos.')
            return
        if review and not key:
            messagebox.showerror('Chave necessária', 'Informe a chave da API DeepSeek ou desative a revisão por IA.')
            return
        if review and not messagebox.askyesno('Envio à API', 'O áudio será processado localmente. A transcrição em texto será enviada ao DeepSeek para revisão. Continuar?'):
            return
        if review:
            try:
                credentials.save_key(key)
            except (OSError, ValueError) as exc:
                messagebox.showerror('Credenciais do Windows', f'Não foi possível salvar a chave: {exc}')
                return
        self.button.config(state='disabled')
        self.busy = True
        self.active_review = review
        self.update_progress({'stage': 'prepare', 'action': 'Iniciando a demanda.', 'fraction': None,
                              'detail': 'Tempo restante ainda indisponível.'})
        def work():
            try:
                result = run_job(video, folder, key, model,
                                 lambda s: self.events.put(('status', s)),
                                 lambda path: self.events.put(('job', str(path))), review=review)
                self.events.put(('done', str(result)))
            except Exception as exc:
                self.events.put(('error', str(exc)))
        threading.Thread(target=work, daemon=True).start()

    def poll(self):
        try:
            while True:
                kind, value = self.events.get_nowait()
                if kind == 'status':
                    self.update_progress(value)
                elif kind == 'job':
                    self.show_job(value)
                else:
                    self.busy = False
                    self.button.config(state='normal')
                    self.bar.stop()
                    self.bar.config(mode='determinate')
                    if self.current_job:
                        self.show_job(self.current_job)
                    if kind == 'done':
                        self.show_job(value)
                        self.bar.config(value=100)
                        self.stage_label.config(text='Preparar ✓  ·  Transcrever ✓  ·  ' + ('Revisar ✓' if self.active_review else 'Revisão pulada') + '  ·  Salvar ✓')
                        self.status.config(text='Transcrição concluída.', fg='#2d2544')
                        self.progress_detail.config(text='Arquivos salvos em: ' + value)
                        messagebox.showinfo('Concluído', 'Arquivos salvos em:\n' + value)
                    else:
                        names = {'prepare': 'Preparação do áudio', 'model': 'Carregamento do modelo', 'transcribe': 'Transcrição', 'review': 'Revisão com DeepSeek', 'save': 'Salvamento'}
                        failed = names.get(self.current_stage, 'Processo')
                        self.status.config(text=f'{failed} falhou.', fg='#c9306b')
                        self.progress_detail.config(text='Confira a pasta da demanda para recuperar os arquivos já salvos.')
                        self.stage_label.config(text=f'Falhou: {failed}')
                        messagebox.showerror('Erro', value)
        except queue.Empty:
            pass
        self.after(200, self.poll)


if __name__ == '__main__':
    App().mainloop()

