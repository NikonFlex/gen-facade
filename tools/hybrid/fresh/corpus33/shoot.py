"""Photograph studio 3.1 projects with their gardens and a consistent house framing."""

import argparse
import base64
import hashlib
import io
import json
import re
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from urllib.parse import unquote

PREFIX = "studio/#gf25="
START = "if(studio)studio.start();else openExample();"
SIZE = (800, 600)
WORKERS = 2

# The two possible neighbours stand behind and to the right. Shoot from front left.
# Fit the house before adding the garden and use the studio orbit shadow resolution.
PHOTO = """
function frameHouse(home) {
 const az=-.48, lift=.36, radius=95, aspect=renderer.domElement.width/renderer.domElement.height;
 camera.position.set(Math.sin(az)*Math.cos(lift),Math.sin(lift),Math.cos(az)*Math.cos(lift));
 camera.position.multiplyScalar(radius);
 camera.lookAt(0,0,0);
 camera.updateMatrixWorld();
 home.updateMatrixWorld(true);
 const box=new T.Box3(),point=new T.Vector3(),matrix=new T.Matrix4();
 home.traverse(o=>{
  if(!o.isMesh||o.name==='neighbour')return;
  matrix.multiplyMatrices(camera.matrixWorldInverse,o.matrixWorld);
  const a=o.geometry.getAttribute('position');
  for(let i=0;i<a.count;i++)box.expandByPoint(point.fromBufferAttribute(a,i).applyMatrix4(matrix));
 });
 const {x,y}=box.getCenter(point),size=box.getSize(new T.Vector3());
 const r=Math.max(size.y,size.x/aspect)*.62;
 if(!Number.isFinite(r)||r<=0)throw Error('Empty frame');
 Object.assign(camera,{left:x-r*aspect,right:x+r*aspect,bottom:y-r,top:y+r});
 camera.updateProjectionMatrix();
}
function verifyHouse(h,row){
 const {width,depth,floors}=h.c;
 const applied=[...new Set((h.decor?.log??[]).filter(r=>r.status==='applied').map(r=>r.id))];
 const openings=h.walls.reduce((n,w)=>n+w.openings.length,0);
 for(const [k,v] of Object.entries({width,depth,floors,openings,applied})){
  if(JSON.stringify(row[k])!==JSON.stringify(v))throw Error(row.id+' · '+k+' differs');
 }
}
window.photograph=async ([row,width,height])=>{
 const project=restore25(lib.houses,row.href.slice(row.href.indexOf('#')));
 const h=generate(lib,project.input);
 verifyHouse(h,row);
 const yard=studio.prepare(h,project);
 if(!yard.land)throw Error(row.id+' · '+yard.error);
 const home=await model(T,h,{ground:false});
 renderer.setSize(width,height,false);
 sun.shadow.mapSize.set(1024,1024);
 frameHouse(home);
 home.add(yard.land);
 scene.add(home);
 try{
  const sky=modes21[h.decor?.effects.time??'day'];
  sky21.intensity=sky.ambient;
  sun.intensity=sky.sun;
  renderer.setClearColor(sky.sky,1);
  renderer.render(scene,camera);
  if(renderer.getContext().isContextLost())throw Error('WebGL context lost');
  const data=renderer.domElement.toDataURL('image/webp',.9);
  return {project:JSON.parse(JSON.stringify(project)),data};
 }finally{
  scene.remove(home);
  release(home);
 }
};
"""


def project(row):
    href = row["href"]
    if not href.startswith(PREFIX):
        raise ValueError(f"{row['id']} · studio link")
    raw = unquote(href[len(PREFIX) :])
    if "hash" in row and hashlib.sha256(raw.encode()).hexdigest() != row["hash"]:
        raise ValueError(f"{row['id']} · project hash")
    return json.loads(raw)


def check_rows(rows):
    seen, inputs = set(), set()
    for row in rows:
        key = row["id"]
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", key) or row["image"] != f"images/{key}.webp":
            raise ValueError(f"{key} · image")
        p = project(row)
        if p["version"] != "2.5" or p["input"]["floors"] != row["floors"]:
            raise ValueError(f"{key} · project")
        signature = json.dumps(p["input"], sort_keys=True)
        if key in seen or signature in inputs:
            raise ValueError(f"{key} · duplicate")
        seen.add(key)
        inputs.add(signature)


def decode(row, result):
    from PIL import Image

    if result["project"] != project(row):
        raise ValueError(f"{row['id']} · restored project")
    data = base64.b64decode(result["data"].split(",", 1)[1], validate=True)
    with Image.open(io.BytesIO(data)) as im:
        lo, hi = im.convert("L").getextrema()
        if im.format != "WEBP" or im.size != SIZE or lo == hi:
            raise ValueError(f"{row['id']} · empty or invalid frame")
    return data


def prepare(browser, root):
    html = (root / "studio/index.html").read_text()
    if html.count(START) != 1:
        raise ValueError("Expected the 3.1 studio")
    page = browser.new_page()
    page.route("**/*", lambda route: route.abort())
    page.set_content(html.replace(START, PHOTO))
    page.wait_for_function("() => !!window.photograph")
    return page


def batch(root, rows):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--enable-unsafe-swiftshader"])
        page = prepare(browser, root)
        hashes = []
        for row in rows:
            start = time.monotonic()
            data = decode(row, page.evaluate("window.photograph", [row, *SIZE]))
            hashes.append(hashlib.sha256(data).digest())
            with (root / row["image"]).open("xb") as target:
                target.write(data)
            print(row["id"], len(data), round(time.monotonic() - start, 3), flush=True)
        browser.close()
        return hashes


def render(root, rows):
    check_rows(rows)
    if not rows:
        raise ValueError("No projects")
    (root / "images").mkdir(exist_ok=True)
    if any((root / row["image"]).exists() for row in rows):
        raise FileExistsError("Use a new site for the next shoot")
    workers = min(WORKERS, len(rows))
    with ProcessPoolExecutor(max_workers=workers) as pool:
        jobs = [pool.submit(batch, root, rows[i::workers]) for i in range(workers)]
        hashes = {digest for job in jobs for digest in job.result()}
    if len(hashes) != len(rows):
        raise ValueError("Duplicate or missing frame")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    site = parser.parse_args().site.resolve()
    render(site, json.loads((site / "projects.json").read_bytes()))
