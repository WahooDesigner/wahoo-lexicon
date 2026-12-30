"""验证及构建独立维基来源模块；仅依赖公开锁定数据。"""
import argparse, csv, gzip, hashlib, json, re, subprocess, sys
from pathlib import Path
from collections import defaultdict
from urllib.parse import quote
import build_wiki_frequency as frequency
import current_source

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def rows(p):
    with gzip.open(p, 'rt', encoding='utf-8', newline='') as f: return list(csv.DictReader(f, delimiter='\t'))
def verify(root):
    module = root/'candidates/wahoo_wiki'
    lock = json.loads((module/'sources.lock.json').read_text('utf-8'))
    for name, info in lock['文件'].items():
        p = (module/name).resolve()
        if not p.is_relative_to(module.resolve()) or sha(p) != info['sha256']:
            raise ValueError('维基文件锁不符：'+name)
    expected = set(lock['文件']) | {'sources.lock.json'}
    actual = {p.relative_to(module).as_posix() for p in module.rglob('*') if p.is_file()}
    if actual != expected: raise ValueError('维基模块文件未完整锁定')
    if sha(root/lock['词频复现工具']['路径']) != lock['词频复现工具']['sha256']:
        raise ValueError('词频复现工具锁不符')
    current_source.validate(module)
    current_text = (module/'wahoo_wiki.dict.yaml').read_text('utf-8')
    text = current_text
    head, body = text.split('...\n', 1); records = body.splitlines()
    prov = rows(module/'provenance.tsv.gz')
    specs=frequency.batch_specs(module)
    if len(prov) != sum(s['record_count'] for s in specs) or not set(records).issubset({p['词条']+'\t'+p['拼音'] for p in prov}):
        raise ValueError('源主表与逐条来源不符')
    source_lines = text.splitlines()
    if any(int(p['输出行号']) <= 0 for p in prov):
        raise ValueError('来源行号不符')
    if len({p['词条'] for p in prov}) != len(prov): raise ValueError('重复词形')
    for p in prov:
        if any(c.isdecimal() for c in p['词条']) or not re.fullmatch('[a-z]+(?: [a-z]+)*',p['拼音']):
            raise ValueError('数字词或无效编码：'+p['词条'])
    evidence = rows(module/'metadata/title-attribution-20261228/records.tsv.gz')
    initial_count=specs[0]['record_count']
    if [(p['词条'],p['拼音']) for p in evidence] != [(p['词条'],p['拼音']) for p in prov[:initial_count]]:
        raise ValueError('标题证据覆盖不符')
    for p, original in zip(evidence,prov):
        start=int(p['截取起点']); end=start+int(p['截取长度'])
        if (p['维基百科标题'][start:end] != p['词条'] or p['维基百科标题'] != original['维基原始标题或示例']
                or p['页面链接'] != original['维基页面链接'] or int(p['标题行号']) < 1):
            raise ValueError('标题截取或署名链接不符')
    offset=initial_count
    for spec in specs[1:]:
        for key in ['title_evidence','reading_adjustments','admission']:
            path=(module/spec[key]).resolve()
            if not path.is_relative_to(module.resolve()) or spec[key] not in lock['文件']:raise ValueError('追加证据路径未锁定')
        added=rows(module/spec['title_evidence']);chunk=prov[offset:offset+spec['record_count']]
        if [(p['词条'],p['拼音']) for p in added]!=[(p['词条'],p['拼音']) for p in chunk]:
            raise ValueError('追加批次标题证据覆盖不符')
        for row,original in zip(added,chunk):
            hits=0
            for label,site in [('维基百科','zh.wikipedia.org'),('维基词典','zh.wiktionary.org')]:
                title=row[label+'标题'];line=row[label+'行号'];url=row[label+'链接']
                if title:
                    if title!=row['词条'] or int(line)<1 or url!='https://'+site+'/wiki/'+quote(title,safe=''):
                        raise ValueError('追加标题或署名链接不符：'+row['词条'])
                    hits+=1
                elif line or url:raise ValueError('无标题却有行号或链接')
            if not hits:raise ValueError('追加词缺少标题证据')
            if row['维基百科标题']!=original['维基原始标题或示例'] or row['维基百科链接']!=original['维基页面链接']:
                raise ValueError('追加来源与标题证据不符')
        offset+=len(added)
    data,rebuilt=frequency.reconstruct(module)
    if [p['词条']+'\t'+p['拼音'] for p in data] != records:
        raise ValueError('词频证据覆盖不符')
    if (module/'wahoo_wiki_essay.txt').read_bytes()!=rebuilt:raise ValueError('词频表与复算不符')
    text = current_text
    source_lines = text.splitlines()
    records = text.split('...\n', 1)[1].splitlines()
    routing=json.loads((module/lock.get('当前分流清单','metadata/mixed-routing-20261228.json')).read_text('utf-8'))
    expected=[{'source_line':i,'source_record':line} for i,line in enumerate(source_lines,1)
              if '\t' in line and re.search('[A-Za-z]',line.split('\t')[0])]
    if routing['records']!=expected or routing['source_sha256']!=sha(module/'wahoo_wiki.dict.yaml'):
        raise ValueError('精确混合词分流清单不符')
    if len(expected)!=lock.get('运行记录数',{}).get('mixed',28): raise ValueError('混合词数量不符')
    if len(records)-len(expected)!=lock.get('运行记录数',{}).get('chinese',57805):raise ValueError('中文词数量不符')
    return text,routing

