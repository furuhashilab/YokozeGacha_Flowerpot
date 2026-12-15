"""Run in this folder with numpy, trimesh, manifold3d. Input is the original v6 STL."""
import numpy as np
import trimesh as tr
from manifold3d import Manifold,Mesh
from pathlib import Path
m=tr.load_mesh('../v6/gacha_pot_buko_v6.stl')
solid=Manifold(Mesh(m.vertices.astype('f'),m.faces.astype('I')))
cap,body=solid.split_by_plane((0,0,1),30.05)
for name,part in [('body',body),('summit',cap)]:
    mesh=part.to_mesh()
    obj=tr.Trimesh(mesh.vert_properties[:,:3],mesh.tri_verts)
    obj.apply_translation([0,0,-obj.bounds[0,2]])
    obj.export(name+'.stl')
    obj=tr.load_mesh(name+'.stl')
    print(name,obj.extents,obj.volume,obj.is_volume,len(part.decompose()))
    assert obj.is_volume and len(part.decompose())==1
assert abs(cap.volume()+body.volume()-m.volume)<.01
array=tr.util.concatenate([m.copy().apply_translation([x,y,0]) for x in [-31,31] for y in [-31,31]])
array.export('batch4.stl')
print('batch',array.extents)
for name,lo,hi in [('lettering',[-21,-30,4],[21,-11,19.2]),('crest',[-31,-31,30],[31,31,49])]:
    tr.creation.box(bounds=[lo,hi]).export(name+'_modifier.stl')
