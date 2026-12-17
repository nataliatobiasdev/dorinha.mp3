"""Eventos de progresso independentes da interface gráfica."""
import time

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
            if self.states[self.current] == 'em_andamento':
                self.states[self.current] = 'concluido'
            self.current, self.stage_started, self.eta = stage, now, None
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
        self.stage_started = self.clock()

    def finish(self, message):
        self.states['document'] = 'concluido'
        self.last_percent = 100.0
        self.callback({'stage': 'document', 'step_index': 7, 'total_steps': 7,
                       'stage_label': 'Documento final', 'detail_message': message,
                       'percent': 100.0, 'eta_seconds': 0, 'elapsed_seconds': max(0, self.clock() - self.started),
                       'status': 'concluido', 'step_statuses': dict(self.states)})

    def fail(self):
        self.emit(self.current, 'Não foi possível concluir esta etapa. Confira os arquivos já salvos.', status='falhou')

