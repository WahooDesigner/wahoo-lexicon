"""万豪维基词频复算：只使用本项目自制工具生成的逐词正文统计。"""
from pathlib import Path
import argparse,csv,gzip,hashlib,json

def estimate(rows,fallback=10,scale=1000):
    values={};methods={}
    for row in rows:
        word=row['词条']
        enough=int(row['长词优先次数'])>=5 and int(row['长词优先文档数'])>=3
        values[word]=max(1,round(float(row['加权每百万汉字'])*scale)) if enough else fallback
        methods[word]='正文统计估值' if enough else '证据不足，最后补基础值'
    return values,methods,{}

def calibrate(rows,alpha,initial,cap=0):
    if alpha!=0:raise ValueError('当前模型只使用本次正文统计结果')
    return dict(initial),{r['词条']:'采用本次正文统计结果，不叠加二次校准' for r in rows}

def load(path):
    with gzip.open(path,'rt',encoding='utf-8',newline='') as f:return list(csv.DictReader(f,delimiter='\t'))

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--module',type=Path,default=Path(__file__).resolve().parents[1]/'candidates/wahoo_wiki')
    ap.add_argument('--output',type=Path,help='另存到尚不存在的文件')
    args=ap.parse_args();meta=args.module/'metadata/initial-frequency-20261228'
    model=json.loads((meta/'model.json').read_text('utf-8'));p=meta/'records.tsv.gz'
    if hashlib.sha256(p.read_bytes()).hexdigest()!=model['records_sha256']:raise ValueError('正文证据摘要不符')
    rows=load(p)
    if len(rows)!=len({r['词条'] for r in rows}):raise ValueError('重复词条')
    initial,methods,_=estimate(rows,model['fallback'],model['scale'])
    values,reasons=calibrate(rows,model['alpha'],initial,model['cap'])
    for row in rows:
        word=row['词条']
        if any(c.isdecimal() for c in word) or not row['拼音']:raise ValueError('词形或拼音无效')
        if (initial[word],methods[word],values[word],reasons[word])!=(int(row['初始词频']),row['初值依据'],int(row['最终词频']),row['校准依据']):raise ValueError('逐词复算不符：'+word)
    head,body=(args.module/'wahoo_wiki.dict.yaml').read_text('utf-8').split('...\n',1)
    if 'vocabulary: wahoo_wiki_essay' not in head:raise ValueError('缺失词频引用')
    if body.splitlines()!=[r['词条']+'\t'+r['拼音'] for r in rows]:raise ValueError('正文证据与词库不符')
    result=''.join(r['词条']+'\t'+str(values[r['词条']])+'\n' for r in rows).encode('utf-8')
    if hashlib.sha256(result).hexdigest()!=model['essay_sha256']:raise ValueError('词频摘要不符')
    if args.output:
        with args.output.open('xb') as f:f.write(result)
    elif (args.module/'wahoo_wiki_essay.txt').read_bytes()!=result:raise ValueError('词频内容不符')
    print('自制工具正文统计与全部词频复算通过：',len(rows))
if __name__=='__main__':main()
