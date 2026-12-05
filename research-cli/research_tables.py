from pathlib import Path
import json,csv,re,hashlib
from datetime import datetime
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

def render_tables(root,m):
 P=Path(root);routes=[];summary=[];prods=[];keys=[]
 for key,e in m['results'].items():
  d=json.loads((P/e['file']).read_text());base={'分类编号':e['c_code'],'分类路径':' > '.join(e['names']),'韩文分类路径':' > '.join(e.get('names_ko',[])),'分类位置':key,'采集时间':d['observed_at'],'统计窗口':'过去30天（页面LAST_31_1_DAYS）','来源地址':d['url']}
  routes.append({**base,'商品条数':e['products'],'关键词条数':e['keywords'],'商品状态':STATUS_ZH.get(e['product_status'],e['product_status']),'关键词状态':STATUS_ZH.get(e['keyword_status'],e['keyword_status'])})
  summary.append({**base,**metric_fields(d['summary']),'页面Search占比':(d.get('chart_shares') or {}).get('Search'),'页面Ad占比':(d.get('chart_shares') or {}).get('Ad')})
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
 skipped=[{'分类编号':e['c_code'],'分类路径':' > '.join(e.get('names',e.get('names_ko',[]))),'状态':'需要订阅，已跳过','采集时间':e['observed_at'],'来源地址':e.get('url',''),'原始证据':e['evidence']['path']} for e in m.get('skipped',{}).values()]
 return dict([('分类目录',routes),('分类概览',summary),('商品榜单',prods),('关键词搜索量',keys),('跳过分类',skipped)])
