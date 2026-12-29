import json,os,sys,time,subprocess as sp,shutil,logging,msvcrt,re
from pathlib import Path
root=Path(__file__).resolve().parent
cfg=json.loads((root/'config.json').read_text())
if (root/'config.local.json').exists():
    cfg.update(json.loads((root/'config.local.json').read_text(encoding='utf-8-sig')))
flags=sp.CREATE_NO_WINDOW
wsl=['wsl.exe','-d',cfg['distro']]
def linux(script,*args):
    return wsl+['-u','codexrelay','-e','/opt/codex-relay/env/bin/python','-u','-B','/opt/codex-relay/'+script,*args]

def cli_path():
    if cfg['codex']:return Path(os.path.expandvars(cfg['codex']))
    base=Path(os.environ['APPDATA'])/'npm/node_modules/@openai/codex'
    return next(base.rglob('codex.exe'),None) or shutil.which('codex.exe') or Path('missing-codex.exe')

def query(*args):
    return sp.check_output(wsl+['-u','root','-e',*args],stderr=sp.DEVNULL,timeout=25,creationflags=flags)

def dns():
    status=json.loads(query('tailscale','status','--json'))
    name=status['Self']['DNSName'].rstrip('.')
    if status['BackendState']!='Running' or not re.fullmatch(r'[a-zA-Z0-9.-]+\.ts\.net',name):
        raise RuntimeError('Tailscale unavailable')
    return name

def clash():
    if not cfg['launchClash']:return
    exe=Path(os.path.expandvars(cfg['clash']))
    if not exe.is_file():raise FileNotFoundError(exe)
    if exe.name.lower().encode() not in sp.check_output(['tasklist.exe','/NH','/FI','IMAGENAME eq '+exe.name],creationflags=flags).lower():
        sp.Popen([str(exe)],cwd=exe.parent,creationflags=flags)

def supervise():
    state=root/'.local'
    state.mkdir(exist_ok=True)
    lock=(state/'lock').open('a+b')
    try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    except OSError:return
    logging.basicConfig(filename=state/'startup.log',format='%(asctime)s %(message)s',level=logging.INFO)
    while True:
        try:
            try:clash()
            except Exception:logging.exception('Clash launch failed')
            name=dns()
            port=str(cfg['port'])
            if query('ss','-Hln','sport','=',':'+port).strip():
                logging.info('Waiting for port %s',port)
                time.sleep(60)
                continue
            logging.info('Starting Codex relay on %s',port)
            with (state/'host.log').open('wb') as err:
                rc=sp.call([str(Path(sys.executable).with_name('python.exe')),'-X','utf8','host.py',name,port,json.dumps(cfg.get('nodes',[]),separators=(',',':'))],
                    cwd=root,creationflags=flags,stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=err)
            logging.warning('Host exited %s',rc)
        except Exception:logging.exception('Waiting for dependencies')
        time.sleep(12)

if __name__=='__main__':
    command=sys.argv[1] if len(sys.argv)>1 else 'start'
    if command=='start':supervise()
    elif command in ('pair','trusted','devices','remove','revoke'):
        args=[dns()] if command in ('pair','trusted') else []
        if command=='remove':args=[sys.argv[2]]
        sp.run(linux('binding.py',command,*args),check=True)
    elif command=='install':
        if not Path(cli_path()).is_file() or not shutil.which('node'):raise RuntimeError('Install Codex CLI and Node')
        sp.run(wsl+['-u','root','-e','bash','install.sh'],cwd=root,check=True)
        print('https://'+dns()+'/codex-lab/')
    elif command=='publish':
        dns()
        sp.run(wsl+['-u','root','-e','tailscale','funnel','--bg','--set-path=/codex-lab/','http://127.0.0.1:'+str(cfg['port'])],check=True)
    else:raise SystemExit('start / pair / trusted / devices / remove DEVICE / revoke / install / publish')
