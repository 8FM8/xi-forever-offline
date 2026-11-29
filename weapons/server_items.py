"""Install the two weapon rows and register their persistent LandSandBoat SQL module."""
import argparse
import os
from pathlib import Path
import re

from client_items import atomic, digest, writer_lock

ROOT=Path(__file__).resolve().parent
MODULE='custom/sql/hurami_standalone_weapons.sql'
DEFAULT=Path(r'C:\ffxi-local\server')

def credentials(server):
    settings={}
    pattern=re.compile(r"""^\s*(SQL_HOST|SQL_PORT|SQL_LOGIN|SQL_PASSWORD|SQL_DATABASE)\s*=\s*(?:"([^"]*)"|'([^']*)'|(\d+))\s*,?\s*(?:--.*)?$""")
    for path in [server/'settings/default/network.lua',server/'settings/network.lua']:
        if path.is_file():
            for line in path.read_text(encoding='utf-8-sig').splitlines():
                m=pattern.match(line)
                if m:
                    settings[m[1]]=next(v for v in m.groups()[1:] if v is not None)
    for k in ('SQL_HOST','SQL_PORT','SQL_LOGIN','SQL_PASSWORD','SQL_DATABASE'):
        settings[k]=os.environ.get('XI_NETWORK_'+k,settings.get(k))
        if settings[k] is None:
            raise ValueError(f'Cannot determine {k} from server settings or the environment.')
    return dict(host=settings['SQL_HOST'],port=int(settings['SQL_PORT']),user=settings['SQL_LOGIN'],password=settings['SQL_PASSWORD'],database=settings['SQL_DATABASE'])

def module_plan(server,source):
    path=server/'modules'/MODULE
    init=server/'modules/init.txt'
    contents=init.read_bytes()
    if path.exists() and path.read_bytes()!=source:
        raise ValueError(f'The module filename is already in use: {path}')
    lines=contents.decode('utf-8-sig').splitlines()
    active={line.strip().replace('\\','/').rstrip('/') for line in lines if line.strip() and not line.lstrip().startswith('#')}
    listed=any(MODULE==p or MODULE.startswith(p+'/') for p in active)
    ops=[]
    if not path.exists():
        ops.append((path,source,None))
    if not listed:
        nl=b'\r\n' if b'\r\n' in contents else b'\n'
        ops.append((init,contents+(b'' if contents.endswith(b'\n') else nl)+MODULE.encode()+nl,digest(contents)))
    return ops

def apply_db(connection, source, check=False):
    cursor=connection.cursor()
    for statement in source.decode('utf-8').strip().split(';'):
        statement=statement.strip()
        if not statement:
            continue
        if check and statement.startswith('INSERT INTO item_'):
            continue
        cursor.execute(statement)
    if not check:
        cursor.execute('SELECT b.itemid,b.name,e.MId,w.dmg FROM item_basic b JOIN item_equipment e ON e.itemid=b.itemid JOIN item_weapon w ON w.itemid=b.itemid WHERE b.itemid IN (23030,23031) ORDER BY b.itemid')
        expected=[(23030,'stringcutter',471,1),(23031,'carbuncles_crescent',779,1)]
        if cursor.fetchall()!=expected:
            raise ValueError('Item rows failed verification. Re-run setup after reviewing the database.')
    cursor.close()

def run(server,action):
    import mariadb
    from contextlib import nullcontext
    source=(ROOT/'standalone_weapons.sql').read_bytes()
    with writer_lock(server/'modules') if action=='install' else nullcontext():
        ops=module_plan(server,source)
        conn=mariadb.connect(**credentials(server),autocommit=True,connect_timeout=5)
        try:
            apply_db(conn,source,check=(action=='check'))
        finally:
            conn.close()
        if action=='install':
            for path,data,previous in ops:
                atomic(path,data,previous)
            print('Server items 23030 and 23031 verified. Persistent SQL module registered.')
        else:
            print('Server preflight passed for both item IDs and model slots.')

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('action',choices=('check','install'))
    cli.add_argument('--server',type=Path,default=DEFAULT)
    args=cli.parse_args()
    try:
        run(args.server.resolve(),args.action)
    except Exception as e:
        cli.exit(1,f'{e}\n')