def mixed_schema(version,routing):
    syllables=set()
    for row in routing['records']:
        text,code=row['source_record'].split('\t')
        remaining=re.sub(r'[^A-Za-z\u3400-\u9fff]','',text).lower()
        for token in code.split():
            if not remaining: raise ValueError('混合词对齐失败')
            if remaining[0].isascii():
                if not remaining.startswith(token): raise ValueError('英文编码未对齐：'+text)
                remaining=remaining[len(token):]
            else:
                if len(token)>1: syllables.add(token)
                remaining=remaining[1:]
        if remaining: raise ValueError('混合词剩余字形：'+text)
    initials=defaultdict(set)
    for syllable in syllables:
        initials[syllable[0]].add(syllable)
        if syllable[:2] in ('zh','ch','sh'): initials[syllable[:2]].add(syllable)
    algebra=''.join('    - derive/^(?:'+'|'.join(sorted(v))+')$/'+k+'/\n' for k,v in sorted(initials.items()))
    return ('schema:\n  schema_id: wahoo_wiki_mixed\n  name: 万豪维基混合词编码\n  version: "'+version+'"\n'
            'speller:\n  alphabet: abcdefghijklmnopqrstuvwxyz\n  delimiter: " \'"\n  algebra:\n'+algebra+
            'translator:\n  dictionary: wahoo_wiki_mixed\n')

