import os, sys, numpy as np
sys.path.insert(0,os.environ.get('XI_TOOLS_SRC','xi-tools/src'))
from xi.entity.anim import xi_export as X

def load(path):
    d=open(path,'rb').read(); secs=X.parse_sections(d)
    sk=next(s for s in secs if s.type_code==0x29)
    joints=X.parse_skeleton(d,sk); refs=X.parse_skeleton_references(d,sk)
    meshes=[(s,)+X.parse_mesh(d,s) for s in secs if s.type_code==0x2A]
    anims={s.name:X.parse_animation(d,s) for s in secs if s.type_code==0x2B}
    return dict(data=d,secs=secs,sk=sk,joints=joints,refs=refs,meshes=meshes,anims=anims)

def posed(m, anim=None, frame=0):
    joints=m['joints']
    if anim: joints=X.pose_joints_at_frame(joints, m['anims'][anim], frame)
    return joints, X.compute_global_transforms(joints)

def verts(m, globals_):
    out=[]
    for s,vs,prims in m['meshes']:
        for prim in prims:
            for c in prim.corners:
                p,n,j,w=X.resolve_corner_vertex(vs[c.vertex_index], globals_, c.mirrored)
                out.append((s.name,prim.material_name,p,j[0]))
    return out

def ref_world(m, globals_, i):
    r=m['refs'][i]; g=globals_[r.joint_index]
    return np.array(X.add_vec3(g.translation, X.rotate_vec3(g.rotation, r.offset)))
