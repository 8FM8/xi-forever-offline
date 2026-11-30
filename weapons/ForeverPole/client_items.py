"""Install or remove ForeverPole (item 23033; made as "Everwake", renamed for XI: Forever Offline) for FFXI.
Python 3.9+, standard library. (2026-11-29) An item record from the Everwake build (payload/items/chatgpt) is
accepted and moved on to the ForeverPole record."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import tempfile
from contextlib import contextmanager

BASE = Path(__file__).resolve().parent
PAY = BASE/'payload'
DEFAULT = Path(r'C:\Program Files (x86)\PlayOnline\SquareEnix\FINAL FANTASY XI')

def digest(data):
    return hashlib.sha256(data).hexdigest()

def payload(path, expected):
    data = path.read_bytes()
    if digest(data) != expected:
        raise ValueError(f'Damaged payload: {path.name}')
    return data

@contextmanager
def writer_lock(game):
    with (game/'.forever-offline-item-install.lock').open('a+b') as handle:
        handle.seek(0)
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield

def atomic(path, data, previous):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix='.xi-items-',delete=False) as stream:
            tmp = Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if previous is None:
            if path.exists():
                raise ValueError(f'File appeared during setup: {path}')
            # Exclusive creation with the complete file contents.
            if os.name == 'nt':
                os.rename(tmp,path)
            else:
                os.link(tmp,path)
        else:
            if digest(path.read_bytes()) != previous:
                raise ValueError(f'File changed during setup: {path}')
            os.replace(tmp,path)
    finally:
        if tmp:
            tmp.unlink(missing_ok=True)

def plan(game, uninstall=False):
    manifest = json.loads((PAY/'manifest.json').read_text())
    volumes = {}
    for layer in [1]+sorted(int(d.name[3:]) for d in game.glob('ROM[0-9]*') if d.is_dir() and d.name[3:].isdigit()):
        suffix = str(layer) if layer!=1 else ''
        root = game/f'ROM{layer}' if suffix else game
        v=(root/f'VTABLE{suffix}.DAT').read_bytes()
        f=(root/f'FTABLE{suffix}.DAT').read_bytes()
        if len(f)!=2*len(v):
            raise ValueError(f'File table size mismatch in volume {layer}')
        volumes[layer]=(v,f)
    vt,ft=volumes[1]
    def resolve(fid):
        result=[]
        for layer,(v,f) in volumes.items():
            if fid<len(v) and v[fid]==layer:
                entry,=struct.unpack_from('<H',f,fid*2)
                rom = 'ROM' if layer==1 else f'ROM{layer}'
                result.append(f'{rom}/{entry>>7}/{entry&127}.DAT')
        return result
    for row in manifest['protected']:
        if resolve(row['fid'])!=[row['path']]:
            raise ValueError(f"Original weapon mapping differs: {row['path']}")
        if digest((game/row['path']).read_bytes())==row['old_overlay'] and not uninstall:
            raise ValueError(f"Old direct replacement found at {row['path']}. Restore your original DAT first.")
    edits={'FTABLE.DAT':[],'VTABLE.DAT':[]}
    private={}
    files=[]
    for row in manifest['models']:
        n,fid=row['n'],row['fid']
        physical=508*128+n
        private[physical]=fid
        if fid>=len(vt) or any(fid<len(v) and v[fid]!=0 for layer,(v,f) in volumes.items() if layer!=1):
            raise ValueError(f'Another volume owns model file ID {fid}')
        edits['FTABLE.DAT'].append((fid*2,struct.pack('<H',row['old_f']),struct.pack('<H',physical)))
        edits['VTABLE.DAT'].append((fid,bytes([row['old_v']]),b'\x01'))
        model=payload(PAY/'models'/f'{n}.DAT',row['sha256'])
        path=game/'ROM'/'508'/f'{n}.DAT'
        if path.exists():
            if digest(path.read_bytes())!=row['sha256']:
                raise ValueError(f'Another model occupies {path}')
            if uninstall:
                files.append(('remove',path,model,row['sha256']))
        elif not uninstall:
            files.append(('create',path,model,None))
    for fid,layer in enumerate(vt):
        if layer==1:
            physical,=struct.unpack_from('<H',ft,fid*2)
            if physical in private and private[physical]!=fid:
                raise ValueError(f'Another file ID {fid} uses private ROM entry {physical}')
    for it in manifest['items']:
        if resolve(it['fid'])!=[it['path']]:
            raise ValueError(f"Weapon item table moved for {it['language']}")
        prefix=f"{it['language']}-{it['id']}."
        old=payload(PAY/'items'/(prefix+'blank'),it['blank'])
        new=payload(PAY/'items'/(prefix+'item'),it['item'])
        prev=payload(PAY/'items'/'chatgpt'/(prefix+'item'),it['previous']) if it.get('previous') else None
        edits.setdefault(it['path'],[]).append((it['offset'],old,new,prev))
    patches=[]
    for rel,changes in edits.items():
        path=game/rel
        contents=path.read_bytes()
        modified=bytearray(contents)
        for change in changes:
            offset,old,new=change[:3]
            prev=change[3] if len(change)>3 else None
            current=contents[offset:offset+len(old)]
            if current not in (old,new) and current!=prev:
                raise ValueError(f'Occupied or incompatible entry in {rel} at {offset:#x}. No files written.')
            target=old if uninstall else new
            modified[offset:offset+len(target)]=target
        if modified!=contents:
            patches.append(('patch',path,modified,digest(contents)))
    return patches[::-1]+files if uninstall else files+patches

def run(game,action):
    game = game.resolve()
    if action=='check':
        ops=plan(game)
        print('Compatible.' if ops else 'ForeverPole is installed.')
        return
    with writer_lock(game):
        ops=plan(game,action=='uninstall')
        for kind,path,data,previous in ops:
            if kind=='remove':
                if digest(path.read_bytes())!=previous:
                    raise ValueError(f'File changed during removal: {path}')
                path.unlink()
            else:
                atomic(path,data,previous)
        print(f'{action} complete. {len(ops)} files changed.')

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('action',choices=('check','install','uninstall'))
    cli.add_argument('--game',type=Path,default=DEFAULT)
    args=cli.parse_args()
    try:
        run(args.game,args.action)
    except (OSError,ValueError) as e:
        cli.exit(1,f'{e}\n')

