from wing_category_runtime import *
from wing_category_collect import fast_route,mark_text,now
from urllib.parse import urlsplit,parse_qs
import csv
LITE='''({url:location.href,title:document.title,breadcrumb:[...document.querySelectorAll('[class*="_category-wrapper_"] p')].map(e=>e.innerText.trim()),heap_used:performance.memory?.usedJSHeapSize||null,dom_nodes:document.getElementsByTagName('*').length})'''
def lite():return ev(LITE)
def catalog_write(routes,codes,status):
 rows=[{'分类编号':codes[k]['c_code'],'完整分类路径':' > '.join(r['names']),'位置索引':k,'分类层级':len(r['names'])-1,'来源URL':codes[k]['url'],'核验时间':codes[k]['observed_at']} for r in routes if (k:='.'.join(map(str,r['indices']))) in codes]
 p=OUT/'分类编号目录.csv';tmp=p.with_suffix('.tmp')
 with tmp.open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=['分类编号','完整分类路径','位置索引','分类层级','来源URL','核验时间']);w.writeheader();w.writerows(rows)
 tmp.replace(p);write('分类编号目录.json',{'status':status,'total':len(routes),'verified':len(codes),'routes':[codes['.'.join(map(str,r['indices']))] for r in routes if '.'.join(map(str,r['indices'])) in codes]})
 write('two_phase_run.json',{'phase':'category_codes','status':status,'verified_codes':len(codes),'total_leaf_routes':len(routes),'updated_at':now(),'dataset_status':'waiting_for_all_category_codes'})
def run_codes():
 routes=sorted(read('taxonomy_v2.json')['leaves'],key=lambda r:r['indices']);codes={}
 for r in routes:
  key='.'.join(map(str,r['indices']));e=read('code_map/'+key+'.json')
  if e and e['names']==r['names'] and e['indices']==r['indices'] and parse_qs(urlsplit(e['url']).query).get('c_code')==[e['c_code']]:codes[key]=e
 m=read('manifest.json');m['status']='awaiting_category_codes';write('manifest.json',m)
 catalog_write(routes,codes,'running');previous=None;new_count=0
 print('CODE_START '+str(len(codes))+'/'+str(len(routes)),flush=True)
 for r in routes:
  key='.'.join(map(str,r['indices']))
  if key in codes:continue
  try:
   fast_route(r,previous);mark_text('.coupang-category-tree__root button','按照'+r['names'][-1]+'选择','data-category-apply');click('[data-category-apply]')
   page=wait(lambda:(a if a['breadcrumb']==r['names'] else None) if (a:=lite()) else None,20)
   if PROFILE['expected_title'] not in page['title']:raise RuntimeError('店铺身份不符，停止')
   code=parse_qs(urlsplit(page['url']).query).get('c_code',[None])[0]
   if not code or not code.isdigit():raise RuntimeError('页面没有合法c_code，不猜测')
   e={**r,'c_code':code,'url':page['url'],'observed_at':now(),'verification':page};write('code_map/'+key+'.json',e);codes[key]=e;previous=r;new_count+=1
   catalog_write(routes,codes,'running');print(f"CODE {len(codes)}/{len(routes)} {code} {' > '.join(r['names'])}",flush=True)
   time.sleep(1)
   if new_count%20==0:
    before=lite();browser.call('navigate',{'url':page['url']});wait(lambda:(a if a['breadcrumb']==r['names'] else None) if (a:=lite()) else None,25);time.sleep(8);after=lite();write('diagnostics/code_reload_'+code+'.json',{'before':before,'after':after,'at':now()});previous=None
    if after.get('heap_used') and after['heap_used']>1500000000:raise RuntimeError('重载后内存仍超1.5GB，主动停止')
  except Exception as e:
   catalog_write(routes,codes,'interrupted');write('code_phase_failure.json',{'route':r,'error':str(e),'at':now()});raise
 catalog_write(routes,codes,'complete');print('ALL_CATEGORY_CODES_VERIFIED '+str(len(codes)),flush=True)
