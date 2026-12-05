"""Descriptive category research: volume, directional growth and sample concentration."""
import collections,json
from pathlib import Path
from research_data import numeric,inside,save_csv
from research_audit import audit

TEXTILE_BRANCHES={'床上用品','地毯/垫子','窗帘/床帘','靠垫/坐垫','布艺小物/布套'}
def value(metrics,label):return next((numeric(m.get('value')) for m in metrics if m['label'].replace('\n','')==label),None)
def growth(metrics,label):
 m=next((m for m in metrics if m['label'].replace('\n','')==label),{})
 number=numeric(m.get('change'))
 return number*(-1 if m.get('direction')=='down' else 1) if number is not None and m.get('direction') in ('up','down') else None

def deduplicate(rows):
 best={}
 for row in rows:
  key=row['word']
  if key not in best or (row.get('clicks') or 0)>(best[key].get('clicks') or 0):best[key]=row
 return list(best.values())

def analyze(directories,destination,focus,min_search=10000,min_clicks=3000,min_growth=5):
 destination=Path(destination)
 if destination.exists():raise ValueError('分析输出目录已存在，请使用新目录')
 if min_search<0 or min_clicks<0:raise ValueError('筛选门槛不能为负数')
 checked=audit(directories)
 if checked['status']!='verified':raise ValueError('数据核对未通过，请先运行audit查看问题；不发布分析')
 categories=[];keywords=[]
 for directory in directories:
  root=Path(directory);m=json.loads((root/'manifest.json').read_text())
  for e in m['results'].values():
   d=json.loads(inside(root,e['file']).read_text());ps=d['products']['rows'];clicks=[value(r['metrics'],'点击量') or 0 for r in ps];total=sum(clicks)
   c={'code':e['c_code'],'root':d['breadcrumb'][0],'path':' > '.join(d['breadcrumb']),'breadcrumb':d['breadcrumb'],'exposure':value(d['summary'],'搜索曝光量'),'clicks':value(d['summary'],'点击量'),'exposure_growth':growth(d['summary'],'搜索曝光量'),'click_growth':growth(d['summary'],'点击量'),'product_rows':len(ps),'keyword_rows':len(d['keywords']['rows']),'top5_sample_click_share':sum(sorted(clicks,reverse=True)[:5])/total if total else None,'observed_at':d['observed_at'],'source':d['url']}
   shares=d.get('chart_shares') or {};c.update(search_share_pct=shares.get('Search'),ad_share_pct=shares.get('Ad'))
   categories.append(c)
   for r in d['keywords']['rows']:
    keywords.append({'word':r['title'],'code':c['code'],'root':c['root'],'path':c['path'],'breadcrumb':c['breadcrumb'],'search':value(r['metrics'],'搜索量'),'growth':growth(r['metrics'],'搜索量'),'exposure':value(r['metrics'],'搜索曝光量'),'clicks':value(r['metrics'],'点击量'),'click_growth':growth(r['metrics'],'点击量'),'price':value(r['metrics'],'平均价格'),'observed_at':d['keywords']['pages'][int(r.get('page',1))-1].get('archived_at',d['observed_at']),'source':d['url']})
 def matches(c,f):return len(c['breadcrumb'])>1 and c['breadcrumb'][1] in TEXTILE_BRANCHES if f=='家纺' else f in c['path']
 groups={'全部':categories,**{f:[c for c in categories if matches(c,f)] for f in focus}}
 report={'counts':checked['counts'],'capture_dates':checked['capture_dates'],'thresholds':{'min_search':min_search,'min_clicks':min_clicks,'min_growth':min_growth},'categories':categories,'keywords':deduplicate(keywords),'groups':{}}
 lines=['# 品类与关键词分析','', '本报告只描述已采集范围内的曝光、点击、搜索与变化。点击不是销量，页面平均价不是成交均价，不能推导利润或转化率。','', '同词跨类目保留对应范围内点击最高的一条，绝不相加；韩文空格差异分别保留。变化方向未知时不填0。变化比例的具体对比周期未经确认。跨日采集的过去30天滚动窗口不视为同一时点。','', '家纺为床品、地毯/垫子、窗帘/床帘、靠垫/坐垫、布艺小物/布套五分支，含配件等相邻品类。商品前5点击占比仅针对已展示商品行，不是平台市场份额。','',f"覆盖 {len(categories)} 个类目、{checked['counts'].get('products',0)} 条商品、{len(keywords)} 条关键词。暂无数据榜单 {len(checked['empty_tabs'])} 份。",'']
 def fmt(x,pct=False):return '未知' if x is None else f'{x:+.2f}%' if pct else f'{x:,.0f}'
 def table(headers,rows):
  lines.extend(['| '+' | '.join(headers)+' |','|'+'|'.join(['---']*len(headers))+'|'])
  lines.extend('| '+' | '.join(str(v).replace('|','/').replace('\n',' ') for v in row)+' |' for row in rows);lines.append('')
 for name,cs in groups.items():
  codes={c['code'] for c in cs};ws=deduplicate([w for w in keywords if w['code'] in codes])
  good=[w for w in ws if w['search'] is not None and w['search']>=min_search and w['growth'] is not None and w['growth']>min_growth and w['clicks'] is not None and w['clicks']>=min_clicks and w['click_growth'] is not None and w['click_growth']>0]
  good.sort(key=lambda w:w['clicks'],reverse=True)
  ranked=sorted(cs,key=lambda c:c['clicks'] or 0,reverse=True)
  rising=sum(c['click_growth'] is not None and c['click_growth']>0 for c in cs);falling=sum(c['click_growth'] is not None and c['click_growth']<0 for c in cs)
  report['groups'][name]={'categories':len(cs),'click_rising':rising,'click_falling':falling,'keyword_candidates':good,'top_categories':ranked[:30]}
  lines.extend(['## '+name,'',f'类目数 {len(cs)}，点击增长类目 {rising}，下降类目 {falling}；类目个数不等于市场增长率。','', '### 类目点击前30',''])
  table(['编号','类目','点击','点击变化','搜索曝光','曝光变化','样本前5点击占比','Search占比','Ad占比'],[[c['code'],c['path'],fmt(c['clicks']),fmt(c['click_growth'],True),fmt(c['exposure']),fmt(c['exposure_growth'],True),fmt(c['top5_sample_click_share']*100,True) if c['top5_sample_click_share'] is not None else '未知',f"{c['search_share_pct']:.2f}%" if c['search_share_pct'] is not None else '未知',f"{c['ad_share_pct']:.2f}%" if c['ad_share_pct'] is not None else '未知'] for c in ranked[:30]])
  lines.extend(['### 搜索与点击同时增长的关键词','',f'筛选门槛：搜索量≥{min_search}，搜索增长>{min_growth}%，类目内点击≥{min_clicks}且点击增长>0。按类目内点击排序，最多展示40条；品牌词、泛词仍需人工筛选。',''])
  table(['关键词','类目','搜索','搜索变化','点击','点击变化','页面平均价₩'],[[w['word'],w['path'],fmt(w['search']),fmt(w['growth'],True),fmt(w['clicks']),fmt(w['click_growth'],True),fmt(w['price'])] for w in good[:40]])
  catmap={c['code']:c for c in cs};divergent=[w for w in good if catmap[w['code']]['click_growth'] is not None and catmap[w['code']]['click_growth']<0]
  if divergent:
   lines.extend(['### 关键词上涨但所在类目下降','', '这些词是细分候选，不能据此宣称整个类目增长。',''])
   table(['关键词','关键词点击变化','类目点击变化'],[[w['word'],fmt(w['click_growth'],True),fmt(catmap[w['code']]['click_growth'],True)] for w in divergent[:15]])
 lines.extend(['## 页面曝光构成','',f"Search/Ad占比有效覆盖 {sum(c['ad_share_pct'] is not None for c in categories)}/{len(categories)} 个类目。",'占比直接保留页面Search/Ad口径，单位为百分比；不将其解释为店铺广告ROAS、点击占比或自然成交占比。不跨类目求和，不因Ad占比高就建议加预算。缺失为未知。',''])
 destination.mkdir(parents=True)
 (destination/'分析报告.md').write_text('\n'.join(lines),encoding='utf-8')
 (destination/'分析数据.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
 (destination/'核对结果.json').write_text(json.dumps(checked,ensure_ascii=False,indent=2),encoding='utf-8')
 save_csv(destination/'类目统计.csv',[{k:v for k,v in c.items() if k!='breadcrumb'} for c in categories])
 save_csv(destination/'关键词去重统计.csv',[{k:v for k,v in w.items() if k!='breadcrumb'} for w in report['keywords']])
 return {'status':'complete','categories':len(categories),'keyword_rows':len(keywords),'unique_keywords':len(report['keywords']),'focus':{k:v['categories'] for k,v in report['groups'].items()},'directory':str(destination)}
