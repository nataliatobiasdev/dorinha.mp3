"""Eventos de progresso independentes da interface gráfica."""
import json
import time
from contextlib import contextmanager
from pathlib import Path
from job_control import save_text

STEPS = (
    ('extract', 'Extração do áudio'),
    ('analyze', 'Análise da qualidade'),
    ('cleanup', 'Limpeza do áudio'),
    ('volume', 'Ajuste de volume'),
    ('transcribe', 'Transcrição'),
    ('review', 'Revisão com IA'),
    ('document', 'Documento final'),
)


class ProgressTracker:
    def __init__(self, callback, review=True, clock=time.monotonic):
        self.callback, self.clock = callback, clock
        self.started = clock()
        self.review = review
        self.states = {name: 'pendente' for name, _ in STEPS}
        self.weights = {'extract': 4, 'analyze': 8, 'cleanup': 14, 'volume': 5,
                        'transcribe': 57, 'review': 9 if review else 0, 'document': 3}
        if not review:
            self.states['review'] = 'pulado'
        self.current = 'extract'
        self.last_percent = 0.0
        self.stage_started = self.started
        self.timing_path = None
        self.stage_seconds = {}
        self.metadata = {}

    def attach_timing(self, path):
        self.timing_path = Path(path)

    def set_metadata(self, **values):
        self.metadata.update(values)

    def _record_stage(self, now):
        self.stage_seconds[self.current] = self.stage_seconds.get(self.current, 0.0) + max(0, now - self.stage_started)

    def _save_timing(self, status, now):
        if self.timing_path is None:
            return
        data = {'status': status, 'duracao_total_segundos': round(max(0, now - self.started), 3),
                'etapas_segundos': {k: round(v, 3) for k, v in self.stage_seconds.items()},
                'estados': dict(self.states), 'detalhes': self.metadata}
        try:
            save_text(self.timing_path, json.dumps(data, ensure_ascii=False, indent=2))
        except OSError:
            pass  # Métricas opcionais nunca interrompem o trabalho do usuário.

    def configure(self, *, cleanup, volume):
        # Ajusta o peso antes de começar as etapas condicionais; não faz a barra recuar.
        self.weights['cleanup'] = 14 if cleanup else 0
        self.weights['volume'] = 5 if volume else 0
        if not cleanup:
            self.states['cleanup'] = 'pulado'
        if not volume:
            self.states['volume'] = 'pulado'

    def emit(self, stage, message, *, fraction=None, status='em_andamento'):
        now = self.clock()
        if stage != self.current:
            self._record_stage(now)
            if self.states[self.current] == 'em_andamento':
                self.states[self.current] = 'concluido'
            self.current, self.stage_started = stage, now
            self.states[stage] = status
            self._save_timing('em_andamento', now)
        self.states[stage] = status
        total_weight = sum(self.weights.values()) or 1
        completed = sum(self.weights[name] for name, _ in STEPS if self.states[name] == 'concluido')
        portion = max(0.0, min(1.0, fraction)) if fraction is not None else 0.0
        if status == 'em_andamento':
            completed += self.weights[stage] * portion
        elif status == 'concluido':
            portion = 1.0
        raw = 100 * completed / total_weight
        self.last_percent = max(self.last_percent, min(99.0, raw))
        index = next(i for i, (name, _) in enumerate(STEPS, 1) if name == stage)
        self.callback({'stage': stage, 'step_index': index, 'total_steps': len(STEPS),
                       'stage_label': STEPS[index - 1][1], 'detail_message': message,
                       'percent': self.last_percent,
                       'elapsed_seconds': max(0.0, now - self.started), 'status': status,
                       'step_statuses': dict(self.states)})

    def skip(self, stage, message):
        self.emit(stage, message, status='pulado')

    @contextmanager
    def measure_document(self):
        start = self.clock()
        try:
            yield
        finally:
            elapsed = max(0, self.clock() - start)
            self.stage_seconds['document'] = self.stage_seconds.get('document', 0) + elapsed
            self.stage_started += elapsed

    def record_decode(self):
        now = self.clock()
        self._record_stage(now)
        self.stage_started = now

    def begin_measurement(self):
        # Separa o tempo de carregamento do modelo do tempo da transcrição nos logs.
        now = self.clock()
        self.stage_seconds['model'] = self.stage_seconds.get('model', 0) + max(0, now - self.stage_started)
        self.stage_started = now

    def finish(self, message):
        now = self.clock()
        self._record_stage(now)
        self.states['document'] = 'concluido'
        self._save_timing('concluido', now)
        self.last_percent = 100.0
        self.callback({'stage': 'document', 'step_index': 7, 'total_steps': 7,
                       'stage_label': 'Documento final', 'detail_message': message,
                       'percent': 100.0, 'elapsed_seconds': max(0, now - self.started),
                       'status': 'concluido', 'step_statuses': dict(self.states)})

    def fail(self, timing_status='falhou'):
        """timing_status: 'falhou' (erro) ou 'interrompido' (a pessoa pediu para parar)."""
        now = self.clock()
        self._record_stage(now)
        self.states[self.current] = timing_status
        self._save_timing(timing_status, now)
        if timing_status == 'interrompido':
            return
        self.emit(self.current, 'Não foi possível concluir esta etapa. Confira os arquivos já salvos.', status='falhou')

