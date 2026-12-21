import {execFileSync} from 'node:child_process';
import {test,assert,lib,geometryOnly} from './gf21-fixtures.mjs';
import {pin21} from '../tools/hybrid/fresh/synth/core.mjs';
import * as editor from '../tools/hybrid/fresh/synth/editor21.mjs';

test('2.1 · правка с листа, фиксация, отказ и новая ветка истории',()=>{
 const base=geometryOnly(lib,{plan:'bar',width:12,depth:8,deck:'none',grade:0,composition:'balanced',floors:2,seed:23});
 const fixed=base.walls.map(w=>w.openings);
 const build=decor=>geometryOnly(lib,{...base.c,fixed,...(decor?{decor}:{})});
 const original={items:[5]},painted={...original,overrides:{5:{color:'#123456'}}};
 let house=build(original),history=editor.history21();
 function apply(action,decor){
  const next=editor.history21(history,action,house.c.decor,decor);
  house=build(next.decor);
  history=next;
  assert.deepEqual(house.walls.map(w=>w.openings),fixed);
 }
 apply('edit',painted);
 assert.ok(house.decor.parts.some(p=>p.id===5&&p.color==='#123456'));
 const locked={...painted,locks:pin21(house,5)};
 apply('edit',locked);
 apply('undo');
 assert.deepEqual(house.c.decor,painted);
 assert.throws(()=>apply('edit',{...locked,forbid:[5]}),/обязательна и запрещена/);
 apply('redo');
 assert.deepEqual(house.c.decor,locked);
 apply('undo');
 apply('undo');
 assert.deepEqual(house.c.decor,original);
 apply('edit',undefined);
 assert.equal(history.future.length,0);
 assert.ok(!Object.hasOwn(house.c,'decor'));
 apply('undo');
 assert.deepEqual(house.c.decor,original);
});

test('2.1 · смена цвета сохраняет порядок кандидатов и чужие настройки',()=>{
 const d={items:[9,5,6],overrides:{9:{scale:1.1}}};
 const changed=editor.change21(d,'items',5,{color:'#123456'});
 assert.deepEqual(changed.items,[9,5,6]);
 assert.deepEqual(changed.overrides,{9:{scale:1.1},5:{color:'#123456'}});
 assert.deepEqual(d,{items:[9,5,6],overrides:{9:{scale:1.1}}});
});

test('2.1 · Chromium, мышь и касание на листе',{skip:!process.env.GF21_STUDIO},()=>{
 execFileSync(process.env.GF21_PYTHON??'python3',['-B','-c',String.raw`
import json, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    browser = pw.chromium.launch(args=['--enable-unsafe-swiftshader','--renderer-process-limit=1'])
    for mobile in [False, True]:
        p = browser.new_page(viewport=dict(width=390 if mobile else 1280,height=844),
                             is_mobile=mobile,has_touch=mobile)
        errors = []
        p.on('pageerror',lambda error: errors.append(str(error)))
        p.set_default_timeout(45000)
        p.goto(Path(sys.argv[1]).resolve().as_uri())
        def settings():
            p.wait_for_selector('#svg:enabled')
            return json.loads(p.input_value('#code'))
        def pick():
            group = '#drawing [data-gf21^="gf21-5-"]'
            target = p.locator(group+' polygon').first
            (target.tap if mobile else target.click)()
            assert p.input_value('#part21') == '5'
            assert p.is_visible('#paint21')
            assert p.locator(group).count() == p.locator('#drawing .selected21').count() > 1
        settings()
        p.click('#decorDemo')
        original = settings()
        assert original['fixed']
        pick()
        assert settings() == original and p.is_disabled('#undo21')
        p.fill('#paint21','#123456')
        p.click('#items21')
        painted = settings()
        assert painted['fixed'] == original['fixed']
        assert painted['decor']['items'] == original['decor']['items']
        assert painted['decor']['overrides']['5']['color'] == '#123456'
        assert p.locator('#drawing .selected21 polygon[fill="#123456"]').count()
        p.select_option('#part21','9')
        pick()
        assert p.input_value('#paint21') == '#123456' and p.is_checked('#custom21')
        p.click('#lock21')
        locked = settings()
        assert locked['decor']['locks'][0]['id'] == 5
        assert p.is_disabled('#items21')
        p.click('#undo21')
        assert settings() == painted
        p.fill('#size21','2')
        p.click('#items21')
        assert 'Масштаб' in p.inner_text('#summary21')
        assert settings() == painted
        p.click('#redo21')
        assert settings() == locked and p.is_disabled('#items21')
        p.click('#undo21')
        assert settings() == painted
        p.click('#undo21')
        assert settings() == original
        p.click('#redo21')
        assert settings() == painted
        p.click('#remove21')
        assert settings()['fixed'] == original['fixed']
        assert p.is_disabled('#redo21') and not p.locator('#drawing .selected21').count()
        p.click('#undo21')
        assert settings() == painted
        p.click('#decorDemo')
        assert settings() == original and p.is_disabled('#undo21')
        assert not errors, errors
        print('Chromium OK',p.viewport_size)
        p.close()
    browser.close()
`,process.env.GF21_STUDIO],{stdio:'inherit'});
});
test('пустая история не меняет назначений',()=>{
 const decor={items:[9]};
 for(const op of ['undo','redo'])assert.deepEqual(editor.history21(editor.history21(),op,decor),{past:[],future:[],decor});
});
