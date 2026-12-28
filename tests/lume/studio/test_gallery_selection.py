"""Адресная подборка домов и кадр интерактивных карточек."""

import re
import subprocess

from fastapi.testclient import TestClient

from lume import contracts, studio
from lume.studio.webgl_shaders import SHARED


def test_gallery_slots_keep_order_and_lighting(tmp_path):
    client = TestClient(studio.create_live_app(tmp_path / "gallery.db"))
    html = client.get("/gallery?slots=23,5,13&lighting=evening").text
    assert re.findall('data-slot="([0-9]+)"', html) == ["23", "5", "13"]
    assert 'href="?slots=23,5,13&amp;lighting=day"' in html
    assert html.count('?lighting=evening"') == 3
    assert "/studio?house=5&amp;lighting=evening" in html
    for slots, status, code in (
        ("1,101", 404, contracts.RefusalCode.NEEDS_INPUT),
        ("5,5", 422, contracts.RefusalCode.INVALID_SPEC),
        ("5,no", 422, contracts.RefusalCode.INVALID_SPEC),
    ):
        response = client.get("/gallery?slots=" + slots)
        assert response.status_code == status
        detail = response.json()["detail"]
        assert detail["code"] == code
        assert detail["status"] == contracts.SearchStatus.NEEDS_INPUT
        assert detail["reason"]


def test_orthographic_frame_centres_the_house_and_ignores_the_site():
    script = (
        """
const mode='day',canvas={width:800,height:600}
"""
        + SHARED
        + """
const parts=[{layer:0,p:[-1,0,0,9,3,0,1,7,0]},{layer:4,p:[100,0,0]}]
const {center,half}=frameHouse(parts,basis(0,0))
if(center[0]!==4||center[1]!==3.5||half<4.2||half>5)throw Error('crop')
"""
    )
    subprocess.run(["node"], input=script, text=True, check=True)  # noqa: S603, S607


def test_glb_renaming_preserves_layer_shader_and_light():
    script = (
        """
const mode='day',book={},names=['']
"""
        + SHARED
        + """
const roles=[
 ['yard','walkway','concrete',4,10,false],
 ['yard','garage_ramp','concrete',4,12,false],
 ['yard','service_step','concrete',4,12,false],
 ['yard','shrub','foliage',4,11,false],
 ['yard','stone','natural_stone',4,6,false],
 ['yard','lawn','lime_wash',4,9,false],
 ['decor','canopy','metal_panel',3,4,false],
 ['roof','roof','concrete',1,14,false],
 ['opening','shine','timber_cladding',2,7,false],
 ['opening','window','glass',2,7,true],
 ['decor','light','metal_panel',3,8,true],
 ['wall','wall','concrete',0,12,false]
]
for(const [layer,category,material,index,kind,emits] of roles){
 for(const name of ['renamed','roof:main:0','yard:walkway-4-0','opening:x:shine:1','x:lamp']){
  const node={name,extras:{layer,category,material}}
  const result=appearance(node)
  if(result.layer!==index||result.matId!==kind||result.emits!==emits)
   throw Error(JSON.stringify({node,result}))
 }
}
"""
    )
    subprocess.run(["node"], input=script, text=True, check=True)  # noqa: S603, S607


def test_unknown_glb_metadata_cannot_silently_change_a_shader():
    script = (
        "const mode='day'\n"
        + SHARED
        + """
const assert=require('node:assert/strict')
const valid={layer:'yard',category:'walkway',material:'concrete'}
for(const field of Object.keys(valid)){
 for(const value of ['unknown','constructor','__proto__',null,undefined,[valid[field]]]){
  const extras={...valid,[field]:value}
  assert.throws(()=>appearance({extras}),e=>e.code==='invalid_spec'&&e.field===field)
 }
}
assert.throws(()=>appearance({}),e=>e.code==='invalid_spec'&&e.field==='layer')
"""
    )
    subprocess.run(["node"], input=script, text=True, check=True)  # noqa: S603, S607
