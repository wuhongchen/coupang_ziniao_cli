from wing_category_runtime import *
from wing_category_discover_v2 import open_route
from urllib.parse import urlsplit,parse_qs
import gzip,traceback
from research_shares import extract_shares
JS=Path(__file__).with_name('wing_category_extract.js').read_text()
ATTEMPT=datetime.now().strftime('%Y%m%d_%H%M%S_%f')
def now():return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()
def snap():
 r=ev(JS)
 r['chart_shares']=extract_shares(r.get('text',''))
 if any(t in r.get('text','') for t in ('立即订阅查看详情','지금 구독하고 확인')):raise RuntimeError('SUBSCRIPTION_REQUIRED: 商业洞察订阅权限不可用')
 return r
def mark_text(selector,text,attr):
 return ev('''(()=>{const es=[...document.querySelectorAll(%s)].filter(e=>e.innerText.trim()===%s&&e.getClientRects().length);if(es.length!==1)throw Error('定位不唯一 '+%s+' '+es.length);document.querySelectorAll('['+%s+']').forEach(e=>e.removeAttribute(%s));es[0].scrollIntoView({block:'center'});es[0].setAttribute(%s,'true');return true})()'''%tuple(json.dumps(x,ensure_ascii=False) for x in (selector,text,text,attr,attr,attr)))
def tab(name,kind):
 selector='[data-category-tab="'+kind+'"]'
 active=ev("document.querySelector("+json.dumps(selector)+")?.getAttribute('data-wuic-attrs')")
 if active != 'activated':click(selector)
 return wait(lambda:(r if r['rows'] and r['rows'][0]['kind']==kind else (r if any(t in r['text'] for t in ['没有足够','数据不足','暂无数据','搜索量不足','不满足','没有数据','无法提供','发生了错误','尚無可用資料','데이터가 없습니다']) else None)) if (r:=snap()) else None,25)
def maximize(r):
 label=next((t for t in r['selectors'] if t.startswith('单页显示')),None)
 if not label or label=='单页显示100个':return
 click('[data-category-size] > div')
 click('[data-category-size] [class*="_overlay-wrapper_1dsck_"] > div:nth-child(4)')
 wait(lambda:ev('''[...document.querySelectorAll('[class*="_label_1y81n_"]')].some(e=>e.innerText==='单页显示100个')'''))
 time.sleep(.35)
def save_raw(code,kind,page,r):
 p=OUT/f'raw/{code}/{kind}_{ATTEMPT}_{page}.json.gz';p.parent.mkdir(parents=True,exist_ok=True)
 with gzip.open(p,'wt',encoding='utf-8') as f:json.dump(r,f,ensure_ascii=False)
 return {'path':str(p.relative_to(OUT)),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
def collect_tab(code,name,kind):
 r=tab(name,kind);
 if '发生了错误' not in r['text']:maximize(r);r=snap()
 pages=[];rows=[];seen=set();page=1
 while True:
  if parse_qs(urlsplit(r['url']).query).get('c_code')!=[code]:raise RuntimeError('分类编号变化')
  evidence=save_raw(code,kind,page,r);pages.append(evidence)
  for row in r['rows']:
   if row['kind']!=kind:raise RuntimeError('榜单类型不匹配')
   identity=(row['rank'],row['url'] or row['title'])
   if identity in seen:raise RuntimeError('重复分页记录')
   seen.add(identity);row['page']=page;rows.append(row)
  nums=[int(p['text']) for p in r['pagination']]
  if not nums or max(nums)<=page:break
  page+=1;old=[(x['rank'],x['title']) for x in r['rows']]
  mark_text('a',str(page),'data-collect-page');click('[data-collect-page]')
  r=wait(lambda:(a if a['rows'] and [(x['rank'],x['title']) for x in a['rows']]!=old else None) if (a:=snap()) else None,25)
 return {'status':'complete' if rows else ('page_error' if '发生了错误' in r['text'] else 'data_unavailable'),'rows':rows,'pages':pages,'selectors':r['selectors'],'notice':None if rows else r['text']}
def fast_route(route,previous):
 cols=ensure_menu();common=0
 if previous:
  for a,b in zip(previous['indices'][:-1],route['indices'][:-1]):
   if a!=b:break
   common+=1
 for depth,(name,index) in enumerate(zip(route['names'],route['indices'])):
  branch=depth<len(route['names'])-1 or route.get('is_branch',False)
  if depth<common and len(cols)>depth+1:continue
  ok=ev('''(()=>{document.querySelectorAll('[data-category-node]').forEach(e=>e.removeAttribute('data-category-node'));const c=[...document.querySelectorAll('div[class*="_container_rv7uz_"]')][%d];const e=c?.children[%d];if(!e||e.innerText.trim()!==%s||e.className.includes('disabled')||!!e.querySelector('i[title="arrow-right"]')!==%s)return false;e.scrollIntoView({block:'nearest',inline:'nearest'});e.setAttribute('data-category-node','true');return true})()'''%(depth,index,json.dumps(name,ensure_ascii=False),'true' if branch else 'false'))
  if not ok:raise RuntimeError('分类路径核验失败')
  click('[data-category-node]')
  if branch:cols=wait(lambda:(a if len(a)>depth+1 else None) if (a:=columns()) else None)
