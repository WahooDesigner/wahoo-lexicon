"""核验当前主表、基础词频及逐记录来源索引。"""
import csv
import gzip
import hashlib
import json
from decimal import Decimal

METADATA = 'metadata/current-source-20261230'
FILES = tuple(METADATA + '/' + n for n in ('source.lock.json', 'dictionary.tsv.gz', 'frequency.tsv.gz'))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_rows(path):
    with gzip.open(path, 'rt', encoding='utf-8', newline='') as stream:
        return list(csv.DictReader(stream, delimiter='\t'))


def validate(package):
    lock = json.loads((package / FILES[0]).read_text('utf-8'))
    if lock['package'] != package.name:
        raise ValueError('当前来源索引所属模块不符')
    for ref, source in lock['source_references'].items():
        if ref.startswith('git:'):
            if ref != 'git:' + source['commit'] + ':' + source['path']:
                raise ValueError('固定提交来源关联不符')
        else:
            path = (package / ref).resolve()
            if not path.is_relative_to(package.resolve()) or sha(path.read_bytes()) != source['sha256']:
                raise ValueError('本地逐条来源摘要不符')
    result = {}
    for kind, catalog in [('dictionary', FILES[1]), ('frequency', FILES[2])]:
        spec = lock[kind]
        data = (package / spec['file']).read_bytes()
        if sha(data) != spec['sha256'] or sha((package / catalog).read_bytes()) != spec['catalog_sha256']:
            raise ValueError('当前数据或来源索引摘要不符：' + kind)
        lines = data.decode('utf-8').splitlines()
        offset = lines.index('...') + 1 if kind == 'dictionary' else 0
        rows = read_rows(package / catalog)
        if len(rows) != len(lines) - offset:
            raise ValueError('当前来源索引覆盖不完整')
        seen = set()
        for number, row in enumerate(rows, offset + 1):
            if int(row['current_line']) != number or row['record'] != lines[number - 1]:
                raise ValueError('当前来源行号或原文不符')
            fields = row['record'].split('\t')
            key = tuple(fields[:2]) if kind == 'dictionary' else fields[0]
            if key in seen or any(c.isdecimal() for c in fields[0]):
                raise ValueError('当前来源重复或包含数字词')
            seen.add(key)
            if row['source_ref'] not in lock['source_references'] or int(row['source_line']) < 1:
                raise ValueError('缺少逐记录来源关联')
            if kind == 'dictionary':
                if len(fields) not in (2, 3) or not fields[1]:
                    raise ValueError('主表列数或编码无效')
                if len(fields) == 3 and (not fields[2].endswith('%') or Decimal(fields[2][:-1]) < 0):
                    raise ValueError('主表只能填写非负百分比')
            elif len(fields) != 2 or int(fields[1]) < 0:
                raise ValueError('基础词频格式错误')
        result[kind] = rows
    records = [r['record'].split('\t') for r in result['dictionary']]
    words = {r['record'].split('\t')[0] for r in result['frequency']}
    stats = {'records': len(records), 'words': len(words),
             'percentage_records': sum(len(r) == 3 for r in records),
             'unassigned_words': len({r[0] for r in records} - words)}
    if stats != lock['counts']:
        raise ValueError('当前来源索引数量不符')
    return stats
