"""Read downloaded official XLSX catalogues without trusting worksheet dimensions."""
import hashlib,json,re,zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

NS={'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
def import_catalog(source,destination,chunk_size=100):
 source=Path(source);destination=Path(destination)
 if chunk_size<1:raise ValueError('chunk-size须为正整数')
 if destination.exists():raise ValueError('输出目录已存在，请使用新目录')
 digest=hashlib.sha256(source.read_bytes()).hexdigest();routes={};raw_rows=0
 with zipfile.ZipFile(source) as z:
  shared=[]
  if 'xl/sharedStrings.xml' in z.namelist():
   shared=[''.join(t.text or '' for t in si.findall('.//m:t',NS)) for si in ET.fromstring(z.read('xl/sharedStrings.xml'))]
  for sheet in sorted(z.namelist()):
   if not re.fullmatch(r'xl/worksheets/sheet\d+.xml',sheet):continue
   with z.open(sheet) as f:
    for _,node in ET.iterparse(f,events=['end']):
     if node.tag!='{'+NS['m']+'}c':continue
     if re.fullmatch(r'A\d+',node.get('r','')):
      v=node.find('m:v',NS)
      text=(''.join(t.text or '' for t in node.findall('.//m:t',NS)) if node.get('t')=='inlineStr' else shared[int(v.text)] if v is not None and node.get('t')=='s' else v.text if v is not None else '')
      match=re.fullmatch(r'\s*\[(\d+)\]\s*(.+)',text or '')
      if match:
       code,path=match.groups();names=[s.strip() for s in path.split('>')];raw_rows+=1
       if code in routes and routes[code]['names_ko']!=names:raise ValueError('同一分类编号对应不同路径：'+code)
       routes[code]={'c_code':code,'names_ko':names,'source_file':source.name,'source_sha256':digest,'verification_method':'official_category_excel','url':'https://wing.coupang.com/tenants/business-insight/category-analysis/detail?c_code='+code+'&preset=LAST_31_1_DAYS'}
     node.clear()
 if not routes:raise ValueError('未在官方表A列找到[分类编号] 分类路径')
 if len({r['names_ko'][0] for r in routes.values()})!=1:raise ValueError('请按一级分类分别导入官方文件')
 data={'status':'complete','total':len(routes),'verified':len(routes),'verification_scope':'官方编号目录；页面权限与榜单仍须逐类核验','routes':list(routes.values())}
 destination.mkdir(parents=True)
 def write(name,value):(destination/name).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
 write('catalog.json',data);parts=[]
 for start in range(0,len(routes),chunk_size):
  part=data['routes'][start:start+chunk_size];name=f'part_{start//chunk_size:03d}.json';write(name,{**data,'total':len(part),'verified':len(part),'routes':part});parts.append(name)
 return {'status':'complete','source_rows':raw_rows,'categories':len(routes),'chunks':parts,'directory':str(destination)}
