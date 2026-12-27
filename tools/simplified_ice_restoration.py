"""补回雾凇词汇13,769条。"""
from collections import defaultdict
import gzip
import hashlib
import json
import re

METADATA = 'metadata/ice-restoration-20261227'
DICTIONARY = 'wahoo_main.dict.yaml'
ESSAY = 'wahoo_simplified_essay.txt'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(package):
    lock = json.loads((package / METADATA / 'source.lock.json').read_text(encoding='utf-8'))
    raw = (package / METADATA / 'records.json.gz').read_bytes()
    if sha(raw) != lock['records_sha256']:
        raise ValueError('雾凇补词逐条来源哈希错误')
    return lock, json.loads(gzip.decompress(raw))


def suffixes(rows):
    dictionary = ''.join(r['text'] + '\t' + r['code'] + ('\t' + r['percentage'] if r['percentage'] else '') + '\n'
                         for r in rows if r['storage'] == 'explicit')
    frequency = {}
    for row in rows:
        frequency[row['text']] = max(frequency.get(row['text'], 0), row['weight'])
    essay = ''.join(t + '\t' + str(v) + '\n' for t, v in frequency.items())
    return {DICTIONARY: dictionary.encode(), ESSAY: essay.encode()}


def restore_parent(package, name, data):
    path = package / METADATA / 'source.lock.json'
    if not path.exists() or name not in (DICTIONARY, ESSAY):
        return data
    lock, rows = load(package)
    spec = lock['files'][name]
    if sha(data) != spec['after_sha256']:
        return data
    prefix = data[:spec['before_bytes']]
    if sha(prefix) != spec['before_sha256'] or data[len(prefix):] != suffixes(rows)[name]:
        raise ValueError('雾凇补词无法还原原文件：' + name)
    return prefix


def validate(package, historical):
    if not (package / METADATA / 'source.lock.json').exists():
        return historical
    from simplified_frequency import percentage
    from simplified_compaction import make_encoder
    lock, rows = load(package)
    if lock['baseline'] != 'simplified' or set(lock['files']) != {DICTIONARY, ESSAY}:
        raise ValueError('雾凇补词基线或文件范围错误')
    current, parent = {}, {}
    for name, spec in lock['files'].items():
        data = (package / name).read_bytes()
        if sha(data) != spec['after_sha256'] or len(data) != spec['after_bytes']:
            raise ValueError('雾凇补词当前文件哈希错误：' + name)
        current[name] = data
        parent[name] = restore_parent(package, name, data)
    def parse_main(data):
        return [tuple(a) if len(a) == 3 else (*a, '') for a in
                (l.split('\t') for l in data.decode().split('\n...\n', 1)[1].splitlines() if l and not l.startswith('#'))]
    main = parse_main(current[DICTIONARY])
    frequencies = [l.split('\t') for l in current[ESSAY].decode().splitlines()]
    frequency = {t: int(v) for t, v in frequencies}
    if len(frequency) != len(frequencies) or len({r[:2] for r in main}) != len(main):
        raise ValueError('补词后存在重复字音或词频')
    original = {r[0] for r in parse_main(parent[DICTIONARY])}
    original.update(l.split('\t')[0] for l in parent[ESSAY].decode().splitlines())
    groups = defaultdict(list)
    explicit = {(t, c): w for t, c, w in main}
    sources = {s['path']: s for s in lock['sources']}
    overrides = {'太地町': ('tai di ting', 'tai di ding'),
                 '室町时代': ('shi ting shi dai', 'shi ding shi dai'),
                 '财政总长': ('cai zheng zong zhang', 'cai zheng zong chang')}
    for row in rows:
        t, c, v = row['text'], row['code'], row['weight']
        if (t in original or any(x.isdecimal() for x in t) or re.search('[A-Za-z]', t)
                or not re.fullmatch('[a-z]+(?: [a-z]+)*', c) or type(v) is not int or v < 0):
            raise ValueError('补词记录不合法或已存在：' + t)
        source = row['source']
        if source['path'] not in sources or source['line'] <= 0:
            raise ValueError('缺少固定上游来源')
        fields = source['record'].split('\t')
        if fields[0] != t or int(fields[2]) != v:
            raise ValueError('原词形或权重不匹配')
        if fields[1] != c and (overrides.get(t) != (c, fields[1]) or row['authority'] != 'user-confirmed-reading'):
            raise ValueError('未授权的读音替换')
        if row['percentage'] != percentage(v, frequency[t]):
            raise ValueError('特定读音比例未保留原权重')
        if row['storage'] == 'explicit':
            if explicit.get((t, c)) != row['percentage']:
                raise ValueError('显式整词编码或比例缺失')
        elif row['storage'] == 'preset':
            if row['percentage'] or (t, c) in explicit:
                raise ValueError('自动编码记录包含特定比例或显式重复')
        else:
            raise ValueError('未知存储类型')
        groups[t].append(row)
    if len({(r['text'], r['code']) for r in rows}) != len(rows):
        raise ValueError('新增来源记录重复')
    encoder = make_encoder(main, frequency)
    explicit_texts = {t for t, c, w in main}
    for t, group in groups.items():
        if frequency[t] != max(r['weight'] for r in group):
            raise ValueError('词频未取同词原权重最大值')
        kinds = {r['storage'] for r in group}
        if len(kinds) != 1:
            raise ValueError('同词读音不能部分显式部分自动')
        if kinds == {'preset'}:
            codes = encoder(t)
            if t in explicit_texts or len(codes) != len(group) or set(codes) != {r['code'] for r in group}:
                raise ValueError('自动编码与批准读音不同：' + t)
    counts = {'words': len(groups), 'readings': len(rows),
              'explicit_records': sum(r['storage'] == 'explicit' for r in rows),
              'preset_records': sum(r['storage'] == 'preset' for r in rows),
              'percentage_records': sum(bool(r['percentage']) for r in rows)}
    if counts != lock['counts'] or counts['words'] != 13769 or counts['readings'] != 13783:
        raise ValueError('雾凇补词数量不匹配')
    result = dict(historical)
    for key in ('records', 'explicit_records'):
        result[key] += counts['explicit_records']
    for key in ('words', 'frequency_texts'):
        result[key] += counts['words']
    result['compiled_records'] += counts['readings']
    result['preset_records'] += counts['preset_records']
    result['preset_texts'] += sum(g[0]['storage'] == 'preset' for g in groups.values())
    result['percentage_records'] += counts['percentage_records']
    return result
