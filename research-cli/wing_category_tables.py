from pathlib import Path
import json,csv,re,hashlib
from datetime import datetime
from wing_category_runtime import OUT as P
STATUS_ZH={'complete':'已采集','data_unavailable':'平台暂无可用数据','page_error':'页面错误'}
def metric_fields(metrics):
 out={}
 for m in metrics:
  label=m['label'].replace('\n','')
  out[label]=m['value']
  if m['change']:
   if m['change'].startswith('价格范围'):out['价格范围']=m['change'].split(':',1)[-1].strip()
   else:out[label+'变化']=({'up':'+','down':'-'}.get(m['direction'],'')+m['change'])
 return out

def export():
 m=json.loads((P/'manifest.json').read_text());routes=[];summary=[];prods=[];keys=[]
 for key,e in m['results'].items():
  d=json.loads((P/e['file']).read_text());base={'分类编号':e['c_code'],'分类路径':' > '.join(e['names']),'韩文分类路径':' > '.join(e.get('names_ko',[])),'分类位置':key,'采集时间':d['observed_at'],'统计窗口':'过去30天（页面LAST_31_1_DAYS）','来源地址':d['url']}
  routes.append({**base,'商品条数':e['products'],'关键词条数':e['keywords'],'商品状态':STATUS_ZH.get(e['product_status'],e['product_status']),'关键词状态':STATUS_ZH.get(e['keyword_status'],e['keyword_status'])})
  summary.append({**base,**metric_fields(d['summary']),'页面Search占比':d.get('chart_shares',{}).get('Search'),'页面Ad占比':d.get('chart_shares',{}).get('Ad')})
  for kind,target in [('products',prods),('keywords',keys)]:
   for r in d[kind]['rows']:
    archive=d[kind]['pages'][int(r.get('page',1))-1].get('archived_at',d['observed_at'])
    row={**base,'采集时间':archive,'排名':r['rank'],('商品名称' if kind=='products' else '关键词'):r['title'],**metric_fields(r['metrics'])}
    if kind=='products':
     row.update(商品ID=(re.search(r'/products/(\d+)',r['url'] or '').group(1) if re.search(r'/products/(\d+)',r['url'] or '') else ''),商品链接=r['url'],图片链接=r['image'])
     rating=re.search(r'评分:\s*([\d.]+)\s*\(([\d,]+)\)',r['info']);launch=re.search(r'推出时间:\s*([\d.]+)',r['info']);row.update(推出时间=launch[1] if launch else '',评分=rating[1] if rating else '',评论数=rating[2] if rating else '')
    else:
     trans=re.search(r'已翻译:\s*([^\n]+)',r['info']);row['页面中文释义']=trans[1] if trans else ''
    target.append(row)
 for name,rows in [('分类目录',routes),('分类概览',summary),('商品榜单',prods),('关键词搜索量',keys)]:
  fields=list(dict.fromkeys(k for row in rows for k in row));tmp=P/(name+'.csv.tmp')
  with tmp.open('w',encoding='utf-8-sig',newline='') as f:
   w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
  tmp.replace(P/(name+'.csv'))
 report={'status':m['status'],'routes':len(routes),'total_routes':m['total_routes'],'unique_codes':len({x['分类编号'] for x in routes}),'products':len(prods),'keywords':len(keys),'failures':m['failures'],'updated_at':datetime.now().astimezone().isoformat()}
 (P/'table_status.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));print(json.dumps(report,ensure_ascii=False))
if __name__=='__main__':export()
