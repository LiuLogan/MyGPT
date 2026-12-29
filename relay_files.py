"""Session-scoped file handles. Browser-supplied values are never used as local paths."""
import base64, hashlib, os, re, secrets, tempfile, time
from pathlib import Path
from urllib.parse import unquote
from threading import Lock

MAX_IN=20*1024*1024
MAX_OUT=64*1024*1024
BLOCK=256*1024
allowed=set('txt md csv json yaml yml log xml tex html css js ts py sql ipynb pdf doc docx xls xlsx ppt pptx odt ods rtf zip 7z tar gz png jpg jpeg webp gif bmp mp3 mp4 wav'.split())
images={'png':'image/png','jpg':'image/jpeg','jpeg':'image/jpeg','webp':'image/webp','gif':'image/gif'}
lock=Lock()
exports={}
uploads={}
storage=None
salt=secrets.token_bytes(32)

def safe_name(name):
    return (isinstance(name,str) and 0<len(name)<=150 and not re.search(r'[<>:"/\\|?*\x00-\x1f]',name)
        and not name.startswith('.') and name==name.strip(' .') and not os.path.isreserved(name)
        and Path(name).suffix.lower()[1:] in allowed
        and not re.search(r'(?i)(^|[-_.])(auth|secret[s]?|token[s]?|password[s]?|credentials?|cookies?|private|id_rsa)([-_.]|$)',name))

def valid_path(root,raw):
    if not raw or raw.startswith(('\\\\','//','~')) or '..' in Path(raw).parts:return
    path=Path(raw)
    if not safe_name(path.name):return
    if not path.is_absolute() and path.drive:return
    if ':' in str(path)[len(path.drive):]:return
    root=Path(root).resolve(strict=True)
    if root.parent==root:return
    path=root/path
    rel=path.relative_to(root)
    cur=root
    for part in rel.parts:
        if part.startswith('.') or part.lower() in {'node_modules','appdata','__pycache__','venv'}:return
        cur=cur/part
        if cur.is_symlink() or cur.is_junction():return
    path=path.resolve(strict=True)
    if not path.is_relative_to(root) or not path.is_file():return
    stat=path.stat()
    if stat.st_nlink!=1 or stat.st_size>MAX_OUT:return
    return path,(stat.st_dev,stat.st_ino,stat.st_size,stat.st_mtime_ns)

def links(key,root,text):
    result=[]
    if not root:return result
    for raw in re.findall(r'!?\[[^\]\n]{0,240}\]\(([^)\n]{1,600})\)',text)[:20]:
        raw=unquote(raw.strip('<> ').split('#')[0])
        if raw.startswith('file:///'):raw=raw[8:]
        if re.match(r'^/[a-zA-Z]:/',raw):raw=raw[1:]
        try:
            ok=valid_path(root,raw)
            if not ok:continue
            path,stat=ok
            handle=hashlib.sha256(salt+repr((key,path,stat)).encode()).hexdigest()
            with lock:
                exports[handle]=(root,path,stat)
                if len(exports)>1500:exports.pop(next(iter(exports)))
            item=dict(handle=handle,name=path.name,size=stat[2],image=images.get(path.suffix[1:].lower()))
            if item not in result:result.append(item)
        except (OSError,ValueError,RuntimeError):pass
    return result

def read_block(handle,offset):
    root,path,expected=exports[handle]
    if not isinstance(offset,int) or not 0<=offset<=expected[2]:raise ValueError()
    if valid_path(root,path.as_posix())!=(path,expected):raise ValueError()
    with path.open('rb') as f:
        stat=os.fstat(f.fileno())
        if (stat.st_dev,stat.st_ino,stat.st_size,stat.st_mtime_ns)!=expected:raise ValueError()
        f.seek(offset)
        return dict(name=path.name,size=stat.st_size,body=base64.b64encode(f.read(BLOCK)).decode())

def upload(key,name,body):
    global storage
    if not re.fullmatch('[0-9a-f]{64}',key) or not safe_name(name) or not 0<len(body)<=MAX_IN:raise ValueError()
    if sum(x[1].stat().st_size for x in uploads.values() if x[1].is_file())+len(body)>200*1024*1024:raise ValueError()
    if storage is None:storage=tempfile.TemporaryDirectory(prefix='codex-relay-',ignore_cleanup_errors=True)
    token=secrets.token_hex(24)
    directory=Path(storage.name)/token
    directory.mkdir()
    path=directory/name
    path.write_bytes(body)
    uploads[token]=(key,path)
    return dict(token=token,name=name,size=len(body))

def attach(d):
    ids=d.pop('attachments',[])
    d.pop('images',None)
    if not ids:return
    if not isinstance(ids,list) or len(ids)>5:raise ValueError()
    paths=[]
    for token in ids:
        key,path=uploads[token]
        if key!=d['key'] or not path.is_file() or path.is_symlink():raise ValueError()
        paths.append(path)
    d['images']=[str(p) for p in paths if p.suffix.lower() in ('.png','.jpeg','.jpg','.webp')]
    d['text']+='\n\n[网页附件 · 本机临时文件]\n'+'\n'.join(map(str,paths))

def file_rpc(d):
    if d['op']=='read':return read_block(d['handle'],d['offset'])
    if d['op']=='upload':return upload(d['key'],d['name'],base64.b64decode(d['body'],validate=True))
    raise ValueError()
