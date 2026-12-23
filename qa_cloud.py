"""Two isolated profiles against an in-memory Supabase HTTP stub, no external requests."""
import json, shutil
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

root='https://learn.example.test/'
api='https://example.supabase.co'
state={}
errors=[]
def respond(route):
    request=route.request
    if request.url==root:
        return route.fulfill(path=Path(__file__).with_name('index.html'),content_type='text/html')
    headers={'Access-Control-Allow-Origin':root[:-1],'Access-Control-Allow-Headers':'*','Access-Control-Allow-Methods':'GET, POST, PATCH, OPTIONS'}
    def send(obj,status=200):
        route.fulfill(json=obj,status=status,headers=headers)
    if request.method=='OPTIONS':return send({})
    assert request.url.startswith(api)
    assert request.headers['apikey']=='sb_publishable_demo'
    if '/auth/v1/token?' in request.url:
        return send(dict(user=dict(id='demo',email='a@example.org'),access_token='jwt',refresh_token='refresh',expires_in=3600))
    assert request.headers['authorization']=='Bearer jwt'
    if '/logout?' in request.url:return send({})
    assert '/rest/v1/myenglish_progress' in request.url
    if request.method=='POST' and state:return send({},409)
    if 'revision=eq.' in request.url and 'revision=eq.'+state['revision'] not in request.url:return send([])
    if request.method in ('POST','PATCH'):state.update(request.post_data_json)
    return send([state] if state else [])

with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=shutil.which('chromium'),args=['--no-sandbox'])
    def profile():
        t=browser.new_page(service_workers='block',viewport=dict(width=360,height=800))
        t.on('pageerror',lambda e:errors.append(str(e)))
        t.route('**/*',respond)
        t.goto(root)
        return t
    def login(t):
        t.click('#statsButton')
        t.click('#cloudSetup summary')
        for name,value in dict(url=api,key='sb_publishable_demo',email='a@example.org',password='demo').items():
            t.fill('#cloudForm input[name='+name+']',value)
        t.click('#cloudForm button')
    def synced(t):
        expect(t.locator('#cloudBadge')).to_contain_text('Синхронизировано',timeout=8000)
    a=profile()
    a.evaluate("setStage('go',2)")
    a.goto(root+'#reading/a1/gist')
    a.click('.reading .choices button')
    reading=a.evaluate('readHistory')
    assert len(reading)==1
    a.goto(root+'#home')
    login(a)
    synced(a)
    assert state['snapshot']['words']=={'go':3}
    b=profile()
    login(b)
    b.wait_for_function("known('go')",timeout=6000)
    synced(b)
    assert b.evaluate('readHistory')==reading
    b.context.set_offline(True)
    b.evaluate("setStage('be',1)")
    b.context.set_offline(False)
    synced(b)
    assert 'be' in state['snapshot']['words']
    a.reload()
    a.wait_for_function("stage('be')===1",timeout=6000)
    synced(a)
    a.context.set_offline(True)
    a.evaluate("setStage('go',1)")
    b.evaluate("setStage('go',0)")
    synced(b)
    a.context.set_offline(False)
    a.click('#statsButton')
    expect(a.locator('#cloudChoice')).to_be_visible()
    assert 'go' not in state['snapshot']['words']
    a.once('dialog',lambda d:d.accept())
    a.click('#pushCloud')
    synced(a)
    assert state['snapshot']['words']['go']==0
    a.click('#cloudLogout')
    expect(a.locator('#cloudActions')).to_be_hidden()
    assert a.evaluate("!localStorage.getItem('myEnglish.cloud.session.v1')&&stage('go')===1")
    assert not errors,errors
    browser.close()
    print('Cloud login, transfer, offline writes, conflict and logout OK')

# Test the actual service worker against a local static site.
import threading
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
class Static(SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
server=ThreadingHTTPServer(('127.0.0.1',0),Static)
threading.Thread(target=server.serve_forever,daemon=True).start()
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'),args=['--no-sandbox'])
    t=b.new_page()
    t.goto('http://localhost:%s/'%server.server_port)
    t.wait_for_function("!!navigator.serviceWorker.controller",timeout=8000)
    t.context.set_offline(True)
    t.reload()
    t.click('#home')
    t.click('.decks .deck:last-child')
    expect(t.locator('.word')).to_have_text('go')
    b.close()
    print('Offline reload OK')
server.shutdown()
