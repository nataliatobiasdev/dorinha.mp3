import os
import sys

# O app empacotado não tem console: o Windows entrega stdout/stderr como None e qualquer biblioteca
# que escreva neles (ex.: a barra de progresso do download de modelos) quebraria com NoneType.
for _name in ('stdout', 'stderr'):
    if getattr(sys, _name) is None:
        setattr(sys, _name, open(os.devnull, 'w', encoding='utf-8'))
os.environ.setdefault('HF_HUB_DISABLE_PROGRESS_BARS', '1')

from ui_main import main  # noqa: E402

if __name__ == '__main__':
    main()
