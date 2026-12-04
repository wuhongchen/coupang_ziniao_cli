from pathlib import Path
import json,csv
from datetime import datetime
from wing_category_runtime import OUT as P
from research_tables import render_tables,metric_fields,STATUS_ZH

def export():
 m=json.loads((P/'manifest.json').read_text());tables=render_tables(P,m)
 for name,rows in tables.items():
  fields=list(dict.fromkeys(k for row in rows for k in row));tmp=P/(name+'.csv.tmp')
  with tmp.open('w',encoding='utf-8-sig',newline='') as f:
   w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
  tmp.replace(P/(name+'.csv'))
 routes=tables['分类目录'];prods=tables['商品榜单'];keys=tables['关键词搜索量'];skipped=tables['跳过分类']
 report={'status':m['status'],'routes':len(routes),'skipped':len(skipped),'total_routes':m['total_routes'],'unique_codes':len({x['分类编号'] for x in routes}),'products':len(prods),'keywords':len(keys),'failures':m['failures'],'updated_at':datetime.now().astimezone().isoformat()}
 (P/'table_status.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));print(json.dumps(report,ensure_ascii=False))
if __name__=='__main__':export()
