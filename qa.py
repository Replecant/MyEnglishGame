"""Run with Python, Playwright and Chromium. All state is isolated."""
import json, re, shutil, threading
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

source = Path(__file__).with_name('index.html').read_text()
# Linguistic regression checks on rendered English, independently of button clicks.
# British spelling in the course. The keys below describe the two reviewed
# constructions per B/C lesson. No stemming of the displayed answer itself.
def check_language(bank, units):
    from collections import Counter
    import html
    def form(verb):
        irregular={'write':('wrote','written'),'rewrite':('rewrote','rewritten'),
                   'read':('read','read'),'draw':('drew','drawn'),'sew':('sewed','sewn'),
                   'build':('built','built'),'give':('gave','given'),'shoot':('shot','shot')}
        stem=verb+verb[-1] if verb in {'label','scan','plan','trim','submit'} else verb
        ing=stem.removesuffix('e')+'ing'
        ending_y=re.search('[^aeiou]y$',verb)
        past=stem[:-1]+'ied' if ending_y else stem+('d' if stem.endswith('e') else 'ed')
        third=verb[:-1]+'ies' if ending_y else verb+('es' if verb.endswith(('s','sh','ch','x','z')) else 's')
        past,part=irregular.get(verb,(past,past))
        return {'*':verb,'^':past,'%':part,'+':ing,'$':third}
    # The lexical entry identifies the infinitive and object only.
    lex={}
    def register(v,noun):
        lex.setdefault(noun,set()).add(v)
    for line in source.split('const contexts=`Mia ')[1].split('`')[0].splitlines():
        v,_,_,_,obj=line.split()[-5:]
        register(v,obj)
    packs=source.split('const documents=[')[1].split('const special=')[0]
    for entry in re.findall("'([a-z]+ [a-z]+)'",packs):
        register(*entry.split())
    for noun in re.findall("'([a-z]+)'",packs):
        register('review',noun)
    reviewed="""$|is +;^|has %;has been +|has already %;was +|rang;had already %|had not %
will|is going to;will be +|Will;will have %|have %;used to|use to;+|+
*|was able to;has to|have to;mustn’t|don’t have to;might|can’t;*|not *
$|will *;would *|were;had %|would have %;$|has %;during|while
would *|had %;# ^|whether;to *|not to *;didn’t you|have we;is %|was %
who|which;to *|+;on|for;because of|Although;and|nor
had been +|had %;*|used to be;have been +|will # have;was going to|would *;to *|to *
must have %|can’t have %;needn’t have %|didn’t need to *;could have %|should have %;allowed to|to *;to *|that
had %|would be;were|would have %;unless|that;Even if|case;could|had %
*|*;*|+;to *|+;to be +|to have %;having %|not having %
%|%;was given|to;is reported|to have %;+|%;to|to
who|Was it;much|slightly;to *|so;ourselves|each other;Nevertheless|As a result
has # %|does # *;when|than;did we leave|did # *;did # *|was # able;should you|must we
Had # %|not %;Were # to|not to *;Should # need|be unable;*|^;^|to *
that|that;What|from +;*|*;to do|was;+|+
+|+;%|having %;Asked|been told;saving|leaving;asked|warned
of|to;+|to *;*|be %;have been %|have been %;is being %|was being %
did|haven’t;do so|did so;having to|of the fact that;Whereas|Unlike;#’s|of +
may well|must;should|ought to;wouldn’t|is willing to;might as well|may well;to *|to have %
not for|not been for;But for|would have refused;condition that|unless;were|had already %;would stop|could
not *|not be %;had %|be allowed;forget|need;is to|to be %;to have %|have been %
did # realise|do they know;tired was #|was the pressure;did # *|we also received;though I was|as # might;what|what
as|than;as|that;Whether|Be it;the harder|The more;anything|at all
have|have;so|not;%|+;having %|having been %;It|It""".replace('\n',';').split(';')
    assert len(reviewed)==120
    names=set(re.findall(r'^([A-Z][a-z]+) [a-z]+ [a-z]+ [a-z]+ [a-z]+ing [a-z]+$',source,re.M))|{'Mia','Leo'}
    verbs={v:form(v) for vs in lex.values() for v in vs}
    def valid(text,model):
        actors=names.intersection(re.findall(r'[A-Z][a-z]+',text))
        for obj in re.findall(r'\bthe ([a-z]+)',text.lower()):
            for verb in lex.get(obj,()):
                values={**verbs[verb],'@':'the '+obj,'#':next(iter(actors),'')}
                expected=''.join(values.get(char,char) for char in model)
                if expected[0].upper()+expected[1:]==text:return True
        return False
    def be(subject,past=False):
        plural=re.match(r'(you|we|they|these|my cousins|the (twins|girls|boys|tickets|dogs|shops)|our friends|my parents|mia and leo)\b',subject.lower())
        if past:return 'were' if plural else 'was'
        return 'are' if plural else 'am' if re.match(r'I\b',subject) else 'is'
    counts=Counter()
    for topic,(key,rows) in enumerate(bank.items(),1):
        for j,(q,opts,why,*extras) in enumerate(rows):
            ref=(key,j+1,q)
            a=opts[0]
            sentence=extras[0]['solution'] if extras else q.replace('~','' if a=='—' else a).strip()
            assert not re.search(r'\.\.|  |[~@#$^%*+]|\b(scaned|scaning|planed|submiting|submited|studing|copyed)\b',sentence),ref
            assert re.search('[а-яё]',why,re.I) and len(set(o.casefold() for o in opts))==len(opts),ref
            counts['items']+=1
            if extras:
                task=extras[0]
                level,num=key.split('-')
                side=j%2
                lesson=units[level]['topics'][int(num)-1]
                cue,left,options,right,_,reason,_=lesson[4+side]
                reviewed_key=reviewed[topic-41].split('|')[side]
                assert why==reason and valid(sentence,left+reviewed_key+right),(ref,sentence)
                before,after=q.split('~')
                assert sentence.startswith(before) and sentence.endswith(after),ref
                word=sentence[len(before):len(sentence)-len(after)]
                assert word and not word.startswith(' '),ref
                if task.get('lang')=='ru':
                    assert task['display']==q.replace('~','<b>'+word+'</b>') and a==cue and opts[1]==lesson[5-side][0],ref
                else:
                    assert a==(sentence if task.get('wide') else word),ref
                    if '<del>' in task.get('display',''):
                        wrong=html.unescape(re.search('<del>(.*?)</del>',task['display'])[1])
                        assert wrong not in opts and task['display']==q.replace('~','<del>'+wrong+'</del>'),ref
                        assert not valid(q.replace('~',wrong),left+reviewed_key+right),ref
                    for other in opts[1:]:
                        attempt=other if task.get('wide') else q.replace('~',other)
                        assert not valid(attempt,left+reviewed_key+right),ref
                counts['advanced']+=1
                continue
            if topic in (1,17):
                assert a.lower()==be(q.removeprefix('~ '),topic==17),ref
            if topic==3 and j>=10:
                assert a==dict(I='My',You='Your',He='His',She='Her',They='Their',We='Our')[q.split()[0]],ref
            if topic in (4,11,13) and a in ('a','an'):
                noun=q.split('~ ')[1].split()[0].strip('.?')
                assert (a=='an')==(noun=='hour' or (noun[0] in 'aeiou' and noun!='useful')),ref
            if topic==5 and j>=10:
                assert a=={(True,True):'These',(True,False):'This',(False,True):'Those',(False,False):'That'}['рядом' in q,' are ' in q],ref
            if topic==9 and a.lower() in ('is','am','are'):
                assert a.lower()==be(q.removeprefix('~ ').removeprefix("What ~ ")),ref
            if topic==12:
                obj=q.split('~ ')[1].removeprefix('there ')
                assert a.lower()==('are' if re.match(r'(two|many|three|no tickets|any eggs)',obj) else 'is'),ref
            if topic==13 and 'milk' in q:assert 'один предмет' not in q,ref
            if topic==21 and a.lower() in ('has','have'):
                assert a.lower()==('has' if be(q.removeprefix('~ '))=='is' else 'have'),ref
            if topic==22:
                assert a.startswith(('has ','have '))==('so far' in q),ref
            if topic==24:assert a==('use to' if 'Did ' in q or 'didn’t' in q else 'used to'),ref
            if topic==26:assert re.search(r'\b(am|are|is)\b.*\bing\b|\b(am|are|is)\b.*\w+ing\b',sentence,re.I),ref
            if topic==33:
                assert a.startswith('to ')==bool(re.search(r'(decided|wants|hope|plan|need) ~',q)),ref
            if topic==35:
                plural=q.startswith('These ') or bool(re.match(r'The \w+s ~',q))
                assert a==(('were' if plural else 'was') if 'last year' in q else ('are' if plural else 'is')),ref
            if topic==36:
                assert a==why.rstrip('.').split(', ')[-2 if 'than' in q else -1],ref
            if topic in (37,38) and a not in ('enough',) and not a.endswith(' enough'):
                noun=q.split('~ ')[1].split()[0].strip('?.')
                mass=noun in 'water money rice milk salt bread sugar time luggage furniture information advice homework traffic flour oil sand juice coffee cheese butter rain snow honey tea'.split()
                assert mass==(a in ('much','a little','too much')),ref
            if topic==40:
                assert a.startswith('Neither')==bool(re.search('n’t| not ',q)),ref
            counts['elementary']+=1
    assert counts==dict(items=8000,advanced=6000,elementary=2000)
    print('Language checks OK',dict(counts))