def build(folder,lock,helpers):
    root=helpers.ROOT; version=lock['version']; module=root/'candidates/wahoo_wiki'
    text,routing=verify(root); folder.mkdir()
    for name in ('sources.lock.json',*json.loads((module/'sources.lock.json').read_text('utf-8'))['文件']):
        helpers.copy(module/name,folder/'metadata/wahoo_wiki'/name)
    helpers.copy(module/'LICENSE',folder/'LICENSE')
    helpers.copy(module/'NOTICE.md',folder/'NOTICE.md')
    for p in sorted((module/'licenses').glob('*')): helpers.copy(p,folder/'licenses'/p.name)
    helpers.copy(root/'licenses/GPL-3.0.txt',folder/'licenses/GPL-3.0.txt')
    helpers.copy(root/'LICENSE',folder/'licenses/wahoo-runtime/LICENSE')
    helpers.copy(root/'runtime/NOTICE.md',folder/'licenses/wahoo-runtime/NOTICE.md')
    helpers.copy(root/'docs/wiki-loading.md',folder/'docs/wiki-loading.md')
    helpers.copy_runtime(folder,lock)
    helpers.copy(module/'wahoo_wiki_essay.txt',folder/'rime/wahoo_wiki_essay.txt')
    main=text.splitlines()
    total_count=len(text.split('...\n',1)[1].splitlines());mixed_count=len(routing['records']);chinese_count=total_count-mixed_count
    for row in routing['records']: main[row['source_line']-1]=''
    helpers.write(folder/'rime/wahoo_wiki.dict.yaml',helpers.version_dictionary('\n'.join(main)+'\n','wahoo_wiki',version))
    mixed=('---\nname: wahoo_wiki_mixed\nversion: "'+version+'"\nsort: by_weight\nvocabulary: wahoo_wiki_essay\n...\n'+
           ''.join(row['source_record']+'\n' for row in routing['records']))
    helpers.write(folder/'rime/wahoo_wiki_mixed.dict.yaml',mixed)
    helpers.write(folder/'rime/wahoo_wiki.schema.yaml',helpers.schema('wiki',version).replace('name: 万豪简体','name: 万豪维基'))
    helpers.write(folder/'rime/wahoo_wiki_mixed.schema.yaml',mixed_schema(version,routing))
    helpers.write(folder/'rime/default.custom.yaml','patch:\n  schema_list:\n    - schema: wahoo_wiki\n')
    helpers.write(folder/'VERSION',version+'\n')
    helpers.write(folder/'README.md',f"""# Wahoo Lexicon v{version} · 万豪维基来源词库

维基来源词库及词频表补充维基词汇6,741条。\n\n{total_count:,}条词形与项目拼音，基础词频独立维护。{chinese_count:,}条不含ASCII字母的记录与{mixed_count}条英文／混合词分开加载；不转换字形，不自动并入简繁主库。本包不是维基词典全文，拼音由项目整理。标题资料、词频和逐条证据按CC BY-SA 4.0分发，许可全文见LICENSE，来源与具体范围见NOTICE.md。

复制完整rime/到独立Rime测试用户目录，部署并选择“万豪维基”。已存在default.custom.yaml时请自行合并方案列表，勿直接覆盖。此独立方案只服务本模块词条；无需修改已安装的日常简繁方案。完整加载说明见docs/wiki-loading.md。

词频来自本批万豪自制工具对语料逐词统计后的估值；证据不足者最后补初值10，再统一乘2.853889匹配简体主库尺度（最终基础值29）。估值不等于实际输入次数。词频资源wahoo_wiki_essay.txt与两个运行词典必须配套部署，不能把完整源表与分流表重复加载。

最小方案关闭用户学习和补全，依赖支持模块自动加载及Component.ScriptTranslator的librime-lua。lua/wahoo_mixed.lua只过滤混合词组句候选，源码随包提供，采用LGPL第3版；模块许可、署名及GPL引用全文见licenses/。

本包源码与逐条来源保存在metadata/wahoo_wiki/。发行附件对应同名Git标签v{version}；本地构建以实际源码为准。检出该标签后使用Python 3.12运行python tools/build_release.py --output-dir reports/release-build可重建。逐文件哈希见build-manifest.json。项目：https://github.com/WahooDesigner/wahoo-lexicon 。
""")
    helpers.write_json(folder/'metadata/profile.json',{'version':version,'module':'wiki','source':'初始批次用户声明zhwiktionary标题，追加批次取zhwiki或zhwiktionary同名标题；逐批保留证据','schema':'wahoo_wiki','dictionaries':['wahoo_wiki.dict.yaml','wahoo_wiki_mixed.dict.yaml'],'automatic_script_conversion':False,'cross_baseline_loading':False,'data_license':'CC-BY-SA-4.0'})
    helpers.write_json(folder/'build-manifest.json',{'version':version,'channel':lock['channel'],'module':'wiki','source_repository':'https://github.com/WahooDesigner/wahoo-lexicon','source_tag':'v'+version,'release_lock_sha256':sha(root/'release.json'),'builder_sha256':sha(Path(__file__)),'files':{p.relative_to(folder).as_posix():sha(p) for p in sorted(folder.rglob('*')) if p.is_file()}})

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--check',action='store_true');parser.parse_args()
    verify(Path(__file__).resolve().parents[1]);print('维基来源、词频、许可锁和精确分流检查通过')
