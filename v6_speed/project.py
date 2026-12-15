"""Embed two non-printing parameter modifiers in PrusaSlicer 2.9.2 project."""
from zipfile import ZipFile, ZIP_DEFLATED
import trimesh as tr
import sys
with ZipFile(sys.argv[1]) as z:
    files={f:z.read(f) for f in z.namelist()}
model='3D/3dmodel.model'
meta='Metadata/Slic3r_PE_model.config'
s=files[model].decode()
c=files[meta].decode()
for label,speed in [('lettering',23),('crest',25)]:
    box=tr.load_mesh(label+'_modifier.stl')
    idx=s.count('<vertex ')
    tri=s.count('<triangle ')
    v=''.join(f'<vertex x="{x}" y="{y}" z="{z}"/>\n' for x,y,z in box.vertices)
    t=''.join(f'<triangle v1="{a}" v2="{b}" v3="{d}"/>\n' for a,b,d in box.faces+idx)
    s=s.replace('</vertices>',v+'</vertices>').replace('</triangles>',t+'</triangles>')
    props={'name':label,'modifier':1,'volume_type':'ParameterModifier','external_perimeter_speed':speed,'small_perimeter_speed':speed}
    records=''.join(f'<metadata type="volume" key="{k}" value="{val}"/>\n' for k,val in props.items())
    c=c.replace('</object>',f'<volume firstid="{tri}" lastid="{tri+len(box.faces)-1}">\n{records}</volume>\n</object>')
files[model]=s.encode()
files[meta]=c.encode()
with ZipFile('zones_PrusaSlicer_only.3mf','w',ZIP_DEFLATED) as z:
    for name,content in files.items(): z.writestr(name,content)
