"""Software render of a mount DAT (read back through xi-tools' parser), to look at shape and texture mapping."""
import os, sys, math, numpy as np
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0,os.environ.get('XI_TOOLS_SRC','xi-tools/src'))
import pose
from xi.entity.anim import xi_export as X
from PIL import Image

def tris_of(m, g):
    out=[]
    for s,vs,prims in m['meshes']:
        for prim in prims:
            cs=prim.corners
            for i in range(0,len(cs)-2,3):
                tri=[]
                for c in cs[i:i+3]:
                    p,n,j,w=X.resolve_corner_vertex(vs[c.vertex_index], g, c.mirrored)
                    tri.append((p,n,c.uv if hasattr(c,'uv') else (c.u,c.v)))
                out.append(tri)
    return out

def render(m, tex, anim, frame, yaw, pitch, size=(900,520), scale=1050, centre=(0,-0.12,0)):
    j,g=pose.posed(m,anim,frame)
    T=tris_of(m,g)
    W,H=size
    img=np.zeros((H,W,3),np.float32); img[:]=(0.82,0.86,0.9)
    zb=np.full((H,W),1e9,np.float32)
    cy,sy=math.cos(yaw),math.sin(yaw); cp,sp=math.cos(pitch),math.sin(pitch)
    def cam(p):
        x,y,z=p[0]-centre[0],-(p[1]-centre[1]),p[2]-centre[2]      # y up
        x,z=x*cy+z*sy,-x*sy+z*cy
        y,z=y*cp-z*sp,y*sp+z*cp
        return (W/2+x*scale, H/2-y*scale, z)
    def camn(n):
        x,y,z=n[0],-n[1],n[2]
        x,z=x*cy+z*sy,-x*sy+z*cy
        y,z=y*cp-z*sp,y*sp+z*cp
        return (x,y,z)
    L=np.array([0.3,0.8,-0.5]); L/=np.linalg.norm(L)
    tw,th=tex.size; tp=np.asarray(tex.convert('RGB'),np.float32)/255
    # ground plane line
    for tri in T:
        P=np.array([cam(t[0]) for t in tri]); N=[camn(t[1]) for t in tri]; UV=np.array([t[2] for t in tri])
        # backface: skip faces whose geometric normal faces away AND whose vertex normal faces away (double sided data)
        e1=P[1]-P[0]; e2=P[2]-P[0]; area=e1[0]*e2[1]-e1[1]*e2[0]
        if abs(area)<1e-9: continue
        nav=np.mean(N,0)
        if nav[2]>0.05: continue                                    # normal pointing away from the camera (camera looks along +z)
        x0,x1=int(max(0,P[:,0].min())),int(min(W-1,P[:,0].max()))+1
        y0,y1=int(max(0,P[:,1].min())),int(min(H-1,P[:,1].max()))+1
        if x0>=x1 or y0>=y1: continue
        xs,ys=np.meshgrid(np.arange(x0,x1)+0.5,np.arange(y0,y1)+0.5)
        w0=((P[1,0]-xs)*(P[2,1]-ys)-(P[1,1]-ys)*(P[2,0]-xs))/area
        w1=((P[2,0]-xs)*(P[0,1]-ys)-(P[2,1]-ys)*(P[0,0]-xs))/area
        w2=1-w0-w1
        inside=(w0>=0)&(w1>=0)&(w2>=0)
        z=w0*P[0,2]+w1*P[1,2]+w2*P[2,2]
        sub=zb[y0:y1,x0:x1]; hit=inside&(z<sub)
        if not hit.any(): continue
        u=w0*UV[0,0]+w1*UV[1,0]+w2*UV[2,0]; v=w0*UV[0,1]+w1*UV[1,1]+w2*UV[2,1]
        tx=np.clip((u*tw).astype(int),0,tw-1); ty=np.clip((v*th).astype(int),0,th-1)
        col=tp[ty,tx]
        nn=np.array(nav); nn/=np.linalg.norm(nn)
        lam=max(0.0,float(np.dot(nn,[L[0],L[1],L[2]])))*0.55+0.5
        sub[hit]=z[hit]
        img[y0:y1,x0:x1][hit]=np.clip(col[hit]*lam,0,1)
    return Image.fromarray((img*255).astype(np.uint8))

if __name__=='__main__':
    m=pose.load(sys.argv[1]); tex=Image.open(sys.argv[2])
    views=[('chi0',0,math.radians(35),math.radians(-28),'top 3/4'),('chi0',0,math.radians(35),math.radians(30),'under 3/4'),
           ('chi0',0,math.radians(0),math.radians(0),'side'),('oll0',2,math.radians(15),math.radians(-10),'ollie pop')]
    sheet=Image.new('RGB',(900*2,520*2))
    for k,(a,f,yw,pt,_) in enumerate(views):
        sheet.paste(render(m,tex,a,f,yw,pt),((k%2)*900,(k//2)*520))
    sheet.save(sys.argv[3]); print('saved',sys.argv[3])
