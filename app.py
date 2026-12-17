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
        import noisereduce as _noisereduce
        from faster_whisper import WhisperModel as _WhisperModel
        assert np.array([1, 2]).sum() == 3
        assert len(_noisereduce.reduce_noise(y=np.zeros(16000, dtype=np.float32), sr=16000, stationary=False)) == 16000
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


from pipeline import run_job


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
        self.stage_label = tk.Label(player, text='7 etapas · revisão opcional', bg='#ffffff', fg='#706580', font=('Nunito', 9), anchor='e')
        self.stage_label.grid(row=0, column=1, sticky='e')
        self.bar = ttk.Progressbar(player, style='Miau.Horizontal.TProgressbar', maximum=100, mode='determinate')
        self.bar.grid(row=1, column=0, columnspan=2, sticky='ew', pady=(8, 5))
        self.progress_detail = tk.Label(player, text='Escolha um arquivo para começar.', bg='#ffffff', fg='#706580', font=('Nunito', 9), anchor='w')
        self.progress_detail.grid(row=2, column=0, sticky='ew')
        self.progress_clock = tk.Label(player, text='', bg='#ffffff', fg='#706580', font=('Nunito', 9), anchor='e')
        self.progress_clock.grid(row=2, column=1, sticky='e')
        self.latest_progress = None
        self.job_started_at = None
        self.event_received_at = None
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
        self.current_stage = event['stage']
        self.latest_progress = event
        self.event_received_at = time.monotonic()
        failed = event['status'] == 'falhou'
        self.status.config(text=event['detail_message'], fg='#c9306b' if failed else '#2d2544')
        self.stage_label.config(text=f"Etapa {event['step_index']} de {event['total_steps']} · {event['stage_label']}" + (' · Falhou' if failed else ''))
        self.bar.config(mode='determinate', value=event['percent'])
        self.progress_detail.config(text=f"{event['percent']:.0f}% do processo" + (' · etapa pulada' if event['status'] == 'pulado' else ''))
        self.refresh_clock()

    @staticmethod
    def friendly_duration(seconds):
        seconds = max(0, int(seconds))
        hours, remainder = divmod(seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        if hours:
            return f'{hours} h {minutes} min'
        if minutes:
            return f'{minutes} min {seconds:02d} s'
        return f'{seconds} s'

    def refresh_clock(self):
        if self.job_started_at is None or self.latest_progress is None:
            return
        elapsed = time.monotonic() - self.job_started_at
        info = f'Decorrido: {self.friendly_duration(elapsed)}'
        estimate = self.latest_progress.get('eta_seconds')
        age = time.monotonic() - self.event_received_at
        if self.busy and estimate is not None and age < 30:
            remaining = max(0, estimate - age)
            info += ' · ' + ('Quase pronto…' if remaining < 10 else f'Estimativa: ~{self.friendly_duration(remaining)} restantes')
        elif self.busy:
            info += ' · Calculando tempo restante…'
        self.progress_clock.config(text=info)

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
            known = ('audio_original.wav', 'audio_melhorado.wav', 'transcricao_original.txt', 'texto_normalizado.txt', 'transcricao_e_texto_normalizado.docx', 'transcricao.docx')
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
        files = [('audio_original.wav', 'Áudio extraído'), ('audio_melhorado.wav', 'Áudio tratado'),
                 ('amostras', 'Amostras: início, meio e fim'),
                 ('diagnostico_audio.json', 'Diagnóstico do áudio'), ('transcricao_original.txt', 'Transcrição original'),
                 ('segmentos.jsonl', 'Confiança por segmento'), ('confianca_transcricao.json', 'Indicadores da transcrição'),
                 ('transcricao.docx', 'Documento da transcrição')]
        if review:
            files.extend([('avaliacao_qualidade.json', 'Avaliação da IA'), ('texto_normalizado.txt', 'Texto normalizado'),
                          ('transcricao_e_avaliacao.docx', 'Documento com avaliação')])
            # Demandas criadas por versões anteriores continuam acessíveis.
            if (self.current_job / 'transcricao_e_texto_normalizado.docx').is_file():
                files.append(('transcricao_e_texto_normalizado.docx', 'Documento reunido anterior'))
        for name, label in files:
            target = self.current_job / name
            suffix = '' if target.exists() else ' — ainda não gerado'
            item = self.tree.insert(root, 'end', text=f'{label}: {name}{suffix}')
            if target.exists():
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
        self.job_started_at = time.monotonic()
        self.latest_progress = None
        self.bar.config(value=0)
        self.status.config(text='Preparando a demanda.', fg='#2d2544')
        self.stage_label.config(text='Etapa 1 de 7 · Extração do áudio')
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
                        skipped = [name for name, label in (('cleanup', 'limpeza'), ('volume', 'volume'), ('review', 'revisão')) if self.latest_progress and self.latest_progress['step_statuses'].get(name) == 'pulado']
                        self.stage_label.config(text='Etapa 7 de 7 · Finalizado' + (' · puladas: ' + ', '.join(skipped) if skipped else ''))
                        assessment_file = Path(value) / 'avaliacao_qualidade.json'
                        assessment = json.loads(assessment_file.read_text(encoding='utf-8')) if assessment_file.is_file() else None
                        if assessment and assessment['status'] == 'REPROVADA':
                            self.status.config(text='Concluído com aviso: confira os trechos no áudio.', fg='#c9306b')
                        elif assessment and assessment['status'] == 'APROVADA_COM_RESSALVAS':
                            self.status.config(text='Transcrição concluída com ressalvas. Confira o documento.', fg='#c9306b')
                        else:
                            self.status.config(text='Transcrição concluída.', fg='#2d2544')
                        self.progress_detail.config(text='Arquivos salvos em: ' + value)
                        self.refresh_clock()
                        messagebox.showinfo('Concluído', 'Arquivos salvos em:\n' + value)
                    else:
                        failed = self.latest_progress['stage_label'] if self.latest_progress else 'Processo'
                        step = self.latest_progress['step_index'] if self.latest_progress else 1
                        self.status.config(text=f'Não foi possível concluir: {failed}.', fg='#c9306b')
                        self.progress_detail.config(text='Confira a pasta da demanda para recuperar os arquivos já salvos.')
                        self.stage_label.config(text=f'Etapa {step} de 7 · {failed} · Falhou')
                        self.refresh_clock()
                        messagebox.showerror('Erro', value)
        except queue.Empty:
            pass
        if self.busy:
            self.refresh_clock()
        self.after(200, self.poll)


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--ui-test':
        import traceback
        try:
            window = App()
            window.busy = True
            window.job_started_at = time.monotonic()
            window.update_progress({'stage': 'transcribe', 'step_index': 5, 'total_steps': 7,
                'stage_label': 'Transcrição', 'detail_message': 'Transformando a fala em texto.',
                'percent': 63, 'eta_seconds': 85, 'elapsed_seconds': 72, 'status': 'em_andamento', 'step_statuses': {}})
            window.update()
            assert 'Etapa 5 de 7' in window.stage_label.cget('text')
            assert float(window.bar.cget('value')) == 63
            assert 'Estimativa:' in window.progress_clock.cget('text')
            window.destroy()
            Path(sys.argv[2]).write_text('OK', encoding='utf-8')
        except Exception:
            Path(sys.argv[2]).write_text(traceback.format_exc(), encoding='utf-8')
            sys.exit(1)
    else:
        App().mainloop()

