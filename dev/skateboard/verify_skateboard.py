import os, sys, struct, numpy as np
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0,os.environ.get('XI_TOOLS_SRC','xi-tools/src'))
import pose
from xi.entity.anim import xi_export as X
path=sys.argv[1]
m=pose.load(path); d=m['data']
print('sections:')
for s in m['secs']:
    print('  %-4s %02x size %6d'%(s.name.rstrip('\x00'),s.type_code,s.size))
assert sum(s.size for s in m['secs'])==len(d), 'sections do not cover the file'
names=['HumeM','HumeF','ElvM','ElvF','TaruM','TaruF','Mithra','Galka']
def state(anim,f):
    j,g=pose.posed(m,anim,f)
    V=pose.verts(m,g); P=np.array([v[2] for v in V])
    return g,P
g,P=state(None,0)
print('bind: verts',len(P),'bbox',np.round(P.min(0),3),np.round(P.max(0),3))
for anim in m['anims']:
    a=m['anims'][anim]
    rows=[]
    for f in range(a.num_frames):
        g,P=state(anim,f)
        ground=P[:,1].max()                       # lowest point (y down)
        # deck top at the centre: verts within 0.06 of the board joint in x/z, highest
        c=np.array(g[2].translation)
        near=P[(abs(P[:,0]-c[0])<0.07)&(abs(P[:,2]-c[2])<0.07)]
        deck=near[:,1].min()
        ref=pose.ref_world(m,g,48)
        nose=P[P[:,0].argmax()]; tail=P[P[:,0].argmin()]
        rows.append((f,ground,deck,ref[1],nose[1],tail[1],P[:,2].max()))
    print('%s frames %d kfd %.2f tracks %s'%(anim,a.num_frames,a.keyframe_duration,sorted(a.tracks)))
    for r in rows[:: max(1,len(rows)//7)]:
        print('   f%2d lowest y %+.3f  deck top y %+.3f  HumeM ref y %+.3f (above deck %.3f)  nose y %+.3f tail y %+.3f'%(r[0],r[1],r[2],r[3],r[2]-r[3],r[4],r[5]))
g,P=state('chi0',0)
print('rider point above deck top, chi0 frame 0:')
c=np.array(g[2].translation); near=P[(abs(P[:,0]-c[0])<0.07)&(abs(P[:,2]-c[2])<0.07)]; deck=near[:,1].min()
for i,n in enumerate(names):
    r=pose.ref_world(m,g,48+i); print('   %-6s %.3f (x %+.3f z %+.3f)'%(n,deck-r[1],r[0],r[2]))
