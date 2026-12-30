"""万豪维基词频复算：自制工具正文统计与简体主库尺度校准。"""
from pathlib import Path
import argparse,csv,gzip,hashlib,json,math,statistics
import current_source

def estimate(rows,fallback=10,scale=1000):
    values={};methods={}
    for row in rows:
        word=row['词条']
        enough=int(row['长词优先次数'])>=5 and int(row['长词优先文档数'])>=3
        values[word]=max(1,round(float(row['加权每百万汉字'])*scale)) if enough else fallback
        methods[word]='正文统计估值' if enough else '证据不足，最后补基础值'
    return values,methods,{}

def fit_scale(anchors,base):
    groups={2:[],3:[],4:[]}
    for row in anchors:
        word=row['词条']
        if (len(word) not in groups or int(row['长词优先次数'])<20 or int(row['长词优先文档数'])<10
                or min(int(row['百科计数封顶后']),int(row['评论计数封顶后']))<3 or base.get(word,0)<=0):
            raise ValueError('无效尺度参照词：'+word)
        if int(hashlib.sha256(word.encode()).hexdigest()[:8],16)%5==0:continue
        initial=max(1,round(float(row['加权每百万汉字'])*1000))
        groups[len(word)].append(math.log(base[word]/initial))
    if any(len(v)<30 for v in groups.values()):raise ValueError('尺度参照词不足')
    return round(math.exp(statistics.mean(statistics.median(v) for v in groups.values())),6)

def validate_scale(module,model):
    spec=model['scale_alignment'];p=module/'metadata/initial-frequency-20261228/scale-anchors.tsv.gz'
    if hashlib.sha256(p.read_bytes()).hexdigest()!=spec['anchors_sha256']:raise ValueError('尺度参照证据摘要不符')
    anchors=load(p)
    base={r['词条']:int(r['reference_weight']) for r in anchors}
    if len(anchors)!=len({r['词条'] for r in anchors}):raise ValueError('重复尺度参照词')
    if fit_scale(anchors,base)!=spec['coefficient']:raise ValueError('尺度系数复算不符')
    return spec['coefficient']

def calibrate(rows,coefficient,initial):
    if not math.isfinite(coefficient) or coefficient<=0:raise ValueError('无效尺度系数')
    reason=f'与简体主库同语料参照词统一尺度校准，倍率{coefficient:.6f}'
    return {w:max(1,round(v*coefficient)) for w,v in initial.items()},{r['词条']:reason for r in rows}

def load(path):
    with gzip.open(path,'rt',encoding='utf-8',newline='') as f:return list(csv.DictReader(f,delimiter='\t'))

def batch_specs(module):
    """初始批次及追加批次分别复算，保留各批已有统计证据。"""
    lock=json.loads((module/'sources.lock.json').read_text('utf-8'))
    specs=[{'id':'initial-frequency-20261228','model':'metadata/initial-frequency-20261228/model.json',
            'frequency_records':'metadata/initial-frequency-20261228/records.tsv.gz',
            'record_count':lock.get('初始批次记录数',57833)}]+lock.get('追加批次',[])
    if len({s['id'] for s in specs})!=len(specs):raise ValueError('重复批次')
    for spec in specs:
        if type(spec['record_count']) is not int or spec['record_count']<=0:raise ValueError('批次数量无效')
        for key in ['model','frequency_records']:
            p=(module/spec[key]).resolve()
            if not p.is_relative_to(module.resolve()) or spec[key] not in lock['文件']:raise ValueError('批次路径未锁定')
    return specs

def reconstruct(module, *, historical=False):
    data=[];outputs=[];seen=set()
    for spec in batch_specs(module):
        model=json.loads((module/spec['model']).read_text('utf-8'));p=module/spec['frequency_records']
        if hashlib.sha256(p.read_bytes()).hexdigest()!=model['records_sha256']:raise ValueError('正文证据摘要不符')
        rows=load(p)
        if len(rows)!=spec['record_count']:raise ValueError('批次记录数量不符')
        initial,methods,_=estimate(rows,model['fallback'],model['scale'])
        values,reasons=calibrate(rows,validate_scale(module,model),initial)
        for row in rows:
            word=row['词条']
            if word in seen:raise ValueError('重复词条：'+word)
            seen.add(word)
            if any(c.isdecimal() for c in word) or not row['拼音']:raise ValueError('词形或拼音无效')
            if (initial[word],methods[word],values[word],reasons[word])!=(int(row['初始词频']),row['初值依据'],int(row['最终词频']),row['校准依据']):raise ValueError('逐词复算不符：'+word)
        result=''.join(r['词条']+'\t'+str(values[r['词条']])+'\n' for r in rows).encode('utf-8')
        if hashlib.sha256(result).hexdigest()!=model['essay_sha256']:raise ValueError('批次词频摘要不符')
        data.extend(rows);outputs.append(result)
    raw=(module/'wahoo_wiki.dict.yaml').read_bytes()
    head,body=raw.decode().split('...\n',1)
    if 'vocabulary: wahoo_wiki_essay' not in head:raise ValueError('缺失词频引用')
    current_source.validate(module)
    current_pairs=[tuple(line.split('\t')) for line in body.splitlines()]
    evidence={(r['词条'],r['拼音']):r for r in data}
    if len(evidence)!=len(data) or any(pair not in evidence for pair in current_pairs):
        raise ValueError('当前主表缺少逐词证据')
    data=[evidence[pair] for pair in current_pairs]
    result=''.join(r['词条']+'\t'+r['最终词频']+'\n' for r in data).encode('utf-8')
    return data,result

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--module',type=Path,default=Path(__file__).resolve().parents[1]/'candidates/wahoo_wiki')
    ap.add_argument('--output',type=Path,help='另存到尚不存在的文件')
    args=ap.parse_args();rows,result=reconstruct(args.module)
    if args.output:
        with args.output.open('xb') as f:f.write(result)
    elif (args.module/'wahoo_wiki_essay.txt').read_bytes()!=result:raise ValueError('词频内容不符')
    print('自制工具正文统计与全部词频复算通过：',len(rows))
if __name__=='__main__':main()
