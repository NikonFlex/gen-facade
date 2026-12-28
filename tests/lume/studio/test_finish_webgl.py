"""Сравнение пикселей отделки WebGL в покое и при движении камеры."""

import json
import re
import shutil
import subprocess

import pytest

from lume.studio.gallery3d import _ORBIT
from lume.studio.webgl_shaders import SHARED

_PATCH = """
const names=[''],frames=[]
const requestAnimationFrame=f=>frames.push(f)
const axes=basis(Math.PI/2,0),eye=[5,0,0],vp=matrix(axes,eye,1,1)

function sample(matId,rgb){
 const p=new Float32Array([0,-1,-1,0,1,-1,0,1,1,0,-1,-1,0,1,1,0,-1,1])
 const color=Array(6).fill([...rgb,255]).flat()
 const all=bounds()
 all.extend([0,-1,-1],[0,1,1])
 const parts=[{p,color,matId,layer:0,id:1}]
 const scene={all,house:all,parts,lights:[],paths:[]}
 const el=document.createElement('canvas'),ctx=el.getContext('2d')
 const card={el,ctx,article:el}
 const roof=matId===materials.standing_seam||matId===materials.ceramic_tile
 if(roof)orbit(card,scene)
 else prepare(scene).draw({vp,axes,eye,projection:'ortho'})
 function frame(){
  const pixels=new Uint8Array(128*128*4)
  gl.readPixels(16,16,128,128,gl.RGBA,gl.UNSIGNED_BYTE,pixels)
  return pixels
 }
 const pixels=frame()
 if(roof){
  for(const deltaY of [64,-64])el.dispatchEvent(new WheelEvent('wheel',{deltaY,ctrlKey:true}))
  frames.shift()()
 }
 const moving=frame()
 const changed=moving.reduce((n,x,i)=>n+(Math.abs(x-pixels[i])>1),0)
 const values=pixels.filter((_,i)=>i%4===1).sort()
 return [values[8192],values[15565]-values[819],changed]
}
const results=[sample(materials.timber_cladding,[26,29,32]),sample(materials.glass,[0,0,0]),
               sample(materials.ceramic_tile,[184,72,41]),sample(materials.standing_seam,[73,84,89])]
document.querySelector('output').textContent=JSON.stringify(results)
"""


def _scene(tmp_path):
    page = tmp_path / "finish.html"
    page.write_text(
        '<canvas width="160" height="160"></canvas><output></output><script>'
        "const mode='day',shadowSize=256,layers=[{checked:true}]\n"
        "const canvas=document.querySelector('canvas')\n"
        "const gl=canvas.getContext('webgl2',{alpha:false,antialias:false})\n"
        + SHARED
        + _ORBIT
        + _PATCH
        + "</script>"
    )
    return page


@pytest.fixture(scope="module")
def finishes(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("finish")
    browser = shutil.which("chromium") or shutil.which("google-chrome")
    if not browser:
        pytest.skip("Для проверки кадров WebGL требуется Chromium")
    page = _scene(tmp_path)
    result = subprocess.run(  # noqa: S603
        [
            browser,
            "--headless",
            "--no-sandbox",
            "--enable-unsafe-swiftshader",
            "--use-angle=swiftshader",
            "--disable-background-networking",
            f"--user-data-dir={tmp_path / 'profile'}",
            "--dump-dom",
            page.as_uri(),
        ],
        capture_output=True,
        text=True,
        timeout=90,
        check=True,
    )
    match = re.search(r"<output>(.+?)</output>", result.stdout)
    assert match, result.stderr
    return json.loads(match[1])


@pytest.mark.slow
def test_shadowed_timber_keeps_grain_and_glass_reflects_sky(finishes):
    (wood, grain, _), (glass, reflection, _) = finishes[:2]
    assert 20 <= wood <= 50 and grain >= 5, finishes
    assert 55 <= glass <= 140 and reflection >= 10, finishes


@pytest.mark.slow
def test_motion_keeps_roof_finish_at_same_viewpoint(finishes):
    for _, contrast, changed in finishes[2:]:
        assert contrast > 0 and changed == 0, finishes
