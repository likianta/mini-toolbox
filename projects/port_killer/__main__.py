import psutil
import typing as tp
from argsense import cli
from neoprint import print


class PortProcess:
    cmdline: str
    cwd: str
    exe: str
    name: str
    pid: int
    proc: psutil.Process

    def __init__(self, proc: psutil.Process) -> None:
        self.proc = proc
        self.name = proc.name()
        self.pid = proc.pid
        self.cmdline = ' '.join(self._safe_cmdline(proc)) or ''
        self.exe = self._safe_exe(proc) or ''
        self.cwd = proc.cwd() or ''

    def children(self, recursive: bool = False) -> tp.Iterable['PortProcess']:
        return list(map(PortProcess, self.proc.children(recursive=recursive)))

    def kill(self) -> None:
        try:
            self.proc.kill()
        except psutil.NoSuchProcess:
            pass

    # def _format_process(proc: psutil.Process):
    #     return {
    #         'pid': proc.pid,
    #         'name': proc.name(),
    #         'exe': _safe_exe(proc) or '',
    #         'cmdline': ' '.join(_safe_cmdline(proc)) or '-',
    #     }

    def _safe_exe(self, proc: psutil.Process) -> tp.Optional[str]:
        try:
            out = proc.exe()
            if out.endswith('python.exe'):
                return '<python>'
            return out
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            return None

    def _safe_cmdline(self, proc: psutil.Process) -> tp.Iterable[str]:
        try:
            out = proc.cmdline()
            if out:
                if out[0].endswith('python.exe'):
                    out[0] = '<python>'
                return out
            return ()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            return ()


def whois_using_port(
    port: int, preview: bool = True, kill: tp.Optional[bool] = None, prompt: bool = False
) -> None:
    """
    Args:
        preview (-p):
        kill (-k):
    """
    assert 0 < port <= 65535, f'invalid port: {port}'

    pids: set[int] = set()
    for conn in psutil.net_connections(kind='inet'):
        # laddr is usually (ip, port)
        if conn.laddr and conn.laddr.port == port and conn.pid is not None:
            pids.add(conn.pid)

    result: tp.List[PortProcess] = []
    for pid in pids:
        try:
            proc = psutil.Process(pid)
            result.append(PortProcess(proc))
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    message = []
    for parent in result:
        message.append(
            {
                'name': parent.name,
                'pid': parent.pid,
                'cwd': parent.cwd,
                # 'exe': parent.exe,
                'cmdline': parent.cmdline,
                'children': (xlist := []),
            }
        )
        for child in parent.children(recursive=True):
            xlist.append(
                {
                    'name': child.name,
                    'pid': child.pid,
                    'cwd': child.cwd,
                    # 'exe': child.exe,
                    'cmdline': child.cmdline,
                }
            )

    if result:
        if preview:
            print(message, ':l')
        if kill is None:
            if prompt:
                kill = input('kill it? ') == 'y'
            else:
                kill = False
        if kill:
            for parent in result:
                for child in parent.children(recursive=True):
                    child.kill()
                parent.kill()
            print('port {} released'.format(port), ':v2')
    else:
        print('port {} is already free to use'.format(port), ':v3')


if __name__ == '__main__':
    # uvx projects/port_killer/kill_port.py -h
    # uvx projects/port_killer/kill_port.py :tui
    # uvx projects/port_killer/kill_port.py 2130
    # uvx projects/port_killer/kill_port.py 2130 -k
    # uvx projects/port_killer/kill_port.py 2130 --prompt
    cli.run(whois_using_port)
