import os
import json
import queue
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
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
        progress(f'Revisando trecho {index} de {len(pieces)} no DeepSeek...')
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
    progress('Preparando áudio localmente...')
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
        progress('Carregando modelo local (na primeira vez ele será baixado)...')
        whisper = WhisperModel(model, device='cpu', compute_type='int8')
        progress('Transcrevendo localmente. Isso pode demorar...')
        segments, _ = whisper.transcribe(str(audio_path), language='pt', beam_size=5, vad_filter=True,
                                        condition_on_previous_text=False)
        # Grava incrementalmente: se a transcrição falhar, os trechos já processados permanecem.
        with raw_path.open('w', encoding='utf-8') as out:
            for segment in segments:
                out.write(segment.text.strip() + '\n')
                out.flush()
                progress(f'Transcrevendo: {int(segment.end // 60)} min {int(segment.end % 60):02d} s')
    text = raw_path.read_text(encoding='utf-8').strip()
    if not text:
        raise ValueError('Nenhuma fala foi reconhecida. Confira o áudio e tente outro modelo.')
    revised = None
    if review:
        revised = normalize(text, key, progress)
        (job / 'texto_normalizado.txt').write_text(revised, encoding='utf-8')
    progress('Criando documento...')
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


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('Dorinha — transcrição de palestras')
        self.geometry('780x650')
        self.minsize(650, 550)
        self.events = queue.Queue()
        self.video = tk.StringVar()
        self.folder = tk.StringVar(value=str(Path.home() / 'Documents'))
        self.key = tk.StringVar()
        self.review = tk.BooleanVar(value=True)
        self.model = tk.StringVar(value='medium')
        box = ttk.Frame(self, padding=20)
        box.pack(fill='both', expand=True)
        box.columnconfigure(0, weight=1)
        box.rowconfigure(11, weight=1)
        ttk.Label(box, text='Vídeo ou áudio (baixe o arquivo do Google Drive primeiro)').grid(row=0, column=0, sticky='w')
        ttk.Entry(box, textvariable=self.video).grid(row=1, column=0, sticky='ew', pady=(3, 12))
        ttk.Button(box, text='Escolher...', command=self.choose_video).grid(row=1, column=1, padx=(8, 0), pady=(3, 12))
        ttk.Label(box, text='Pasta para salvar os resultados').grid(row=2, column=0, sticky='w')
        ttk.Entry(box, textvariable=self.folder).grid(row=3, column=0, sticky='ew', pady=(3, 12))
        ttk.Button(box, text='Escolher...', command=self.choose_folder).grid(row=3, column=1, padx=(8, 0), pady=(3, 12))
        ttk.Checkbutton(box, text='Revisar transcrição com IA (DeepSeek)', variable=self.review,
                        command=self.update_review_controls).grid(row=4, column=0, sticky='w', pady=(0, 6))
        ttk.Label(box, text='Chave da API DeepSeek (salva no Windows)').grid(row=5, column=0, sticky='w')
        self.key_entry = ttk.Entry(box, textvariable=self.key, show='•')
        self.key_entry.grid(row=6, column=0, sticky='ew', pady=(3, 12))
        key_actions = ttk.Frame(box)
        key_actions.grid(row=6, column=1, padx=(8, 0), pady=(3, 12))
        ttk.Button(key_actions, text='Salvar', command=self.save_key).pack(side='left')
        ttk.Button(key_actions, text='Remover', command=self.delete_key).pack(side='left', padx=(4, 0))
        ttk.Label(box, text='Modelo local:').grid(row=7, column=0, sticky='w')
        ttk.Combobox(box, textvariable=self.model, values=('small', 'medium', 'large-v3'), state='readonly', width=12).grid(row=7, column=0)
        self.button = ttk.Button(box, text='Transcrever e revisar', command=self.start)
        self.button.grid(row=8, column=0, sticky='w', pady=15)
        self.status = ttk.Label(box, text='Pronto.', wraplength=630)
        self.status.grid(row=9, column=0, columnspan=2, sticky='w')
        ttk.Label(box, text='Arquivos da demanda selecionada').grid(row=10, column=0, sticky='w', pady=(15, 4))
        self.tree = ttk.Treeview(box, show='tree', selectmode='browse', height=6)
        self.tree.grid(row=11, column=0, columnspan=2, sticky='nsew')
        self.tree.bind('<Double-1>', self.open_selected)
        actions = ttk.Frame(box)
        actions.grid(row=12, column=0, columnspan=2, sticky='w', pady=(8, 0))
        ttk.Button(actions, text='Abrir demanda existente...', command=self.choose_job).pack(side='left')
        ttk.Button(actions, text='Abrir arquivo selecionado', command=self.open_selected).pack(side='left', padx=8)
        self.current_job = None
        self.tree_paths = {}
        try:
            self.key.set(credentials.load_key())
        except (OSError, ValueError) as exc:
            messagebox.showerror('Credenciais do Windows', f'Não foi possível carregar a chave salva: {exc}')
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
                    self.status.config(text=value)
                elif kind == 'job':
                    self.show_job(value)
                else:
                    self.button.config(state='normal')
                    if self.current_job:
                        self.show_job(self.current_job)
                    if kind == 'done':
                        self.show_job(value)
                        self.status.config(text='Concluído: ' + value)
                        messagebox.showinfo('Concluído', 'Arquivos salvos em:\n' + value)
                    else:
                        self.status.config(text='Ocorreu um erro. Verifique a pasta de saída para recuperar a transcrição parcial.')
                        messagebox.showerror('Erro', value)
        except queue.Empty:
            pass
        self.after(200, self.poll)


if __name__ == '__main__':
    App().mainloop()

