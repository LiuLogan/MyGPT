"""Local-only request to open an official desktop window on Lab's server."""
import os, re, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REQUEST = ROOT / '.local' / 'shared.request'
STATUS = REQUEST.with_suffix('.status')


def watch():
    child = None
    while True:
        time.sleep(1)
        if not REQUEST.exists():
            continue
        try:
            thread = REQUEST.read_text(encoding='ascii').strip()
            fresh = abs(time.time() - REQUEST.stat().st_mtime) < 15
            REQUEST.unlink()
            if not fresh:
                continue
            if child and child.poll() is None:
                STATUS.write_text('already open', encoding='ascii')
                continue
            if thread and not re.fullmatch('[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}', thread):
                raise ValueError()
            ps = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
            package = subprocess.check_output([str(ps), '-NoProfile', '-NonInteractive', '-Command',
                'Get-AppxPackage -Name OpenAI.Codex | Select-Object -First 1 -ExpandProperty InstallLocation'],
                creationflags=subprocess.CREATE_NO_WINDOW, timeout=15, text=True).strip()
            exe = Path(package) / 'app/ChatGPT.exe'
            if not exe.is_absolute() or not exe.is_file():
                raise FileNotFoundError()
            child = subprocess.Popen(['node', 'shared-desktop.cjs', str(exe), thread], cwd=ROOT,
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW)
        except Exception:
            STATUS.write_text('launch failed', encoding='ascii')


if __name__ == '__main__':
    REQUEST.parent.mkdir(exist_ok=True)
    STATUS.unlink(missing_ok=True)
    tmp = REQUEST.with_suffix('.tmp')
    tmp.write_text(sys.argv[1] if len(sys.argv) > 1 else '', encoding='ascii')
    tmp.replace(REQUEST)
    for _ in range(90):
        time.sleep(1)
        if STATUS.exists():
            result = STATUS.read_text(encoding='ascii')
            if result:
                print(result)
                sys.exit(0 if result in ('connected', 'already open') else 1)
    sys.exit('No desktop connection. Check Lab and close any stale shared window.')
