"""Only recycle verified local job folders. Never fall back to permanent deletion."""
import stat
import sys
from pathlib import Path

from dorinha_ui.demand import KNOWN, manifest

SAMPLES = {name + '.wav' for name in ('inicio', 'quarto', 'meio', 'tres_quartos', 'fim')}
EXTRA = {'demanda.json', 'gpu_parcial_transcricao_original.txt', 'gpu_parcial_segmentos.jsonl'}


def _redirected(path):
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def verify(folder, root):
    """Return the identity confirmed by the user. Recheck immediately before recycling."""
    path, root = Path(folder).absolute(), Path(root).absolute()
    if (path.parent != root or not path.is_dir() or _redirected(path) or _redirected(root)
            or path.resolve(strict=True).parent != root.resolve(strict=True)
            or path.drive.startswith('\\\\')):
        raise OSError('Escolha uma pasta local da Dorinha, sem links ou redirecionamentos.')
    if _redirected(path / 'demanda.json'):
        raise OSError('A identificação da demanda foi redirecionada.')
    data = manifest(path)
    if not data or (data.get('versao') and data.get('id') != path.name):
        raise OSError('Não consegui confirmar a identidade da demanda.')
    files = set()
    for item in path.iterdir():
        if _redirected(item):
            raise OSError('A pasta contém um link ou redirecionamento.')
        if item.name == 'amostras' and item.is_dir():
            if all(s.name in SAMPLES and not _redirected(s) and s.is_file() for s in item.iterdir()):
                continue
        elif item.name in KNOWN | EXTRA and item.is_file():
            files.add(item.name)
            continue
        raise OSError('A pasta contém arquivos adicionais. Confira o conteúdo no Explorador de Arquivos.')
    if not files.intersection({'tempos_processamento.json', 'transcricao.docx', 'transcricao_original.txt',
                               'transcricao_e_avaliacao.docx', 'transcricao_e_texto_normalizado.docx'}):
        raise OSError('Esta pasta não contém os arquivos esperados de uma demanda.')
    info = path.stat()
    return (info.st_dev, info.st_ino, (path / 'demanda.json').read_bytes(), frozenset(files))


def _recycle(path):
    import pythoncom
    from win32com.shell import shell, shellcon
    from win32com.server.policy import DesignatedWrapPolicy
    from win32com.server.exception import COMException

    class RecycleOnly(DesignatedWrapPolicy):
        _com_interfaces_ = [shell.IID_IFileOperationProgressSink]
        _public_methods_ = ['PreDeleteItem', 'PostDeleteItem', 'StartOperations', 'FinishOperations',
                            'UpdateProgress', 'ResetTimer', 'PauseTimer', 'ResumeTimer']

        def __init__(self):
            self._wrap_(self)

        def PreDeleteItem(self, flags, item):
            if not flags & shellcon.TSF_DELETE_RECYCLE_IF_POSSIBLE:
                raise COMException(desc='Lixeira indisponível', scode=-2147467260)  # E_ABORT

        def PostDeleteItem(self, *args):
            pass

        StartOperations = FinishOperations = UpdateProgress = ResetTimer = PauseTimer = ResumeTimer = PostDeleteItem

    op = pythoncom.CoCreateInstance(shell.CLSID_FileOperation, None, pythoncom.CLSCTX_INPROC_SERVER,
                                    shell.IID_IFileOperation)
    # IFileOperation: FOFX_RECYCLEONDELETE and FOFX_ADDUNDORECORD (Windows 8+).
    op.SetOperationFlags(0x00080000 | 0x20000000 | shellcon.FOF_NOERRORUI | shellcon.FOF_SILENT
                         | shellcon.FOFX_EARLYFAILURE | shellcon.FOF_NOCONFIRMATION | shellcon.FOF_WANTNUKEWARNING)
    sink = pythoncom.WrapObject(RecycleOnly(), shell.IID_IFileOperationProgressSink)
    item = shell.SHCreateItemFromParsingName(str(path), None, shell.IID_IShellItem)
    op.DeleteItem(item, sink)
    if op.PerformOperations() or op.GetAnyOperationsAborted() or path.exists():
        raise OSError('Operação interrompida.')


def to_recycle_bin(folder, root, confirmed):
    path = Path(folder).absolute()
    if sys.platform != 'win32' or not confirmed or verify(path, root) != confirmed:
        raise OSError('A pasta mudou ou não pôde ser verificada. Confira os arquivos antes de continuar.')
    try:
        _recycle(path)
    except Exception as exc:
        raise OSError('Não consegui mover a pasta para a Lixeira. Confira os arquivos no Explorador.') from exc