class App(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != '/':
            self.send_response(204)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header('Content-Type','text/html; charset=utf-8')
        self.end_headers()
        try:
            self.wfile.write(source.encode())
        except (BrokenPipeError, ConnectionResetError):
            pass  # A navigation may cancel an outstanding local request.
    def log_message(self,*args): pass

server=ThreadingHTTPServer(('127.0.0.1',0),App)
threading.Thread(target=server.serve_forever,daemon=True).start()
root='http://127.0.0.1:%d/' % server.server_port
errors=[]
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=shutil.which('chromium'),args=['--no-sandbox'])
 def page(seed=True):
    t=b.new_page(viewport={'width':360,'height':800},timezone_id='UTC')
    if seed:
     cards=[dict(en=en,front=en,ipa=ipa,ru=ru,example=example,tr=tr) for en,ipa,ru,example,tr in
            (line.split('|') for line in source.split('const words=`')[1].split('`')[0].splitlines())]
     t.add_init_script("try{if(!localStorage.getItem('myEnglish.cards.v1'))localStorage.setItem('myEnglish.cards.v1',"+json.dumps(json.dumps(cards))+")}catch{}")
    t.set_default_timeout(3000)
    t.on('pageerror',lambda e:errors.append(str(e)))
    return t
 # Reading comprehension has an independent bank, history and error category.
 t=page(False)
 t.goto(root)
 t.click('#readButton')
 t.click('[data-readlevel=b2]')
 t.click('[data-readkind=irony]')
 expect(t.locator('.reading .tag')).to_contain_text('Ирония')
 assert t.evaluate("""()=>{
 const q=readBank.find(x=>x.kind==='irony'&&x.story.text===$('.readText').textContent)
 if(!q||!$('#readReview').hidden||$('.readText mark'))return false
 ;[...trainer.querySelectorAll('.choices button')].find(b=>b.textContent!==q.answer).click()
 return !!$('.readText mark')&&$('#readReview').textContent.includes(q.story.tr)&&!mistakeRows('grammar',false).length
 }""")
 t.click('#readPicker summary')
 t.locator('#readPicker button').first.click()
 assert t.input_value('#cardForm [name=front]')
 t.click('#cancelCard')
 t.click('#readAdd')
 t.click('#cardForm .primary')
 expect(t.locator('#readAdd')).to_be_disabled()
 t.reload()
 assert t.evaluate("readHistory.length===1&&decks[0].length===1&&mistakeRows('reading',false).length===1")
 t.goto(root+'#mistakes/reading')
 t.click('#practiceErrors')
 t.evaluate("""()=>{
 const q=readBank[readHistory[0]]
 ;[...trainer.querySelectorAll('.choices button')].find(b=>b.textContent===q.answer).click()
 $('#next').click()
 }""")
 expect(t.locator('#returnErrors')).to_be_visible()
 assert t.evaluate("""()=>{
 const saved=currentProgress()
 validateProgress(saved)
 for(const level of readLevels){
  readHistory=[]
  for(let i=0;i<10;i++)readHistory.push(...readingQueue(level,'mix').map(q=>q.n))
  if(new Set(readHistory).size!==100)throw Error(level+' repeat')
 }
 readHistory=saved.reading
 if(!mistakeRows('reading',true).length||saved.reading.length!==1)return false
 const old={...saved}
 delete old.reading
 validateProgress(old)
 replaceProgress(saved)
 return readBank.length===600&&new Set(passages.map(s=>s.text)).size===120&&readLevels.every(l=>{
  if(readingPool(l,'mix').length!==100)return false
  for(const kind of Object.keys(readKinds)){
   if(!readingPool(l,kind).length&&kind==='irony'&&['a1','a2','b1'].includes(l))continue
   const batch=readingQueue(l,kind)
   if(batch.length!==10||new Set(batch.map(q=>q.i)).size!==10)return false
  }
  return true
 })
 }""")
 t.set_viewport_size(dict(width=320,height=730))
 assert t.evaluate("""()=>{
 for(const q of readBank){
  const s=q.story
  if(!s.who||!s.whoRu||!s.reaction||!s.text.includes(s.reaction)||!s.text.includes(s.clue))throw Error(q.n+' evidence')
  if(!s.text.toLowerCase().includes(s.word.toLowerCase())||!s.why||!s.clue||!s.tr||s.text.length>400||s.tr.length>400)throw Error(q.n+' passage')
  const group=passages.slice(q.i-q.i%5,q.i-q.i%5+5)
  if(new Set(group.map(x=>x.answers[q.kind])).size!==5)throw Error(q.n+' alternatives')
  readingRound([q])
  const opts=[...trainer.querySelectorAll('.choices button')]
  if(q.kind==='mood'&&(!$('.reading .prompt').textContent.includes(s.who)||!$('.readHint').textContent.includes(s.whoRu)))throw Error(q.n+' target')
  if(opts.length!==4||opts.some(b=>!b.textContent||b.textContent==='undefined'))throw Error(q.n+' choices')
  opts.find(b=>b.textContent===q.answer).click()
  if(q.kind==='vocab'&&$('.readText b')?.textContent.toLowerCase()!==s.word.toLowerCase())throw Error(q.n+' highlight')
  if(!$('.choices .correct')||$('.readText mark').textContent!==(q.kind==='mood'?s.reaction:s.clue)||!$('#readReview').textContent.includes(s.tr)||document.documentElement.scrollWidth>innerWidth)throw Error(q.n+' answer')
 }
 validateProgress(currentProgress())
 return readHistory.length===600
 }""")
 # Each prompt can draw any three of four alternatives. Force the omitted one
 # to rotate and select every available distractor, including the fourth.
 assert t.evaluate("""()=>{
 const choose=readChoices
 let wrong=0
 try{
  for(const q of readBank){
   const set=passages.slice(q.i-q.i%5,q.i-q.i%5+5).filter(s=>s!==q.story)
   for(let i=0;i<4;i++){
    const other=set[i]
    readChoices=()=>[other,q.story,set[(i+1)%4],set[(i+2)%4]]
    readingRound([q])
    const btn=$('.reading .choices button')
    if(btn.textContent!==other.answers[q.kind]||btn.textContent===q.answer)throw Error(q.n+' alternate')
    btn.click()
    const key=JSON.stringify(['reading',q.story.level,q.n])
    if(!btn.classList.contains('incorrect')||$('.choices .correct').textContent!==q.answer||
       !$('#readReview').textContent.includes(q.story.why)||$('#readReview').textContent.includes('undefined')||
       !resolveMistake(key)||mistakeBook.get(key)?.typed!==btn.textContent)throw Error(q.n+' feedback')
    wrong++
   }
  }
 }finally{readChoices=choose}
 validateProgress(currentProgress())
 return wrong
 }""")==2400
 print('All 2400 possible reading distractors OK')
 assert not errors,errors
 t.close()
 print('Reading: 600 tasks, cards, errors, history, 6 levels OK')
 t=page(False)
 t.goto(root+'#training')
 t.click('#trainArticles')
 expect(t.locator('h1')).to_have_text('Артикли')
 t.click('#flagQuestion')
 t.click('#flagForm .primary')
 t.evaluate("""()=>{
 const n=quizHistory.get('lesson/articles')[0]
 const options=[...trainer.querySelectorAll('.choices button')]
 options.find(b=>b.textContent!==articleBank[n][1][0]).click()
 validateProgress(currentProgress())
 }""")
 t.reload()
 assert t.evaluate("""()=>{
 const seen=quizHistory.get('lesson/articles')
 if(seen.length!==2||seen[0]===seen[1]||reports.size!==1||mistakeBook.size!==1)return false
 const key=[...mistakeBook.keys()][0]
 resolveMistake(key).run(()=>{})
 const pick=answer=>[...trainer.querySelectorAll('.choices button')].find(b=>b.textContent===answer).click()
 pick(articleBank[seen[0]][1][0])
 if(!mistakeBook.get(key).fixed||$('.quiz .tag span').textContent!=='Артикли')return false
 if(articleBank.length!==120||new Set(articleBank.map(q=>q[0])).size!==120)return false
 quizHistory.delete('lesson/articles')
 const used=new Set()
 for(let round=0;round<12;round++){
  const queue=quizQueue('articles')
  if(queue.length!==10||new Set(queue.map(x=>x.question[1][0])).size!==4)return false
  startGrammar('articles',queue)
  for(const {n,question:[text,options,why,task]} of queue){
   if(used.has(n)||text.split('~').length!==2||new Set(options).size!==4||!why||task.notes.length!==3||task.notes.some(s=>!s))return false
   if(options[0]!==['a','an','the','—'][Math.floor(n/30)])return false
   used.add(n)
   pick(options[0])
   if(!$('#feedback.correct')||$('.solution').textContent!==task.solution||task.solution.includes('~')||task.solution.includes('  '))return false
   $('#next').click()
  }
 }
 validateProgress(currentProgress())
 return used.size===120
 }""")
 # Match reviewed English phrases independently of the bank order and scoring code.
 article_keys={
  'a':"""flight attendant|firefighter|professional dancer|bus driver|veterinary nurse
pencil|volunteer|cardboard box|good hotel|number
university|useful app|European capital|unique name|unicorn
one-way ticket|one-eyed kitten|one-sentence summary|one-storey house|one-day trip
week|minute|month|day|year
lovely surprise|strange thing|brilliant idea|beautiful evening|terrible day""",
  'an':"""architect|electrician|astronaut|opera singer|accountant
odd number|example|extra chair|alternative route|animal
hour and a half|honest opinion|honour|hour.|honest person
IT consultant|MBA|MRI scan|SMS|MP3 file
amazing view|unusual colour|exciting match|awful mistake|incredible story
eight-week trial|eleven-word sentence|eighty-page report|eight-digit code|eighteen-year-old""",
  'the':"""lamp|dog|boat|key|salad
longest river|youngest|most difficult one|highest point|fastest runner
first month|third letter|fourth planet|second month|twelfth month
Thames|Atlantic Ocean|North Sea|Alps|Danube
Netherlands|United Kingdom|Philippines|United States|United Arab Emirates
only key|same day|only passenger|same thing|same street""",
  '—':"""cats|elephants|whales|bicycles|bats
water|oxygen|happiness|ice|sunlight
Portuguese|Japanese|mathematics|chemistry|Italian
Lisbon|Tokyo|Africa|Mount Everest|Lake Geneva
bus?|ferry|rail|bike|plane
chess|tennis|football|volleyball|badminton"""
 }
 anchors={anchor:answer for answer,group in article_keys.items() for anchor in group.replace('\n','|').split('|')}
 expected=[]
 for prompt,choices,why,task in t.evaluate('articleBank'):
  before,after=prompt.split(' ~ ')
  matches=[k for k in anchors if after.startswith(k)]
  assert len(matches)==1,(prompt,matches)
  answer=anchors.pop(matches[0])
  solution=' '.join([before,after] if answer=='—' else [before,answer,after])
  assert choices[0]==answer and task['solution']==solution,prompt
  assert all(note and not re.search(r'[{}~]|undefined',note) for note in [why,*task['notes']])
  expected.append([answer,solution])
 assert not anchors
 assert t.evaluate("""expected=>{
  let checked=0
  for(const [n,[answer,solution]] of expected.entries()){
   for(const option of ['a','an','the','—']){
    startGrammar('articles',[{id:'articles',n,question:articleBank[n]}],true)
    const btn=[...trainer.querySelectorAll('.choices button')].find(b=>b.textContent===option)
    btn.click()
    if(!btn.classList.contains(option===answer?'correct':'incorrect')||$('.solution').textContent!==solution||
       $('#answerGuide').hidden||document.querySelectorAll('#answerGuide p').length!==4)throw Error(n+' '+option)
    checked++
   }
  }
  return checked
 }""",expected)==480
 print('Article language keys and 480 selections OK')
 t.evaluate("startGrammar('articles',quizQueue('articles').slice(0,1))")
 t.click('.quiz .choices button')
 t.click('#next')
 t.click('#articleRule')
 expect(t.locator('h1')).to_have_text('Артикли')
 expect(t.locator('#grammar')).to_be_visible()
 t.goto(root+'#articles')
 expect(t.locator('.quiz .tag')).to_contain_text('1 / 10')
 t.click('#back')
 expect(t.locator('#trainArticles')).to_be_visible()
 assert not errors,errors
 t.close()
 print('120 article questions, rotation, reports, mistakes and backup OK')
 # Close the tab without exporting. Open another tab in the same browser profile.
 t=b.new_context().new_page()
 t.goto(root+'#verbs')
 t.evaluate("""()=>{
 const set=Storage.prototype.setItem
 Storage.prototype.setItem=function(k,v){
  if(k===progressKey)throw Error('quota')
  set.call(this,k,v)
 }
 window.enableWrites=()=>{Storage.prototype.setItem=set}
 }""")
 t.click('[data-level="1"]')
 t.click('[data-level="2"]')
 expect(t.locator('#storageNote')).to_be_visible()
 t.evaluate('enableWrites()')
 t.wait_for_function("pendingWrites.size===0",timeout=7500)
 expect(t.locator('#storageNote')).to_be_hidden()
 t.goto(root+'#exam/a1')
 t.click('#examForm .choices button')
 t.click('#examForm .primary')
 draft=t.evaluate("examState.drafts.a1")
 assert len(draft['values'])==1
 t.evaluate('validateProgress(currentProgress())')
 other=t.context.new_page()
 t.close()
 other.goto(root)
 expect(other.locator('#saveState')).to_contain_text('Сохранено в браузере')
 assert other.evaluate("known(decks[1][0].en)")
 other.click('#examButton')
 expect(other.locator('[data-exam=a1]')).to_contain_text('Продолжить · 2/20')
 other.click('[data-exam=a1]')
 expect(other.locator('#examForm progress')).to_have_attribute('value','1')
 assert other.evaluate('examState.drafts.a1')==draft
 other.reload()
 assert other.evaluate('examState.drafts.a1')==draft
 other.goto(root+'#question-words')
 other.click('#trainer .choices button')
 other.evaluate('validateProgress(currentProgress())')
 other.goto(root+'#translate/b2/ru')
 other.fill('#written','Другой вариант')
 other.click('#verifySentence')
 assert other.evaluate('Object.values(JSON.parse(localStorage.getItem(scheduleKey))).some(x=>x.misses===1&&x.due===calendarDay())')
 other.click('#acceptSentence')
 assert other.evaluate('Object.entries(JSON.parse(localStorage.getItem(scheduleKey))).some(([key,x])=>key.startsWith("grammar/b2")&&x.misses===0&&x.due===calendarDay()+1)')
 other.close()
 print('Autosave, retry, reopen and exam continuation OK')
 # Personal cards in a fresh profile, with literal HTML and punctuation.
 t=page(False)
 t.goto(root+'#training')
 t.click('#trainPopular')
 t.click('#trainer a[href="#popular"]')
 assert t.evaluate('decks[0].length')==0
 t.click('#addCard')
 t.fill('[name=front]','<b>go</b> (')
 t.fill('[name=ru]','идти, ехать')
 t.fill('[name=example]','<img src=x> & hello')
 t.click('#cardForm .primary')
 expect(t.locator('article .word')).to_have_text('<b>go</b> (')
 assert not t.locator('article img, article b').count()
 t.click('#save')
 t.click('#repeatCards')
 expect(t.locator('#answerCard')).to_be_hidden()
 t.click('#reveal')
 t.click('[data-grade="0"]')
 t.click('#reveal')
 t.click('[data-grade="3"]')
 t.goto(root+'#popular')
 t.click('#editCard')
 t.fill('[name=front]','go')
 t.click('#cardForm .primary')
 t.reload()
 assert t.evaluate("""()=>{
  const c=decks[0][0]
  return c.front==='go'&&c.en!=='go'&&known(c.en)&&!known('go')&&saved.has(c.en)&&
    !dueCards().length&&eligible().length===1&&accepts(c,2,'ехать',0)
 }""")
 t.goto(root+'#training')
 t.click('#trainPopular')
 t.click('[data-kind="2"]')
 expect(t.locator('#trainer .prompt')).to_have_text('go')
 t.fill('#trainer input','тест')
 t.click('#trainer form button')
 expected=t.evaluate('currentProgress()')
 assert len(expected['mistakes'])==1
 t.goto(root+'#popular')
 t.once('dialog',lambda d:d.accept())
 t.click('#deleteCard')
 t.reload()
 assert t.evaluate('!decks[0].length&&!saved.size&&!learning.size&&!reviewSchedule.size&&!mistakeBook.size')
 t.evaluate('p=>replaceProgress(p)',expected)
 t.reload()
 assert t.evaluate('currentProgress()')==expected
 t.goto(root+'#training')
 t.click('#trainPopular')
 t.click('#openRecall')
 t.click('#reveal')
 t.click('[data-grade="1"]')
 assert t.evaluate("reviewSchedule.get('word/'+decks[0][0].en).due===calendarDay()+1")
 t.evaluate("""()=>{const old=currentProgress();delete old.cards
 old.words={journey:1};old.favorites=[];old.mistakes={};old.intervals={}
 replaceProgress(old);localStorage.removeItem(personalKey)}""")
 t.reload()
 assert t.evaluate("decks[0].length===1&&decks[0][0].front==='journey'&&stage('journey')===1")
 t.close()
 assert not errors,errors
 print('Personal deck, recall, edit, deletion, backup and migration OK')
 t=page()
 t.goto(root)
 t.set_default_timeout(2500)
 # Reviewed reference keys, stored separately from the app's scoring code.
 passage_keys = """has|go|at|are|some|looking|an|him|doesn’t|take
moved|is|His|doesn’t|balls|are|us|run|in|to
a|at|are|plays|can’t|were|made|coming|me|smiles
flew|were waiting|smaller|taken|to|who|found|to pay|tied|will recognise
to drive|was opened|safer|to try|who|to ride|cycling|saved|meeting|will buy
opened|be|were turned|walking|better|to listen|to join|much|played|would practise
have been collecting|sent|had closed|to work|he had found|had been tucked|whose|would never have seen|for|will be displayed
was packing|who|to cover|having|had gone|walking|there was|to get|would do|see
will be sailing|have spent|which|disturbing|not to leave|gets|haven’t we|counted|will be compared|sharing
had been working|about|have come|checked|had tested|waiting|have ordered|move|would still be|to attract
climbing|seeing|had missed|continue|that|to have reached|given|have spent|had packed|is
due|inspected|worse|supporting|have fallen|having ignored|explain|would be|rehearsing|are completed
did we discover|were|Having examined|were we to touch|that|Had|be photographed|than|was|has a discovery caused
did the hearing begin|be recorded|Asked|of|having signed|that|have been spotted|Were|kept|Should
has a proposal divided|built|leaving|did residents realise|took|be preserved|so|Had|being repaired|may pedestrians cross
did the auctioneer suspect|have been sold|was|But|be removed|having been lifted|as|as|could he produce|whether
addressed|was|overhear|be taken|Had|the clearer|did the dates match|as|called|is
having retired|had they done|though|that|had seen|be released|so|to|Were|did the man reveal""".splitlines()
 short_keys = """are|an|These|live|is playing|at|between|drive|Are|flew|am|his|children|Does|watering|some|were|sent|lock|going
ridden|sold|rang|to rent|begun|will be|must not|to become|were made|who|lost|were|had|will|owned|should|repairing|safer|much|to
is travelling|have read|have been cleaning|was changing|will be flying|will have completed|wearing|managed|must|were|left|used|better|lands|caught|to|don't|dug|mentioning|for
had been digging|have been teaching|about|have rained|needn’t have bought|would be living|goes|would|repeat|locking|to|given|repaired|left|marked|written|unless|so|that|other
have I seen|than|did we learn|should the stove be left|Had|did not use|took|that|be counted|have been detected|when|Should|Were|is|did|Having|Seen|flooding|of|being
to be expected|would not|might|for|had seen|not be|overhear|have met|did they realise|was|not|had|be|are|was|as|the|had|not|withdrawn""".splitlines()
 assert t.evaluate("examTexts.map(s=>s.items.map(q=>q.answer).join('|'))")==passage_keys
 assert t.evaluate("Object.values(examBank).map(a=>a.filter(q=>q.type!=='order').map(q=>q.answer).join('|'))")==short_keys
 assert t.evaluate("""()=>examItems.every(q=>q.type==='order'?
   q.parts.length===4&&/^[A-Z]/.test(q.answer)&&/[.?!]$/.test(q.answer):
   q.text.split('___').length===2&&new Set([q.answer,...q.options].map(sentenceKey)).size===q.options.length+1)""")
 assert t.evaluate("""()=>examTexts.every(s=>s.items.every(q=>{
  const line=q.text.replace('___',q.answer)
  return s.paragraphs.some(p=>p.replace(/\\[([^|]+)[^\\]]*\\]/g,'$1').includes(line))
 }))""")
 print('Reviewed exam keys and contexts OK')
 assert t.evaluate('''()=>examAnswerKey("Don’t")===examAnswerKey("don't")&&examAnswerKey("do not")!==examAnswerKey("don't")''')
 t.click('#examButton')
 expect(t.locator('.examCard')).to_have_count(7)
 t.click('[data-exam=a1]')
 t.wait_for_selector('#examForm')
 t.click('#back')
 expect(t.locator('.examCard .earned')).to_have_count(0)
 t.set_viewport_size(dict(width=320,height=740))
 assert t.evaluate("""()=>{
  const all=examItems
  const byKey=new Map(all.map(q=>[q.key,q]))
  if(byKey.size!==360)throw Error('size')
  function take(id,fail=false){
   runExam(id)
   const used=[]
   for(let pos=0;pos<20;pos++){
    const q=byKey.get(examState.seen.at(-1))
    used.push(q)
    const form=$('#examForm')
    if(!form||document.documentElement.scrollWidth>innerWidth)throw Error(q.key+' width')
    if(pos<10&&(!q.story||q.story!==used[0].story||!form.querySelector('.passage mark'))||pos>=10&&q.story)throw Error('context')
    const next=form.querySelector('.primary')
    if(!next.disabled)throw Error('skip')
    if(q.type==='write'){
     const field=form.querySelector('input')
     field.value=fail?'wrong':q.answer
     field.oninput()
    }else if(q.type==='order'){
     const parts=fail?q.parts.slice().reverse():q.parts
     for(const part of parts)Array.from($('#pieces').children).find(b=>b.textContent===part).click()
    }else Array.from(form.querySelectorAll('.choices button')).find(b=>(b.textContent===q.answer)!==fail).click()
    next.click()
   }
   const result=examState.results[id]
   if(!result||result.last!==(fail?0:20)||result.best!==20)throw Error(id+' score')
   if(new Set(used.map(q=>q.type)).size!==3||new Set(used).size!==20)throw Error('variety')
   if(examGroups[id]&&new Set(used.map(q=>q.id)).size!==examGroups[id].length)throw Error('coverage')
   return used
  }
  for(const id of Object.keys(examBank)){
   examState.seen=[]
   const used=[...take(id),...take(id),...take(id)]
   if(new Set(used).size!==60)throw Error(id+' repeat')
   take(id,true)
  }
  take('grammar')
  if(examTexts.length!==18||examTexts.some(s=>s.items.length!==10||s.items.some(q=>!q.text.includes('___'))))throw Error('text')
  validateProgress(currentProgress())
  return true
 }""")
 t.reload()
 expect(t.locator('.examCard .earned')).to_have_count(7)
 assert t.evaluate("examState.results.a1.best===20&&examState.results.a1.last===0")
 print('Exam bank, retakes and stars OK')
 # Portable backup across two isolated browser profiles.
 t.goto(root+'#review')
 t.evaluate("""()=>{
 const id=lessons[0][0],en=decks[0][0].en
 saved.add(en);setStage(en,2);learnedTopics.add(id)
 scheduleAnswer('word/'+en,false);scheduleAnswer('grammar/'+id,true)
 daily={date:today(),done:true};grammarDay=today();reviewSize=17
 selectedTenses=['Past Simple'];whSeen=[1,3]
 rememberQuiz(quizQueue(id)[0])
 const {batch,remember}=sentenceBatch('translate','b2','ru')
 remember(batch[0])
 refill()
 startGrammar(id,[quizQueue(id)[0]])
 const btn=Array.from(trainer.querySelectorAll('.choices button'))[0]
 btn.click()
 $('#flagQuestion').click()
 $('#flagNote').value='Два варианта?'
 $('#flagForm .primary').click()
 trackMistake(['word',en,2,null],false,'<b>test</b>')
 }""")
 expected=t.evaluate('currentProgress()')
 t.click('#statsButton')
 with t.expect_download(timeout=4000) as download:
  t.click('#exportProgress')
 file=download.value.path()
 import json
 content=json.loads(file.read_bytes())
 assert content['data']==expected
 target=page()
 target.goto(root+'#training')
 target.evaluate("localStorage.setItem('unrelated','keep');setStage(decks[0][2].en,1)")
 target.click('#statsButton')
 before=target.evaluate("Object.entries(localStorage)")
 for wrong in [b'bad',json.dumps({**content,'data':{**expected,'sentences':{'unrelated':[]}}}).encode(),json.dumps({**content,'version':99}).encode()]:
  target.set_input_files('#backupFile',{'name':'bad.json','mimeType':'application/json','buffer':wrong})
  expect(target.locator('#backupStatus')).to_contain_text('несовместим')
  expect(target.locator('#backupPreview')).to_be_hidden()
  assert target.evaluate('Object.entries(localStorage)')==before
 payload={'name':'progress.json','mimeType':'application/json','buffer':file.read_bytes()}
 target.set_input_files('#backupFile',payload)
 target.click('#cancelRestore')
 assert target.evaluate('Object.entries(localStorage)')==before
 target.set_input_files('#backupFile',payload)
 expect(target.locator('#backupPreview')).to_be_visible()
 target.evaluate("""()=>{
 const set=Storage.prototype.setItem
 Storage.prototype.setItem=function(k,v){
  if(k===grammarKey){Storage.prototype.setItem=set;throw Error('quota')}
  set.call(this,k,v)
 }
 }""")
 target.click('#confirmRestore')
 expect(target.locator('#backupStatus')).to_contain_text('Не удалось')
 assert target.evaluate('Object.entries(localStorage)')==before
 target.click('#confirmRestore')
 expect(target.locator('#statsDialog')).to_be_hidden()
 target.wait_for_function("learning.size===1&&reviewSize===17")
 assert target.evaluate('currentProgress()')==expected
 assert target.evaluate("localStorage.getItem('unrelated')")=='keep'
 target.reload()
 assert target.evaluate('currentProgress()')==expected
 target.close()
 t.close()
 print('Backup export, validation, rollback and restore OK')
 t=page()
 t.goto(root)
 t.goto(root+'#training')
 t.click('#trainMistakes')
 expect(t.locator('#trainer')).to_contain_text('Здесь появятся')
 assert t.evaluate("""()=>{
 const c=decks[1][1]
 for(const kind of [0,1,2]){
  startRound(kind,[{...c,contextId:7}],true)
  if(kind===0)Array.from(trainer.querySelectorAll('.choices button')).find(b=>b.textContent!==gap({...c,contextId:7}).answer).click()
  else{
   trainer.querySelectorAll('input').forEach(el=>el.value='<b>wrong</b>')
   trainer.querySelector('form button').click()
  }
 }
 for(const item of [quizQueue(lessons[0][0])[0],whItem(2),tenseQueue(['Past Simple'])[0]]){
  startGrammar(item.id,[item],true)
  Array.from(trainer.querySelectorAll('.choices button')).find(b=>b.textContent!==item.question[1][0]).click()
 }
 for(const mode of ['order','en','ru']){
  grammarSentenceRound(mode==='order'?'order':'translate','a1',mode==='ru'?'ru':'en',[sentenceBank[0]])
  $('#revealSentence').click()
 }
 return mistakeBook.size===9
 }""")
 t.reload()
 expect(t.locator('.mistakeRow')).to_have_count(3)
 assert t.evaluate("""()=>{
 const before=JSON.stringify(daily)
 for(const section of ['words','grammar']){
  mistakeMenu(section)
  const rows=mistakeRows(section,false)
  for(const [key,row] of rows){
   mistakeMenu(section)
   const idx=mistakeRows(section,false).findIndex(([k])=>k===key)
   trainer.querySelectorAll('.mistakeRow button')[idx].click()
   if($('#trainer .prompt').textContent.trim()!==row.prompt)throw Error(key)
   const [kind,id,n,dir]=JSON.parse(key)
   if(kind==='word'){
    const c=decks[1][1]
    if(n===0)Array.from(trainer.querySelectorAll('.choices button')).find(b=>b.textContent===gap({...c,contextId:dir}).answer).click()
    else{
     trainer.querySelectorAll('input').forEach((el,i)=>el.value=n===1?c.forms[i+1]:c.ru)
     trainer.querySelector('form button').click()
    }
   }else if(kind==='quiz'){
    const answer=(id==='question-words'?whItem(n).question:quizBank[id][n])[1][0]
    Array.from(trainer.querySelectorAll('.choices button')).find(b=>b.textContent===answer).click()
   }else if(kind==='order')$('#revealSentence').click()
   else{
    $('#written').value='alternative'
    $('#written').oninput()
    $('#verifySentence').click()
    $('#acceptSentence').click()
   }
   $('#next').click()
   if(!$('#returnErrors')||mistakeBook.get(key).fixed===(kind==='order'))throw Error(key)
  }
 }
 return mistakeRows('grammar',false).length===1&&mistakeRows('words',true).length===3&&JSON.stringify(daily)===before
 }""")
 t.reload()
 t.click('#fixed')
 expect(t.locator('.mistakeRow')).to_have_count(3)
 t.click('#practiceErrors')
 expect(t.locator('#trainer .tag')).to_contain_text('1 / 3')
 assert not errors,errors
 t.close()
 print('Mistake history OK')
 t=page()
 t.goto(root)
 t.goto(root+'#review')
 assert t.evaluate("""()=>{
 const d=calendarDay(),key='word/'+decks[0][0].en
 let day=d-55
 for(const days of [1,3,7,14,30]){
  scheduleAnswer(key,true,day)
  scheduleAnswer(key,true,day)
  if(reviewSchedule.get(key).due!==day+days)throw Error('interval '+days)
  if(days>1)scheduleAnswer(key,true,day+1)
  if(reviewSchedule.get(key).due!==day+days)throw Error('early')
  day+=days
 }
 scheduleAnswer(key,false,d)
 if(reviewSchedule.get(key).due!==d||reviewSchedule.get(key).step!==0)throw Error('lapse')
 scheduleAnswer(key,true,d)
 if(reviewSchedule.get(key).due!==d+1||reviewSchedule.get(key).step!==0)throw Error('retry')
 return true
 }""")
 t.reload()
 assert t.evaluate("""()=>{
 if(reviewSchedule.get('word/'+decks[0][0].en)?.due!==calendarDay()+1)return false
 for(const c of decks[0])record(c.en,3)
 const weak=decks[0][2]
 startRound(2,[weak])
 $('#trainer input').value='wrong'
 $('#trainer form button').click()
 reviewSize=1
 if(reviewQueue()[0].en!==weak.en)throw Error('weak word')
 const [a,b]=lessons.map(l=>l[0])
 learnedTopics.add(a);learnedTopics.add(b)
 const question=quizQueue(a)[0]
 startGrammar(a,[question])
 Array.from(trainer.querySelectorAll('.choices button')).find(x=>x.textContent!==question.question[1][0]).click()
 if(quizQueue()[0].id!==a)throw Error('weak topic')
 reviewSize=10
 if(quizQueue().filter(x=>x.id===a).length<=5)throw Error('weight')
 learnedTopics.delete(a)
 if(quizQueue().some(x=>x.id===a))throw Error('unmarked')
 setStage(weak.en,0)
 return !reviewQueue().some(c=>c.en===weak.en)&&!reviewSchedule.has('word/'+weak.en)
 }""")
 t.close()
 print('Intervals OK')
 t=page()
 t.goto(root)
 t.set_viewport_size(dict(width=360,height=790))
 t.evaluate("""()=>{
  learnedTopics.add(lessons[0][0])
  localStorage.setItem(grammarKey,JSON.stringify([...learnedTopics]))
  decks[0].slice(0,3).forEach(c=>setStage(c.en,1))
 }""")
 t.click('#daily')
 expect(t.locator('#reviewCount')).to_have_value('10')
 t.click('[data-size="20"]')
 expect(t.locator('#reviewWords')).to_contain_text('Заданий — 3')
 t.click('#reviewWords')
 expect(t.locator('#trainer .tag')).to_contain_text('1 / 3')
 t.click('#back')
 t.select_option('#reviewCount','37')
 t.reload()
 expect(t.locator('#reviewCount')).to_have_value('37')
 t.click('#reviewGrammar')
 expect(t.locator('#trainer .tag')).to_contain_text('1 / 37')
 assert t.evaluate("""()=>{
 const id=lessons[0][0]
 decks.flat().forEach(c=>setStage(c.en,1))
 for(let size=1;size<=50;size++){
  reviewSize=size
  if(new Set(reviewQueue().map(c=>c.en)).size!==size||quizQueue(id).length!==10)return false
  for(let n=0;n<=50;n++){
   quizHistory.set('daily/'+id,Array.from({length:n},(_,i)=>i))
   const q=quizQueue()
   if(q.length!==size||new Set(q.map(x=>x.n)).size!==size)return false
  }
 }
 return true
 }""")
 t.close()
 print('Daily sizes 1–50 OK')
 t=page()
 t.goto(root)
 t.goto(root+'#training')
 t.click('#trainWh')
 expect(t.locator('.whReply')).to_be_visible()
 assert t.evaluate("""()=>{
 const topic='question-words'
 const before=grammarDay
 for(let i=0;i<100;i++){
  const item=whItem(i)
  const [text,choices,why,task]=item.question
  if(!text.includes('~')||!task.solution.includes('? — ')||!why||new Set(choices).size!==4||task.notes.some(n=>!n))return i
  for(const choice of choices){
   startGrammar(topic,[item],true)
   const button=[...trainer.querySelectorAll('.choices button')].find(b=>b.textContent===choice)
   button.click()
   if($('#answerGuide').hidden||$('#feedback').classList.contains('correct')!==(choice===choices[0]))return i
   $('#next').click()
   if(!!$('#retry')!==(choice!==choices[0]))return i
  }
 }
 const batch=whQueue()
 if(batch.length!==10||new Set(batch.map(x=>x.question[1][0])).size!==10)return -1
 startGrammar(topic,batch)
 for(const item of batch){
  const wrong=item.question[1][1]
  Array.from(trainer.querySelectorAll('.choices button')).find(b=>b.textContent===wrong).click()
  $('#next').click()
 }
 $('#retry').click()
 return before===grammarDay&&!!$('.whReply')?'OK':'retry'
 }""")=='OK'
 t.click('#flagQuestion')
 t.click('#flagForm .primary')
 assert t.evaluate("[...reports.values()].at(-1).topic==='Вопросительные слова'")
 t.click('#back')
 expect(t.locator('#trainWh')).to_be_visible()
 assert not errors, errors
 print('Question words OK')
 t.click('#trainOrder')
 t.click('#sentenceSetup button')
 t.wait_for_selector('#pieces button')
 assert t.evaluate("""()=>{
 for(const item of sentenceBank){
  for(const mode of ['order','en','ru']){
   grammarSentenceRound(mode==='order'?'order':'translate',item.level,mode==='ru'?'ru':'en',[item])
   if(mode==='order'){
    for(const word of item.en.replace(/[.,?!]/g,'').split(/\\s+/)){
     const btn=Array.from($('#pieces').children).find(b=>b.textContent===word)
     btn.click()
    }
   }else{
    $('#written').value=item[mode].toLowerCase()
    $('#written').oninput()
   }
   $('#verifySentence').click()
   if(!$('#feedback').classList.contains('correct'))return item
   $('#next').click()
   if($('#retry'))return 'retry error'
  }
 }
 return 'OK'
 }""")=="OK"
 t.goto(root+'#training')
 t.click('#trainTranslate')
 t.select_option('#sentenceLevel','b2')
 t.select_option('#sentenceDirection','ru')
 t.click('#sentenceSetup button')
 t.fill('#written','Другой вариант')
 t.click('#verifySentence')
 t.click('#acceptSentence')
 t.click('#flagQuestion')
 t.click('#flagForm .primary')
 assert t.evaluate("[...reports.values()].at(-1).chosen==='Другой вариант'")
 t.click('#next')
 t.evaluate("""()=>{for(let i=1;i<10;i++){$('#revealSentence').click();$('#next').click()}}""")
 expect(t.locator('#retry')).to_contain_text('(9)')
 t.click('#retry')
 expect(t.locator('#trainer .tag')).to_contain_text('1 / 9')
 t.click('#back')
 expect(t.locator('#sentenceDirection')).to_have_value('ru')
 expect(t.locator('#sentenceLevel')).to_have_value('b2')
 assert not errors,errors
 print('Sentence training OK')
 t.close()
 # Mixed verbs, per-pair grading, saved mistakes and repeat attempts.
 t=page(False)
 t.set_viewport_size({'width':320,'height':720})
 t.goto(root+'#verbs-3')
 assert t.evaluate("""()=>{
 const check=(ok,msg)=>{if(!ok)throw Error(msg)}
 const all=decks[1]
 function match(wrong=false){
  const left=[...document.querySelectorAll('#pairVerbs button')]
  const right=[...document.querySelectorAll('#pairForms button')]
  const cards=left.map(b=>all.find(c=>c.en===b.lastChild.textContent))
  check($('#checkPairs').disabled,'empty')
  cards.forEach((c,i)=>{
   left[i].click()
   const target=wrong&&i<2?cards[1-i]:c
   right.find(b=>b.lastChild.textContent===target.forms.slice(1).join(' · ')).click()
  })
  check(!$('#checkPairs').disabled&&document.body.scrollWidth<=innerWidth,'layout')
  $('#checkPairs').click()
  check($('#feedback').children.length===cards.length,'feedback')
  $('#next').click()
 }
 match(true);match()
 check($('.prompt').textContent==='Верно 8 из 10','grade')
 check(mistakeRows('words',false).length===2,'mistakes')
 validateProgress(currentProgress())
 $('#retry').click();match()
 check($('.prompt').textContent==='Верно 2 из 2','retry')
 check(mistakeRows('words',true).length===2,'fixed')
 for(let k=0;k<10;k++){
  const q=wordBatch(VERB_MIX)
  check(new Set(q.map(c=>c.en)).size===10,'distinct')
  check([0,1,2,3].every((n,i)=>q.filter(c=>c.exercise===n).length===[3,2,2,3][i]),'distribution')
  startRound(VERB_MIX,q)
  for(let i=0;i<10;i++){
   const c=q[i]
   if(c.exercise===3){match();i+=2;continue}
   if(c.exercise===0){
    const g=gap(c)
    ;[...document.querySelectorAll('.choices button')].find(b=>b.textContent===g.answer).click()
   }else{
    trainer.querySelectorAll('input').forEach((el,j)=>el.value=c.exercise===1?c.forms[j+1]:c.ru)
    $('#trainer form button').click()
   }
   $('#next').click()
  }
  check($('.prompt').textContent==='Верно 10 из 10','mix')
 }
 check(!daily.done,'daily')
 validateProgress(currentProgress())
 return true
 }""")
 t.goto(root+'#mistakes/words')
 t.reload()
 t.click('#fixed')
 t.locator('.mistakeRow button').first.click()
 expect(t.locator('#pairVerbs button')).to_have_count(1)
 expect(t.locator('#pairForms button')).to_have_count(3)
 t.close()
 assert not errors,errors
 print('Verb pairs, mixed practice and retry OK')
 # Free mixed practice is limited to marked lessons and never completes the daily task.
 t=page(False)
 t.goto(root+'#training')
 t.click('#trainMixed')
 expect(t.locator('#goTopics')).to_be_visible()
 t.click('#goTopics')
 t.click('#levelA1')
 t.locator('.lesson').first.click()
 t.click('#topicMark')
 t.goto(root+'#mixed')
 expect(t.locator('.quiz .tag')).to_contain_text('1 / 10')
 assert t.evaluate("""()=>{
 const single=quizQueue('mixed')
 if(new Set(single.map(q=>q.n)).size!==10||single.some(q=>!learnedTopics.has(q.id)))return false
 for(const [id] of lessons){
  learnedTopics.clear();learnedTopics.add(id)
  const {batch}=sentenceBatch('order','mixed','en')
  if(!batch.length||batch.some(s=>s.id!==id))return false
 }
 learnedTopics.clear()
 for(const level of Object.keys(levelNames)){
  lessons.filter(([id])=>levelOf(id)===level).slice(0,2).forEach(([id])=>learnedTopics.add(id))
 }
 for(const batch of [quizQueue('mixed'),sentenceBatch('order','mixed','en').batch]){
  if(batch.length!==10||new Set(batch.map(q=>q.id)).size!==10||batch.some(q=>!learnedTopics.has(q.id)))return false
 }
 autosave(grammarKey,JSON.stringify([...learnedTopics]))
 return true
 }""")
 t.reload()
 t.wait_for_selector('.choices button')
 assert t.evaluate("""()=>{
 for(let i=0;i<10;i++){
  $('.choices button').click()
  $('#next').click()
 }
 validateProgress(currentProgress())
 return !grammarDay&&!!$('#again')
 }""")
 t.click('#again')
 t.click('#back')
 for mode in ('order','ru','en'):
  t.click('#trainOrder' if mode=='order' else '#trainTranslate')
  t.select_option('#sentenceLevel','mixed')
  if mode!='order':t.select_option('#sentenceDirection',mode)
  t.click('#sentenceSetup button')
  expect(t.locator('.sentence .tag')).to_contain_text('1 / 10')
  assert t.evaluate("""()=>{
   for(let i=0;i<10;i++){$('#revealSentence').click();$('#next').click()}
   validateProgress(currentProgress())
   return !grammarDay&&!!$('#retry')
  }""")
  t.click('#retry')
  t.click('#back')
  expect(t.locator('#sentenceLevel')).to_have_value('mixed')
  t.click('#back')
 t.close()
 assert not errors,errors
 print('Mixed practice, studied topics and daily isolation OK')
 # Embedded preview allows scripts but blocks forms and persistent storage.
 preview=page(False)
 preview.set_content(f'<iframe sandbox="allow-scripts" width="340" height="700" src="{root}#training"></iframe>')
 frame=preview.frame_locator('iframe')
 for mode in ('order','en','ru'):
  frame.locator('#trainOrder' if mode=='order' else '#trainTranslate').click()
  for level in ('a1','a2','b1','b2','c1','c2'):
   frame.locator('#sentenceLevel').select_option(level)
   if mode!='order':frame.locator('#sentenceDirection').select_option(mode)
   frame.locator('#sentenceSetup button').click()
   expect(frame.locator('.sentence .tag')).to_contain_text(level.upper())
   if mode=='order':
    pieces=frame.locator('#pieces button')
    for _ in range(pieces.count()):pieces.first.click()
   else:
    expect(frame.locator('#written')).to_have_attribute('lang',mode)
    frame.locator('#written').fill('test')
   frame.locator('#verifySentence').click()
   expect(frame.locator('#feedback')).to_be_visible()
   frame.locator('#next').click()
   expect(frame.locator('.sentence .tag')).to_contain_text('2 / 10')
   frame.locator('#back').click()
   expect(frame.locator('#sentenceLevel')).to_have_value(level)
  frame.locator('#back').click()
 preview.close()
 assert not errors,errors
 print('Sandbox preview: all 18 sentence settings OK')
 t=page()
 t.goto(root)
 t.click('#trainingButton')
 for deck,selector in enumerate(['#trainPopular','#trainVerbs']):
  t.click(selector)
  expect(t.locator(f'[data-deck="{deck}"]')).to_have_attribute('aria-pressed','true')
  expect(t.locator('[data-kind]')).to_have_count(5 if deck else 1)
  for kind in ([0,1,2,3,4] if deck else [2]):
   t.click(f'[data-kind="{kind}"]')
   expect(t.locator('#trainer .tag')).to_contain_text('/ 10')
   t.click('#back')
   expect(t.locator('[data-kind]')).to_have_count(5 if deck else 1)
  t.click('#back')
 t.click('#trainTenses')
 expect(t.locator('#startTenses')).to_be_disabled()
 assert t.evaluate('''()=>{
  const all=[...tenseBank.values()].flat()
  if(new Set(all.map(q=>q.id+'/'+q.n)).size!==1150)return false
  for(let mask=1;mask<2**tenseNames.length;mask++){
   const names=tenseNames.filter((_,i)=>mask&(1<<i))
   const batch=tenseQueue(names)
   if(batch.length!==10||new Set(batch).size!==10||batch.some(q=>!names.includes(q.name))||
      new Set(batch.map(q=>q.name)).size!==Math.min(10,names.length))return false
  }
  return true
 }''')
 t.check('input[value="Past Simple"]')
 t.click('#startTenses')
 expect(t.locator('.quiz')).to_be_visible()
 assert t.evaluate("quizQueue('tenses').every(q=>q.name==='Past Simple')")
 t.click('#back')
 t.check('input[value="Future Perfect"]')
 t.click('#startTenses')
 expect(t.locator('.quiz')).to_be_visible()
 assert t.evaluate("quizQueue('tenses').filter(q=>q.name==='Future Perfect').length===5")
 t.click('#back')
 t.reload()
 expect(t.locator('#tensePicker input:checked')).to_have_count(2)
 t.click('#clearTenses')
 expect(t.locator('#startTenses')).to_be_disabled()
 t.click('#toggleTenses')
 expect(t.locator('#tensePicker input:checked')).to_have_count(13)
 t.click('#startTenses')
 expect(t.locator('.quiz .tag')).to_contain_text('Времена')
 assert t.evaluate("""()=>{
 const batch=quizQueue('tenses')
 if(new Set(batch.map(q=>q.name)).size!==10)return false
 const before=grammarDay
 for(let i=0;i<10;i++){
  document.querySelector('.quiz .choices button').click()
  if($('#answerGuide').hidden||$('.quiz .tag').textContent.includes('Времена'))return false
  $('#next').click()
 }
 if(grammarDay!==before||!$('#again'))return false
 if($('#retry'))$('#retry').click()
 else $('#again').click()
 return !!$('.quiz')&&document.documentElement.scrollWidth<=360
 }"""
 )
 t.reload()
 expect(t.locator('.quiz .tag')).to_contain_text('Времена')
 assert t.evaluate("selectedTenses.length===13&&Array.from(quizHistory.keys()).some(k=>k.startsWith('tenses/'))")
 t.evaluate("""()=>{for(let i=0;i<10;i++){
   document.querySelector('.quiz .choices button').click()
   $('#next').click()
 }}""")
 t.click('#exitQuiz')
 expect(t.locator('#tensePicker')).to_be_visible()
 t.click('#back')
 expect(t.locator('#trainTenses')).to_be_visible()
 t.click('#back')
 expect(t.locator('#daily')).to_be_visible()
 print('Tenses OK')
 t.close()
 t=page()
 t.goto(root)
 check_language(t.evaluate("quizBank"),t.evaluate("courseUnits"))
 # Reference forms for the 100 cards (sources in QA.md).
 table='''be was/were been|beat beat beaten|become became become|begin began begun|bend bent bent|bet bet bet|bite bit bitten|blow blew blown|break broke broken|bring brought brought|build built built|burn burnt burnt|buy bought bought|catch caught caught|choose chose chosen|come came come|cost cost cost|cut cut cut|deal dealt dealt|dig dug dug|do did done|draw drew drawn|dream dreamt dreamt|drink drank drunk|drive drove driven|eat ate eaten|fall fell fallen|feed fed fed|feel felt felt|fight fought fought|find found found|fly flew flown|forget forgot forgotten|forgive forgave forgiven|freeze froze frozen|get got got|give gave given|go went gone|grow grew grown|hang hung hung|have had had|hear heard heard|hide hid hidden|hit hit hit|hold held held|hurt hurt hurt|keep kept kept|know knew known|lay laid laid|lead led led|leave left left|lend lent lent|let let let|light lit lit|lose lost lost|make made made|meet met met|pay paid paid|put put put|read read read|ride rode ridden|ring rang rung|rise rose risen|run ran run|say said said|see saw seen|seek sought sought|sell sold sold|send sent sent|set set set|shake shook shaken|shoot shot shot|show showed shown|shut shut shut|sing sang sung|sit sat sat|sleep slept slept|smell smelt smelt|speak spoke spoken|spell spelt spelt|spend spent spent|split split split|spread spread spread|stand stood stood|steal stole stolen|stick stuck stuck|swear swore sworn|sweep swept swept|swim swam swum|take took taken|teach taught taught|tear tore torn|tell told told|think thought thought|throw threw thrown|understand understood understood|wake woke woken|wear wore worn|win won won|write wrote written'''
 assert sorted(t.evaluate("decks[1].map(c=>c.forms.join(' '))"))==table.split('|')
 samples=t.evaluate('contexts')
 for verb,rows in samples.items():
    for j,row in enumerate(rows):
        phrase,tr,*variant=row
        assert phrase.count('~')==1 and re.search('[а-я]',tr) and phrase[-1]==tr[-1],row
        prefix=phrase.split('~')[0].lower()
        if j>=10:
            aux=re.search(r'\b(has|have)\b',prefix)
            many=re.search(r'\b(we|they|you|i|friends|parents)\b',prefix)
            assert aux and ((aux[0]=='have')==bool(many)),row
        elif verb=='be':
            assert bool(variant)==bool(re.search(r'\b(we|they|you|friends)\b',prefix)),row
 t.goto(root+'#a1/present-simple-forms-of-to-be')
 t.click('#quizStart')
 t.wait_for_selector('.quiz')
 first=t.inner_text('.prompt')
 t.reload()
 assert first!=t.inner_text('.prompt')
 assert t.evaluate('quizHistory.get("lesson/"+lessons[0][0]).length')==2
 print(t.evaluate("""()=>{
 quizHistory.clear()
 let seen=new Set()
 for(const [id] of lessons){
  for(let r=0;r<5;r++){
   const q=quizQueue(id)
   startGrammar(id,q)
   for(const {question:[phrase,answers,why,task]} of q){
    if(seen.has(phrase)||$('.prompt').textContent!==(task?.display?.replace(/<[^>]*>/g,'')||phrase.replace('~','____'))||document.body.scrollWidth>innerWidth)throw Error(phrase)
    if(!$('#flagQuestion')||!$('#answerGuide').hidden||$('#answerGuide').childElementCount)throw Error('early reveal')
    seen.add(phrase)
    const opts=[...document.querySelectorAll('.quiz .choices button')]
    opts.find(x=>x.textContent===answers[0]).click()
    const guide=$('#answerGuide')
    guide.open=true
    const notes=[...guide.querySelectorAll('p')].map(p=>p.textContent)
    if(guide.hidden||notes.length!==answers.length||notes[0]!==why||notes.some(n=>!n||/undefined|NaN/.test(n))||new Set(notes).size!==notes.length)throw Error('notes '+phrase)
    if(document.body.scrollWidth>innerWidth||!$('#feedback.correct').textContent.includes(why)||(task&&!$('.solution').textContent.includes(task.solution)))throw Error(phrase)
    $('#next').click()
   }
   if(!$('.prompt').textContent.includes('10 из 10'))throw Error(id)
  }
  const recent=quizHistory.get('lesson/'+id).slice(-10)
  if(quizQueue(id).some(x=>recent.includes(x.n)))throw Error('cycle')
 }
 if(seen.size!==8000) throw Error('8000');return seen.size
}"""))
 print(t.evaluate("""()=>{
 const ids=lessons.map(l=>l[0])
 learnedTopics.add(ids[0])
 for(let i=0;i<20;i++){
  if(i===3)learnedTopics.add(ids[1])
  if(i===5)learnedTopics.add(ids[2])
  if(i===9)ids.forEach(id=>learnedTopics.add(id))
  const q=quizQueue()
  if(q.length!==10||new Set(q.map(c=>c.question)).size!==10||q.some(c=>!learnedTopics.has(c.id)))throw Error('daily')
  q.forEach(rememberQuiz)
 }
 const id=ids[0],q=quizQueue(id)
 startGrammar(id,q)
 for(const {question:[s,answers]} of q){
  let opts=[...document.querySelectorAll('.quiz .choices button')]
  opts.find(o=>o.textContent!==answers[0]).click()
  $('#next').click()
 }
 const snapshot=localStorage.getItem(quizHistoryKey)
 $('#retry').click()
 if(!q.some(x=>x.question[0].replace('~','____')===$('.prompt').textContent)||localStorage.getItem(quizHistoryKey)!==snapshot)throw Error('retry')
 return 'ok'
}"""))
 t=page()
 t.goto(root)
 t.evaluate('''()=>{
  refill(decks[1].slice(0,30))
  localStorage.setItem(historyKey,JSON.stringify(schedule.slice(7)))
  setStage('go',2)
 }''')
 t.reload()
 assert t.evaluate('''()=>{
  const old=JSON.parse(localStorage.getItem(historyKey))
  const backup=currentProgress()
  validateProgress(backup)
  return stage('go')===2&&stage('build')===0&&backup.contexts.length===1993&&
   JSON.stringify(schedule.filter(([v])=>originalVerbs.has(v)))===JSON.stringify(old)&&
   sentenceRound().every(c=>!originalVerbs.has(c.en))
 }''')
 print('30 to 100 verb migration and backup OK')
 t=page()
 t.goto(root+'#verbs-0')
 print(t.evaluate("""()=>{
 const all=decks[1].flatMap(c=>contexts[c.en].map((_,contextId)=>gap({...c,contextId})))
 const lookup=new Map(all.map(g=>[g.blank,g]))
 const seen=new Set()
 if(lookup.size!==2000)throw Error('duplicate')
 for(let r=0;r<200;r++){
 let perfect=0,first
 for(let j=0;j<10;j++){
 const key=$('.prompt').textContent,g=lookup.get(key)
 if(!j)first=key
 if(seen.has(key)||!g.tr||g.tr.includes('@')||g.sentence.includes('~'))throw Error(key)
 seen.add(key)
 perfect+=+g.perfect
 const opts=[...document.querySelectorAll('.choices button')]
 if(new Set(opts.map(b=>b.textContent)).size!==3)throw Error(key)
 opts.find(b=>(b.textContent===g.answer)===(j!==0)).click()
 if(!$('#feedback').textContent.includes(g.tr)||!$('#feedback').textContent.includes(g.sentence))throw Error(key)
 $('#next').click()
 }
 if(perfect!==5||!$('.prompt').textContent.includes('9 из 10'))throw Error('score')
 $('#retry').click()
 if($('.prompt').textContent!==first)throw Error('retry')
 $('.choices button').click();$('#next').click()
 if(r<199)$('#again').click()
 }
 if(seen.size!==2000) throw Error('2000');return seen.size
}"""))
 t=page()
 t.goto(root)
 print(t.evaluate("""()=>{
 const check=(ok,s)=>{if(!ok)throw Error(s)}
 const cards=decks.flat()
 check(new Set(cards.map(c=>c.en)).size===124,'IDs')
 for(const c of cards){
  check(accepts(c,2,c.ru,0)&&!accepts(c,2,'?',0)&&!accepts(c,2,'ошибка',0),c.en)
  if(c.forms){
   for(let i=0;i<2;i++)check(accepts(c,1,c.forms[i+1],i)&&!accepts(c,1,'xx',i),c.en)
   check(contexts[c.en].length===20,c.en)
  }
 }
 for(const s of ['was/were','were / was','WAS, WERE'])check(accepts(decks[1][1],1,s,0),s)
 for(const s of ['was','were','was/was'])check(!accepts(decks[1][1],1,s,0),s)
 for(const s of ['got','gotten','got/gotten'])check(accepts(decks[1][5],1,s,1),s)
 for(const [en,forms] of Object.entries(alternateForms)){
  const card=decks[1].find(c=>c.en===en)
  forms.forEach((v,n)=>{if(v)check(accepts(card,1,v,n),v)})
 }
 check(lessons.length===160,'lessons')
 for(const [id] of lessons){
  check(quizBank[id].length===50,id)
  for(const [question,opt,why] of quizBank[id]){
   check(question.split('~').length===2&&why&&new Set(opt).size===opt.length&&opt.length>=2,question)
  }
 }
 let rounds=0
 for(let j=1;j<=20;j++){
  schedule=[];refill();schedule.splice(0,j)
  for(let r=0;r<200;r++){
   const batch=sentenceRound()
   check(batch.length===10&&new Set(batch.map(c=>c.en)).size===10,'interruption')
   for(const c of batch)schedule.splice(schedule.findIndex(([v,i])=>v===c.en&&i===c.contextId),1)
   rounds++
  }
 }
 return {rounds,cards:cards.length}
 }"""))
 for width in (320,360,638,821,1024,1440):
  t.set_viewport_size({'width':width,'height':780})
  assert t.evaluate("""()=>{
   const ok=()=>document.body.scrollWidth<=innerWidth
   for(const route of ['home','training','words','verbs','popular','trainer','favorites','review','grammar',...Object.keys(levelNames),...lessons.map(l=>topicRoute(l[0]))]){
    history.replaceState(null,'','#'+route);navigate()
    if(!grammar.hidden&&route.includes('/')){
     if(!$('.guide')||document.querySelectorAll('.sample mark').length!==2||!$('#grammar a').href.startsWith('https://'))throw Error('lesson '+route)
     document.querySelectorAll('.sample details').forEach(d=>d.open=true)
    }
    if(!ok())throw Error(route)
    if(route==='verbs'||route==='popular'){
     for(let j=0;j<list.length;j++){
      if(!ok()||route==='verbs'&&!$('article p b'))throw Error(list[i].en)
      move(1)
     }
    }
   }
   return true
  }""")
 print('6 layouts OK')
 t=page()
 t.goto(root)
 t.click('#daily')
 t.click('#reviewWords')
 t.click('#pickWords')
 t.click('.decks .deck:first-child')
 t.click('#save')
 t.click('[data-level="1"]')
 t.click('#fav')
 t.reload()
 expect(t.locator('#counter')).to_have_text('1 / 1')
 t.click('#save')
 expect(t.locator('article')).to_contain_text('пока пусто')
 t.click('#back')
 t.click('#daily')
 t.click('#reviewGrammar')
 t.click('#goTopics')
 t.click('#levelA1')
 t.locator('.lesson').first.click()
 t.click('#topicMark')
 t.reload()
 expect(t.locator('#topicMark')).to_have_attribute('aria-pressed','true')
 t.click('#topicMark')
 t.click('#back')
 expect(t.locator('.passed')).to_have_count(0)
 t=page()
 t.goto(root+'#grammar')
 t.click('#levelA2')
 expect(t.locator('[data-id]')).to_have_count(20)
 t.locator('[data-id]').first.click()
 t.click('#topicMark')
 t.reload()
 expect(t.locator('#topicMark')).to_have_attribute('aria-pressed','true')
 assert t.evaluate("quizQueue().every(item=>item.id===a2Lessons[0][0])")
 t.click("#quizStart")
 expect(t.locator(".quiz .tag span").first).to_contain_text("A2 · Present Perfect")
 t.click("#back")
 expect(t.locator("#topicMark")).to_have_attribute("aria-pressed","true")
 t.click('#nextTopic')
 expect(t.locator('#grammar .tag').first).to_contain_text('A2 · Тема 2 из 20')
 t.click('#back')
 t.click('#back')
 expect(t.locator('#levelA1')).to_contain_text('0 из 20')
 expect(t.locator('#levelA2')).to_contain_text('1 из 20')
 t=page()
 t.goto(root+'#grammar')
 expect(t.locator('.levels button')).to_have_count(6)
 for level in ['b1','b2','c1','c2']:
    t.click('#level'+level.upper())
    expect(t.locator('[data-id]')).to_have_count(30)
    t.locator('[data-id]').last.click()
    expect(t.locator('#nextTopic')).to_contain_text('К списку тем')
    t.click('#topicMark')
    t.click('#quizStart')
    expect(t.locator('.quiz .tag span').first).to_contain_text(level.upper()+' · ')
    t.reload()
    t.click('#back')
    expect(t.locator('#topicMark')).to_have_attribute('aria-pressed','true')
    t.click('#nextTopic')
    expect(t.locator('.counts')).to_contain_text('1 из 30')
    t.click('#back')
    expect(t.locator('#level'+level.upper())).to_contain_text('1 из 30')
 assert t.evaluate("learnedTopics.size===4&&new Set(quizQueue().map(x=>levelOf(x.id))).size===4")
 print('Levels OK')
 # A report can precede an answer. Its comment must survive reload as text.
 t=page()
 t.goto(root+'#practice/c2-01')
 t.click('#flagQuestion')
 expect(t.locator('#answerGuide')).to_be_hidden()
 t.select_option('#flagType',label='Подходят несколько вариантов')
 comment='<b>проверить</b> & "тест"'
 t.fill('#flagNote',comment)
 t.click('#flagForm .primary')
 expect(t.locator('#flagQuestion')).to_contain_text('Сохранено')
 t.click('#flagQuestion')
 expect(t.locator('#flagNote')).to_have_value(comment)
 t.click('#flagCancel')
 t.locator('.quiz .choices button').first.click()
 t.click('#answerGuide summary')
 assert t.evaluate("reports.size===1&&[...reports.values()][0].chosen===$('.choices button').textContent&&!![...reports.values()][0].solution")
 t.goto(root+'#grammar')
 t.reload()
 expect(t.locator('#logCount')).to_have_text('1')
 t.click('#openLog')
 t.click('#logList summary')
 expect(t.locator('#logList details div')).to_contain_text(comment)
 expect(t.locator('#logList b')).to_have_count(0)
 with t.expect_download() as file:
    t.click('#downloadReports')
 downloaded=file.value.path().read_text()
 assert comment in downloaded and 'C2 ·' in downloaded and 'Ваш ответ — не выбран' not in downloaded
 t.click('#logList details button')
 expect(t.locator('#logCount')).to_have_text('0')
 t.click('#logList button')
 expect(t.locator('#logCount')).to_have_text('1')
 t.click('#closeLog')
 t.evaluate("""()=>{
  learnedTopics.add('c1-02')
  location.hash='review-grammar'
 }""")
 t.wait_for_selector('.quiz')
 t.locator('.quiz .choices button').last.click()
 t.click('#flagQuestion')
 t.click('#flagForm .primary')
 assert t.evaluate("reports.size===2&&[...reports.values()].some(r=>r.id==='c1-02'&&r.chosen)")
 print('Report, reload, export, undo and daily review OK')

 t=page()
 t.goto(root)
 t.evaluate("""()=>{
  const previous=[lessons[0][0],a2Lessons[0][0]]
  localStorage.setItem(grammarKey,JSON.stringify(previous))
  localStorage.setItem(quizHistoryKey,JSON.stringify({['lesson/'+previous[0]]:[2,8],['daily/'+previous[1]]:[1]}))
 }""")
 t.reload()
 assert t.evaluate("""()=>{
  if(learnedTopics.size!==2||quizQueue(lessons[0][0]).some(q=>[2,8].includes(q.n))||
    quizHistory.get('daily/'+a2Lessons[0][0])[0]!==1)return false
  // Finish the existing cycle before measuring complete, fresh cycles.
  learnedTopics.delete(lessons[0][0])
  const carried=new Set([1])
  for(let batch=0;batch<5;batch++){
   const q=quizQueue()
   if(new Set(q.map(x=>x.n)).size!==10)throw Error('duplicate within batch')
   for(const item of q){
    if(carried.size<50&&carried.has(item.n))throw Error('early repeat')
    carried.add(item.n)
    rememberQuiz(item)
   }
  }
  if(carried.size!==50||quizHistory.get('daily/'+a2Lessons[0][0]).length!==1)throw Error('cycle boundary')
  quizHistory.clear()
  for(const [level,count] of Object.entries({a1:20,a2:20,b1:30,b2:30,c1:30,c2:30})){
   const ids=lessons.filter(([id])=>levelOf(id)===level).map(l=>l[0])
   if(ids.length!==count)return false
   learnedTopics.clear()
   for(const id of ids){
    learnedTopics.add(id)
    const seen=new Set()
    for(let j=0;j<5;j++){
     const batch=quizQueue()
     if(batch.length!==10||batch.some(q=>q.id!==id))throw Error(id)
     for(const q of batch){seen.add(q.n);rememberQuiz(q)}
    }
    if(seen.size!==50)throw Error('daily cycle '+id)
    learnedTopics.clear()
   }
  }
  return true
 }""")
 print('Saved A1/A2 and 160 daily cycles OK')

 t=page()
 t.clock.install(time='2026-01-01T12:00:00Z')
 t.goto(root)
 for day in range(1,29):
  if day>1:
   t.clock.fast_forward(86400000)
   t.reload()
  assert t.evaluate("""day=>{
   const check=(v,msg)=>{if(!v)throw Error(day+' '+msg)}
   check(!reviewStatus().includes('Сегодня'),'rollover')
   check(learnedTopics.size===day-1,'topic persistence')
   check(learning.size===Math.min(124,(day-1)*3),'word persistence')
   for(const c of decks.flat().slice((day-1)*3,day*3))record(c.en,0)
   if(day<=160){grammarPage((day-1)*29%160);$('#topicMark').click()}
   function route(path){history.replaceState(null,'','#'+path);navigate()}
   route('review-words')
   const names=new Set()
   for(let j=0;j<Math.min(day*3,10);j++){
    const wrong=j===0&&day%3===0
    if($('.choices button')){
     const g=decks[1].flatMap(c=>contexts[c.en].map((_,contextId)=>gap({...c,contextId}))).find(g=>g.blank===$('.prompt').textContent)
     ;[...document.querySelectorAll('.choices button')].find(btn=>(btn.textContent===g.answer)!==wrong).click()
    }else{
     const c=decks.flat().find(c=>c.en===$('.prompt').textContent)
     const fields=document.querySelectorAll('.fields input')
     fields.forEach((f,k)=>f.value=wrong?'xxx':fields.length===1?c.ru:c.forms[k+1])
     $('form button').click()
    }
    check($('#feedback').className===(wrong?'incorrect':'correct'),'feedback')
    const word=$('.state').innerText.split(' · ')[0]
    check(decks.flat().slice(0,day*3).some(c=>c.en===word)&&!names.has(word),'selection')
    names.add(word);$('#next').click()
   }
   check(daily.date===today()&&grammarDay!==today(),'independent')
   route('review-grammar')
   for(let j=0;j<10;j++){
    const id=lessons.find(l=>$('.quiz .tag span').textContent===levelOf(l[0]).toUpperCase()+' · '+l[1])[0]
    check(learnedTopics.has(id),'unexpected topic')
    const q=quizBank[id].find(([s,opt,why,task])=>(task?.display?.replace(/<[^>]*>/g,'')||s.replace('~','____'))===$('.prompt').textContent&&opt.every(choice=>[...document.querySelectorAll('.choices button')].some(btn=>btn.textContent===choice)))
    const wrong=j===day%10
    ;[...document.querySelectorAll('.choices button')].find(btn=>(btn.textContent===q[1][0])!==wrong).click()
    $('#next').click()
   }
   check(grammarDay===today()&&$('.prompt').textContent.includes('9 из 10'),'score')
   $('#retry').click()
   check($('.quiz .tag').textContent.includes('1 / 1'),'retry')
   route('home')
   return true
  }""",day)
  t.reload()
  expect(t.locator('#daily')).to_contain_text('слова и грамматика')
 print('28 days OK')
 t=page()
 t.goto(root)
 print(t.evaluate("""()=>{
  let wrongCount=0,formCount=0
  const check=(ok,msg)=>{if(!ok)throw Error(msg)}
  for(const [id,rows] of Object.entries(quizBank)){
   const questions=rows.flatMap(question=>question[1].slice(1).map(wrong=>({question,id,wrong})))
   startGrammar(id,questions,true)
   for(const {wrong,question} of questions){
    const button=[...trainer.querySelectorAll('.choices button')].find(b=>b.textContent===wrong)
    button.click()
    check($('#answerGuide summary').textContent==='Почему мой ответ неправильный?'&&$('.myChoice strong').textContent===(wrong==='—'?'Без артикля':wrong)&&$('.myChoice p').textContent===choiceExplanation(id,question,wrong),'wrong explanation')
    check(button.className==='incorrect'&&$('#feedback.incorrect')&&$('.choices .correct').textContent===question[1][0],question[0])
    check([...trainer.querySelectorAll('.choices button')].every(b=>b.disabled),'double answer')
    $('#next').click()
    wrongCount++
   }
   check($('.prompt').textContent==='Верно 0 из '+questions.length,'negative score')
  }
  for(const c of decks.flat()){
   for(const kind of c.forms?[1,2]:[2]){
    startRound(kind,[c,c])
    for(const ok of [false,true]){
     const fields=trainer.querySelectorAll('input')
     fields.forEach((field,n)=>field.value=ok?(kind===1?c.forms[n+1]:c.ru):'xxx')
     $('form button').click()
     check($('#feedback').className===(ok?'correct':'incorrect'),c.en)
     $('#next').click()
     formCount++
    }
   }
  }
  return {wrongCount,formCount}
 }"""))
 t=page()
 t.clock.install(time='2026-01-02T23:59:30Z')
 t.goto(root)
 t.evaluate("daily={date:today(),done:true};refreshDailyStatus()")
 expect(t.locator('#daily')).to_contain_text('Сегодня')
 t.clock.fast_forward(65000)
 assert 'Сегодня' not in t.inner_text('#daily')
 t=page()
 t.add_init_script("Object.defineProperty(window,'localStorage',{get(){throw new Error('disabled')}})")
 t.goto(root+'#verbs')
 t.click('[data-level="1"]')
 expect(t.locator('#storageNote')).to_be_visible()
 t.click('#save')
 t.click('#fav')
 expect(t.locator('#counter')).to_have_text('1 / 1')
 t.goto(root+'#practice/b2-02')
 t.click('#flagQuestion')
 t.click('#flagForm .primary')
 expect(t.locator('#flagStatus')).to_contain_text('только до перезагрузки')
 t=page()
 t.goto(root)
 t.evaluate("""()=>{
 for(const k of [reportKey,grammarKey,dailyKey,quizHistoryKey,progressKey,historyKey,'myEnglish'])localStorage.setItem(k,'{bad json')
 }""")
 t.reload()
 t.click('#home')
 t.click('.decks .deck:first-child')
 expect(t.locator('.word')).to_have_text('journey')
 print('Storage fallback OK')
 assert not errors,errors
 b.close()
server.shutdown()
