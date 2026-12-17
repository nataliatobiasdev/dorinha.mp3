"""Eventos de progresso independentes da interface gráfica."""
import json
import time
from pathlib import Path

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
        self.eta = None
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
                'detalhes': self.metadata}
        try:
            self.timing_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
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
            self.current, self.stage_started, self.eta = stage, now, None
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
        self.eta = None
        elapsed_stage = now - self.stage_started
        # Sem histórico de rede ou de download, não é possível estimar o total de modo responsável.
        if stage == 'transcribe' and not self.review and fraction is not None and 0.05 <= fraction < 1 and elapsed_stage >= 10:
            self.eta = max(0.0, elapsed_stage * (1 - fraction) / fraction + 3)
        if stage == 'review' and fraction is not None and 0 < fraction < 1 and elapsed_stage >= 1:
            self.eta = max(0.0, elapsed_stage * (1 - fraction) / fraction + 3)
        index = next(i for i, (name, _) in enumerate(STEPS, 1) if name == stage)
        self.callback({'stage': stage, 'step_index': index, 'total_steps': len(STEPS),
                       'stage_label': STEPS[index - 1][1], 'detail_message': message,
                       'percent': self.last_percent, 'eta_seconds': self.eta,
                       'elapsed_seconds': max(0.0, now - self.started), 'status': status,
                       'step_statuses': dict(self.states)})

    def skip(self, stage, message):
        self.emit(stage, message, status='pulado')

    def begin_measurement(self):
        # Mantém o tempo de carregamento nos logs, mas não o usa para prever a transcrição.
        now = self.clock()
        self._record_stage(now)
        self.stage_started = now

    def finish(self, message):
        now = self.clock()
        self._record_stage(now)
        self._save_timing('concluido', now)
        self.states['document'] = 'concluido'
        self.last_percent = 100.0
        self.callback({'stage': 'document', 'step_index': 7, 'total_steps': 7,
                       'stage_label': 'Documento final', 'detail_message': message,
                       'percent': 100.0, 'eta_seconds': 0, 'elapsed_seconds': max(0, now - self.started),
                       'status': 'concluido', 'step_statuses': dict(self.states)})

    def fail(self):
        now = self.clock()
        self._record_stage(now)
        self._save_timing('falhou', now)
        self.emit(self.current, 'Não foi possível concluir esta etapa. Confira os arquivos já salvos.', status='falhou')

