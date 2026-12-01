"""Install or remove FOXI Polo for FFXI. Python 3.9+, standard library."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import tempfile
import zlib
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
        donor_path = row['donor']
        if resolve(row['donor_fid']) != [donor_path]:
            raise ValueError(f'Garment source moved: {donor_path}')
        model = None
        if not uninstall:
            original = (game/donor_path).read_bytes()
            # (XI: Forever Offline, 2026-12-01, Miraglyth) the look was first made from a Mithkabob Shirt an HD pack had
            # changed; "alternates" hold the same look made from the game's own files, which is what nearly everyone has
            found = digest(original)
            pick = next((v for v in [row] + list(row.get('alternates', [])) if v['donor_hash'] == found), None)
            if pick is None:
                raise ValueError(f'This client has a different Mithkabob Shirt at {donor_path}.')
            patch = payload(PAY/'models'/pick.get('patch', f'{n}.patch'), pick['patch_hash'])
            cut = pick['texend']
            template = original[:cut] + bytes(pick['texsize']) + original[cut:]
            changes = zlib.decompress(patch)
            if len(changes) != len(template):
                raise ValueError(f'Invalid model patch for {donor_path}')
            model = bytes(x ^ y for x, y in zip(template, changes))
            if digest(model) != row['sha256']:
                raise ValueError(f'Appearance validation failed for {donor_path}')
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
            raise ValueError(f"Armor item table moved for {it['language']}")
        prefix=f"{it['language']}-{it['id']}."
        old=payload(PAY/'items'/(prefix+'blank'),it['blank'])
        new=payload(PAY/'items'/(prefix+'item'),it['item'])
        # (2026-12-01) today's retail files hold a slightly different empty slot than the older files the item was
        # made on; any known empty slot may be replaced, and removing puts back today's retail one
        olds=[old]+[payload(PAY/'items'/a['file'],a['hash']) for a in it.get('blank_alternates',[])]
        edits.setdefault(it['path'],[]).append((it['offset'],olds,new))
    patches=[]
    for rel,changes in edits.items():
        path=game/rel
        contents=path.read_bytes()
        modified=bytearray(contents)
        for offset,old,new in changes:
            olds=old if isinstance(old,list) else [old]
            current=contents[offset:offset+len(new)]
            if current!=new and current not in olds:
                raise ValueError(f'Occupied or incompatible entry in {rel} at {offset:#x}. No files written.')
            target=(current if current in olds else olds[-1]) if uninstall else new
            modified[offset:offset+len(target)]=target
        if modified!=contents:
            patches.append(('patch',path,modified,digest(contents)))
    return patches[::-1]+files if uninstall else files+patches

def run(game,action):
    game = game.resolve()
    if action=='check':
        ops=plan(game)
        print('Compatible.' if ops else 'FOXI Polo is installed.')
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

