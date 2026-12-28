"""Проверка фактических пикселей на теневой стене без прямого солнца."""

import json
import re
import shutil
import subprocess

import pytest

from lume.studio.webgl_shaders import SHARED

_PATCH = """
const gl=canvas.getContext('webgl2',{alpha:false,antialias:false})
const axes=basis(Math.PI/2,0),eye=[5,0,0],vp=matrix(axes,eye,1,1)
const prepare=engine(gl)
function sample(matId,rgb){
 const p=new Float32Array([0,-1,-1,0,1,-1,0,1,1,0,-1,-1,0,1,1,0,-1,1])
 const color=Array(6).fill([...rgb,255]).flat()
 const all=bounds()
 all.extend([0,-1,-1],[0,1,1])
 const parts=[{p,color,matId,layer:0,id:1}]
 const view=prepare({all,house:all,parts,lights:[],paths:[]})
 view.draw({vp,axes,eye,projection:'ortho'},false)
 const pixels=new Uint8Array(128*128*4)
 gl.readPixels(16,16,128,128,gl.RGBA,gl.UNSIGNED_BYTE,pixels)
 const values=pixels.filter((_,i)=>i%4===1).sort()
 return [values[8192],values[15565]-values[819]]
}
const results=[sample(materials.timber_cladding,[26,29,32]),sample(materials.glass,[0,0,0])]
document.querySelector('output').textContent=JSON.stringify(results)
"""


@pytest.mark.slow
def test_shadowed_timber_keeps_grain_and_glass_reflects_sky(tmp_path):
    browser = shutil.which("chromium") or shutil.which("google-chrome")
    if not browser:
        pytest.skip("Для проверки кадров WebGL требуется Chromium")
    page = tmp_path / "finish.html"
    page.write_text(
        '<canvas width="160" height="160"></canvas><output></output><script>'
        "const mode='day',shadowSize=256,layers=[{checked:true}]\n"
        "const canvas=document.querySelector('canvas')\n" + SHARED + _PATCH + "</script>"
    )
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
    (wood, grain), (glass, reflection) = json.loads(match[1])
    assert 20 <= wood <= 50 and grain >= 5, match[1]
    assert 55 <= glass <= 140 and reflection >= 10, match[1]
