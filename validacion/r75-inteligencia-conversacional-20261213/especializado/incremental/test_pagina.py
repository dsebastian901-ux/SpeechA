"""Browser smoke check. Only fictional data is used to generate a test review."""
from pathlib import Path
import json
from playwright.sync_api import sync_playwright

here=Path(__file__).resolve().parent
raw=here.joinpath('revision.html').read_text()
fields=json.loads(here.joinpath('semillas.jsonl').read_text().splitlines()[0])['fields']
row=dict(key='test',text_sha256='test',theme='pagos',reasons=['prueba'],
         spans=[dict(start=0,end=5,quote='Hola.'),dict(start=6,end=23,quote='Soy el titular.')],
         proposals=[dict(index=0,fields=fields)])
data=dict(rows=[row,dict(row,key='second')],fields={k:[v] for k,v in fields.items()},
          guides=json.loads(here.joinpath('guias.json').read_text()))
html=raw.replace('/*DATA*/null',json.dumps(data))
with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/usr/bin/chromium')
    page=b.new_page()
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.set_content(html)
    page.locator('#who').fill('fiction')
    page.locator('#lines button').nth(1).click()
    page.locator('#confirm').click()
    page.locator('#audio').click()
    with page.expect_download(timeout=4000) as dl:
        page.locator('#save').click()
    output=dl.value.path()
    content=json.loads(output.read_text())
    assert [r['state'] for r in content['rows']]==['CORREGIDO','PENDIENTE_AUDIO']
    page=b.new_page()
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.set_content(html)
    page.locator('#resume').set_input_files(str(output))
    page.wait_for_function("document.querySelector('#progress').textContent==='2 de 2 atendidos'",timeout=5000)
    assert not errors
    b.close()
    print('OK')
