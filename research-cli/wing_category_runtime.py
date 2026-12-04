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

def configure(root,out,profile,target_id,root_category):
 global ROOT,OUT,PROFILE,ROOT_CATEGORY
 ROOT=Path(root);OUT=Path(out);PROFILE={**profile,'target_id':target_id};ROOT_CATEGORY=root_category
 OUT.mkdir(parents=True,exist_ok=True);browser.configure_runtime(ROOT,PROFILE)

def write(path,data):
 p=OUT/path;p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_suffix(p.suffix+'.tmp');tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2));tmp.replace(p)
def read(path,default=None):
 p=OUT/path;return json.loads(p.read_text()) if p.exists() else default
def ev(js):return browser.evaluate(js)
def click(selector):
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
 es=ev('''(()=>{const es=[...document.querySelectorAll('.context-trigger-filter')].filter(e=>e.innerText.trim()==='全部类目');if(es.length!==1)throw Error('类目筛选器不唯一');es[0].setAttribute('data-category-menu','true');return es[0].getAttribute('aria-selected')})()''')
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
