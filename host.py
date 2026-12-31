import hashlib,os,socket,secrets,sys,subprocess,pathlib,time,uuid
import quota
from reader import start,rpc
from history import HistoryReader

if __name__=='__main__':
    from launch import cli_path
    cli=cli_path()
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        url='ws://127.0.0.1:'+str(s.getsockname()[1])
    token=secrets.token_hex(32)
    server=subprocess.Popen([str(cli),'app-server','--listen',url,'--ws-auth','capability-token','--ws-token-sha256',hashlib.sha256(token.encode()).hexdigest()],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
    os.environ.update(LAB_URL=url,LAB_TOKEN=token)
    try:
        time.sleep(1.5)
        assert server.poll() is None
        import threading
        def monitor():
            server.wait()
            os._exit(1)
        threading.Thread(target=monitor,daemon=True).start()
        from shared_desktop import watch
        threading.Thread(target=watch,daemon=True).start()
        quota.serve()
    finally:
        server.terminate()
        server.wait(timeout=6)
