"""Render both guides' screenshots with real Qt widgets and synthetic demand data."""
from pathlib import Path
import json
import os
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tests')]
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from test_dashboard import APP, finished_demand
from PySide6.QtCore import QTimer
from dorinha_ui import MainWindow, __version__
from dorinha_ui.demand import load
from dorinha_ui.widgets.confirmation import Confirmation
from progress_tracker import STEPS


def snap(name, widget):
    for _ in range(5):
        APP.processEvents()
    target = ROOT / 'docs' / 'screens' / f'{name}.png'
    if not widget.grab().save(str(target)):
        raise RuntimeError(target)
    print(target.name, widget.size())


def render(base):
    video = base / 'Oficina de fotografia.mp4'
    with video.open('wb') as f:
        f.truncate(96725363)
    win = MainWindow(STEPS, str(base))
    win.sidebar.set_version(__version__)
    win.resize(1180, 768)
    win.show()
    win.out_picker.edit.blockSignals(True)
    win.out_picker.setPath(r'C:\Users\Public\Documents')
    win.drop.setFocus()
    snap('1-nova-vazia', win)
    win.drop.setPath(str(video))
    win.cta.setFocus()
    snap('3-pronto', win)
    win.review.setChecked(True)
    win.begin(win.job())
    win.apply_event(dict(stage='transcribe', step_index=5, total_steps=7, stage_label='Transcrição',
                         status='em_andamento', percent=62,
                         detail_message='Transformando a fala em texto. 2:34 de 4:00 de áudio.',
                         step_statuses=dict(extract='concluido', analyze='concluido', cleanup='concluido',
                                            volume='pulado', transcribe='em_andamento')))
    win.progress._started -= 137
    win.progress._tick()
    win.progress.playground.dorinha.stop()
    win.progress.playground.dorinha._t = 4.2
    snap('4-progresso', win)

    def capture_dialog():
        box = APP.activeModalWidget()
        assert isinstance(box, Confirmation)
        snap('2-confirmacao', box)
        box.reject()

    QTimer.singleShot(100, capture_dialog)
    win._confirm_cancel()

    folder = base / '2026-12-17_1430_Oficina de fotografia_a3f2'
    finished_demand(base).rename(folder)
    manifest = dict(video_original=video.name, revisao_ia=True, criado_em='2026-12-17T14:30:00')
    (folder / 'demanda.json').write_text(json.dumps(manifest), encoding='utf-8')
    for name, size in [('transcricao.docx', 39532), ('transcricao_com_tempos.txt', 2927),
                       ('texto_normalizado.txt', 2465), ('audio_melhorado.wav', 7680044)]:
        with (folder / name).open('wb') as f:
            f.truncate(size)
    (folder / 'transcricao.txt').write_text('Luz e sombra. ' * 150, encoding='utf-8')
    win.resize(1180, 814)
    win._end()
    win._recent_id += 1  # Ignore the background scan in this fixed example.

    def result(filename, status, **extra):
        data = dict(status=status, provedor='gemini', **extra)
        (folder / 'avaliacao_qualidade.json').write_text(json.dumps(data), encoding='utf-8')
        win.sidebar.set_recent([load(folder)])
        win.open_demand(str(folder), finished_now=True)
        snap(filename, win)

    result('5-demanda-ressalvas', 'APROVADA_COM_RESSALVAS', score_coesao=7.5,
           alerta_documento='Confira o trecho entre 03:00 e 04:00. A voz ficou mais baixa no fim da aula.')
    result('6-demanda-reprovada', 'REPROVADA',
           alerta_documento='A fala está pouco nítida em vários trechos. Confira o áudio antes de usar o texto.')
    result('8-revisao-incompleta', 'REPROVADA', blocos_incompletos=[1],
           alerta_documento='Revisão incompleta no trecho 1. Mantive o texto original para conferência.')
    result('9-revisao-indisponivel', 'REVISAO_INDISPONIVEL', origem='local',
           alerta_documento='O Gemini está temporariamente indisponível. Tente revisar novamente mais tarde. A transcrição foi salva sem revisão com IA.')
    segments = folder / 'segmentos.jsonl'
    lines = [json.loads(line) for line in segments.read_text(encoding='utf-8').splitlines()]
    segments.write_text('\n'.join(json.dumps(dict(item, avg_logprob=-.18)) for item in lines), encoding='utf-8')
    result('7-concluida', 'APROVADA', score_coesao=9.5)
    win.hide()


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        render(Path(tmp))
