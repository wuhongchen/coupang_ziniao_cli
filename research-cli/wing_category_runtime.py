"""Runtime configured by wing-research, never from machine-specific constants."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit
import sys,json,time,os,hashlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
import ziniao_exports as browser
from export_profiles import browser_lease
ROOT=OUT=None
PROFILE={}
ROOT_CATEGORY=None
BACKGROUND=False

def configure(root,out,profile,target_id,root_category,background=False):
 global ROOT,OUT,PROFILE,ROOT_CATEGORY,BACKGROUND
 BACKGROUND=background
 ROOT=Path(root);OUT=Path(out);PROFILE={**profile,'target_id':target_id};ROOT_CATEGORY=root_category
 OUT.mkdir(parents=True,exist_ok=True);browser.configure_runtime(ROOT,PROFILE)
 # Modules historically import runtime constants; keep repeated in-process runs scoped.
 for name in ('wing_category_collect','wing_category_data_urls','wing_category_codes','wing_category_discover_v2'):
  module=sys.modules.get(name)
  if module:
   for key in ('ROOT','OUT','PROFILE','ROOT_CATEGORY'):setattr(module,key,globals()[key])
 if 'wing_category_tables' in sys.modules:sys.modules['wing_category_tables'].P=OUT

def write(path,data):
 p=OUT/path;p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_suffix(p.suffix+'.tmp');tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2));tmp.replace(p)
def read(path,default=None):
 p=OUT/path;return json.loads(p.read_text()) if p.exists() else default
def ev(js):return browser.evaluate(js)
def click(selector):
 if BACKGROUND:
  args=json.dumps([selector,PROFILE['expected_title']],ensure_ascii=False)
  def attempt():
   return ev('''(([s,title])=>{if(location.hostname!=='wing.coupang.com'||location.pathname!=='/tenants/business-insight/category-analysis/detail'||!document.title.includes(title))throw Error('页面或店铺变化，停止');const es=[...document.querySelectorAll(s)].filter(e=>{const r=e.getBoundingClientRect();return r.width&&r.height&&getComputedStyle(e).visibility!=='hidden'});if(!es.length)return false;if(es.length!==1||es[0].disabled||es[0].getAttribute('aria-disabled')==='true')throw Error('控件不唯一或不可用，停止');es[0].click();return true})('''+args+')')
  return wait(attempt,10)
 if ev("document.visibilityState") != 'visible':
  raise RuntimeError('采集标签页未激活，请切换到本轮采集标签后续跑')
 info=ev("({url:location.href,title:document.title})")
 u=urlsplit(info['url'])
 if u.hostname!='wing.coupang.com' or not u.path.startswith('/tenants/business-insight/category-analysis') or PROFILE['expected_title'] not in info['title']:raise RuntimeError('店铺或页面模块变化，停止点击')
 return browser.click(selector)
def wait(fn,seconds=20):
 end=time.monotonic()+seconds
 while True:
  value=fn()
  if value:return value
  if time.monotonic()>end:raise RuntimeError('页面等待超时，不猜测或填零')
  time.sleep(.35)
def columns():return ev('''[...document.querySelectorAll('div[class*="_container_rv7uz_"]')].map((e,i)=>({index:i,nodes:[...e.children].map(n=>({name:n.innerText.trim(),disabled:n.className.includes('disabled'),children:!!n.querySelector('i[title="arrow-right"]')}))}))''')
def ensure_menu():
 # Wing positions the portal when opening it; scrolling a node cannot repair
 # a portal anchored above the viewport after the previous results page scrolled.
 ev("window.scrollTo({top:0,behavior:'instant'})")
 es=ev('''(()=>{const es=[...document.querySelectorAll('.context-trigger-filter')].filter(e=>e.innerText.trim()==='全部类目');if(es.length!==1)throw Error('类目筛选器不唯一');es[0].setAttribute('data-category-menu','true');return es[0].getAttribute('aria-selected')})()''')
 if es=='true' and ev("(document.querySelector('.coupang-category-tree__root')?.getBoundingClientRect().top??0)<0"):
  click('[data-category-menu="true"]');es='false'
 if es!='true':click('[data-category-menu="true"]')
 return wait(lambda:columns())
def mark_node(depth,name):
 result=ev('''(()=>{document.querySelectorAll('[data-category-node]').forEach(e=>e.removeAttribute('data-category-node'));const c=[...document.querySelectorAll('div[class*="_container_rv7uz_"]')][%d];if(!c)return 0;const es=[...c.children].filter(e=>e.innerText.trim()===%s&&!e.className.includes('disabled'));if(es.length===1){es[0].scrollIntoView({block:'nearest',inline:'nearest'});es[0].setAttribute('data-category-node','true')}return es.length})()'''%(depth,json.dumps(name,ensure_ascii=False)))
 if result!=1:raise RuntimeError('分类节点不可唯一访问：'+name)
def open_path(path):
 ensure_menu()
 for depth,name in enumerate(path):
  mark_node(depth,name);click('[data-category-node="true"]')
  if depth<len(path)-1:wait(lambda:len(columns())>depth+1)
 return columns()
