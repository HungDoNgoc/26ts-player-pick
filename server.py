import json,time,secrets,threading,os
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
rooms={}; lock=threading.RLock(); root=Path(__file__).parent
pos='GK LB LWB CB RB RWB CDM CM CAM LM RM LW RW CF ST SW RF LF'.split(); defense=set(pos[:6]); schedule=[1,2,2,2,2,2,1,2,2,2]
catalog=json.loads((root/'players.json').read_text(encoding='utf8'))
seasons=sorted({p['season'] for p in catalog})
def demo(): return [dict(playerId=f'demo{i}',name=f'Cầu thủ demo {i+1}',season='DEMO' if i%3==0 and pos[i%15] in defense else '26TS',positions=[pos[i%15]],ovr=110+i%18,salary=18+i%14) for i in range(240)]
def fail(s): raise ValueError(s)
def slot(r):
 t=r['plan'][r['turn']]; return t['round'],t['who']
def advance(r, missed=False):
 t=r['plan'][r['turn']]; remaining=t['qty']-r['within']
 if missed and remaining:
  r['pending'].append(dict(t,qty=remaining,makeup=True,slots=t['slots'][r['within']:]))
 r['within']=0; r['turn']+=1
 if r['turn']==len(r['plan']):
  if r['pending']:
   r['plan'].extend(r['pending']); r['pending']=[]
  elif t['round']<6:
   r['plan'].extend(make_plan(r,6,10))
  else: r['done']=True
 r['deadline']=time.time()+r['secs']
def make_plan(r,start,end):
 n=len(r['teams'])
 return [dict(round=a,who=b,qty=schedule[a],makeup=False,slots=list(range(sum(schedule[0 if a<6 else 6:a]),sum(schedule[0 if a<6 else 6:a+1])))) for a in range(start,end) for b in (range(n) if a%2==0 else reversed(range(n)))]
def tick(r):
 if r['started'] and not r['done'] and time.time()>=r['deadline']: advance(r,True)
def act(d):
 op=d.get('op'); name=str(d.get('name','Người chơi'))[:40]
 if op=='create':
  cap=int(d['cap']); secs=int(d['secs']); count=int(d['count']); assert 1<=cap<=9999 and 5<=secs<=3600 and 2<=count<=8
  selected=d.get('seasons',['26TS']); assert isinstance(selected,list) and selected and all(x in seasons for x in selected)
  pool=[p for p in catalog if p['season'] in selected]; assert isinstance(pool,list) and len(pool)<=100000
  for p in pool:
   assert isinstance(p['playerId'],str) and p['playerId'] and isinstance(p['name'],str) and isinstance(p['season'],str) and p['positions'] and set(p['positions'])<=set(pos) and type(p['salary']) is int and p['salary']>0 and type(p['ovr']) is int and p['ovr']>0
  code=secrets.token_hex(3).upper(); rooms[code]=dict(cap=cap,secs=secs,count=count,pool=pool,teams=[],tokens=[],turn=0,within=0,deadline=0,started=False,done=False,source=f'{len(pool)} thẻ FIFAaddict • dữ liệu chưa đầy đủ',seasons=selected); d['code']=code; op='join'
 code=str(d.get('code','')).upper(); r=rooms.get(code) or fail('Không tìm thấy phòng'); token=d.get('token')
 if op=='join':
  if r['started'] or len(r['teams'])>=r['count']: fail('Phòng đã đầy hoặc đã bắt đầu')
  token=secrets.token_urlsafe(24); r['tokens'].append(token); r['teams'].append(dict(name=name,xi=[],bench=[],xiSlots={},benchSlots={})); return dict(code=code,token=token)
 if token not in r['tokens']: fail('Phiên không hợp lệ')
 me=r['tokens'].index(token)
 tick(r)
 if op=='start':
  if me or r['started'] or len(r['teams'])!=r['count']: fail('Chỉ chủ phòng được bắt đầu khi đủ người')
  r['plan']=make_plan(r,0,6);r['pending']=[];r['started']=True;r['deadline']=time.time()+r['secs']
 if op=='resume':
  if me or not r['started'] or r['done']: fail('Chỉ chủ phòng được gia hạn')
  r['deadline']=time.time()+r['secs']
 if op=='pick':
  if not r['started'] or r['done'] or time.time()>=r['deadline']: fail('Chưa bắt đầu hoặc hết giờ')
  a,b=slot(r)
  if b!=me: fail('Chưa đến lượt bạn')
  i=int(d['index']); assert 0<=i<len(r['pool']); p=r['pool'][i]; k='xi' if a<6 else 'bench'; t=r['teams'][me]; arr=t[k]; limit=11 if k=='xi' else 7
  if p['season'] not in r['seasons']: fail('Mùa thẻ không hợp lệ')
  if any(q['playerId']==p['playerId'] for team in r['teams'] for q in team['xi']+team['bench']): fail('Cầu thủ đã khóa')
  if k=='xi' and sum(q['salary'] for q in arr)+p['salary']>r['cap']: fail('Quá lương')
  if len(arr)==limit-1 and not any('GK' in q['positions'] for q in arr+[p]): fail('Cần thủ môn')
  t[k+'Slots'][str(r['plan'][r['turn']]['slots'][r['within']])]=p;arr.append(p);r['within']+=1
  if r['within']==r['plan'][r['turn']]['qty']: advance(r)
 if op not in ('state','start','resume','pick'): fail('Lệnh không hợp lệ')
 return {**{k:v for k,v in r.items() if k not in ('tokens','pool')},'pool':r['pool'] if d.get('includePool') else None,'me':me,'code':code,'schedule':schedule,'serverTime':time.time(),'active':r['plan'][r['turn']] if r['started'] and not r['done'] else None}
class Handler(BaseHTTPRequestHandler):
 def do_GET(self):
  if self.path=='/seasons':
   b=json.dumps(seasons).encode();self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(b);return
  if self.path.split('?')[0]!='/': self.send_error(404);return
  b=(root/'index.html').read_bytes();self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.end_headers();self.wfile.write(b)
 def do_POST(self):
  try:
   if self.path!='/api': raise ValueError('URL không hợp lệ')
   n=int(self.headers['Content-Length']);assert 0<n<30000000
   with lock: result=act(json.loads(self.rfile.read(n)))
  except Exception as e: result={'error':str(e) or 'Dữ liệu không hợp lệ'}
  b=json.dumps(result,ensure_ascii=False).encode();self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8');self.end_headers();self.wfile.write(b)
def clock():
 while True:
  time.sleep(0.25)
  with lock:
   for r in rooms.values(): tick(r)
if __name__=='__main__':
 threading.Thread(target=clock,daemon=True).start()
 ThreadingHTTPServer(('0.0.0.0',int(os.getenv('PORT','8000'))),Handler).serve_forever()
