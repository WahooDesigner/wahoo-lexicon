"""繁体主词库及词频表补充维基词汇15,001条。"""
from pathlib import Path
import argparse
import csv
import gzip
import hashlib
import json
import math
import re
import statistics
from urllib.parse import quote
import current_source

METADATA = 'metadata/title-admission-20261230'
DICTIONARY = 'wahoo_main_traditional.dict.yaml'
ESSAY = 'wahoo_traditional_essay.txt'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(package):
    return json.loads((package / METADATA / 'source.lock.json').read_text('utf-8'))


def records(package):
    return json.loads(gzip.decompress((package / METADATA / 'records.json.gz').read_bytes()))


def table(path):
    with gzip.open(path, 'rt', encoding='utf-8', newline='') as stream:
        return list(csv.DictReader(stream, delimiter='\t'))


def restore_parent(package, name, data):
    """历史工具输入保持原样；当前数据由当前来源索引核验。"""
    return data


def fit_scale(anchors, frequency):
    groups = {3: [], 4: []}
    for row in anchors:
        word = row['词条']
        rate = float(row['加权每百万汉字'])
        if (len(word) not in groups or int(row['长词优先次数']) < 20
                or int(row['长词优先文档数']) < 10 or rate <= 0 or frequency.get(word, 0) <= 0):
            raise ValueError('无效繁体尺度参照词：' + word)
        if int(sha(word.encode())[:8], 16) % 5 == 0:
            continue
        groups[len(word)].append(math.log(frequency[word] / rate))
    if any(len(values) < 30 for values in groups.values()):
        raise ValueError('繁体尺度参照词不足')
    return float(format(math.exp(statistics.mean(statistics.median(v) for v in groups.values())), '.12g'))


def estimate(row, model):
    enough = int(row['长词优先次数']) >= 5 and int(row['长词优先文档数']) >= 3
    if enough:
        return max(1, round(float(row['加权每百万汉字']) * model['coefficient'])), '正文统计估值'
    return model['fallback_by_length'][str(len(row['词条']))], '证据不足，最后补低档编辑基础值'


def validate(package):
    current_source.validate(package)
    lock = load(package)
    if lock['baseline'] != 'traditional':
        raise ValueError('繁体补充词批次范围不符')
    for name, digest in lock['metadata_files'].items():
        path = (package / name).resolve()
        if not path.is_relative_to(package.resolve()) or sha(path.read_bytes()) != digest:
            raise ValueError('繁体补充词元数据摘要不符：' + name)
    rows = records(package)
    if len(rows) != lock['count'] or len({r['text'] for r in rows}) != len(rows):
        raise ValueError('繁体补充词形重复或数量不符')
    dictionary_lines = (package / DICTIONARY).read_text('utf-8').splitlines()
    essay_lines = (package / ESSAY).read_text('utf-8').splitlines()
    frequency = {w: int(v) for w, v in (line.split('\t') for line in essay_lines)}
    body = dictionary_lines[dictionary_lines.index('...') + 1:]
    parsed = [r.split('\t') for r in body]
    from simplified_compaction import make_encoder
    encode = make_encoder([tuple(r) if len(r) == 3 else (*r, '') for r in parsed], frequency)
    explicit_texts = {r[0] for r in parsed}
    model = json.loads((package / METADATA / 'model.json').read_text('utf-8'))
    anchors = table(package / METADATA / 'scale-anchors.tsv.gz')
    if fit_scale(anchors, {r['词条']: int(r['reference_weight']) for r in anchors}) != model['coefficient']:
        raise ValueError('繁体尺度系数不能复算')
    evidence = table(package / METADATA / 'frequency-records.tsv.gz')
    if [r['词条'] for r in evidence] != [r['text'] for r in rows]:
        raise ValueError('繁体词频证据顺序不符')
    for row, ev in zip(rows, evidence):
        text, code = row['text'], row['code']
        if any(c.isdecimal() for c in text) or not re.fullmatch('[a-z]+(?: [a-z]+)*', code):
            raise ValueError('繁体词形或编码无效')
        value, method = estimate(ev, model)
        if (row['frequency'] != value or row['frequency_basis'] != method
                or ev['拼音'] != code or frequency.get(text) != value
                or essay_lines[row['essay_line'] - 1] != text + '\t' + str(value)):
            raise ValueError('繁体逐词词频复算或来源行号不符：' + text)
        if row['storage'] == 'explicit':
            if dictionary_lines[row['dictionary_line'] - 1] != text + '\t' + code:
                raise ValueError('繁体显式来源行号不符')
        elif row['storage'] == 'preset':
            if text in explicit_texts or encode(text) != [code] or row['dictionary_line'] is not None:
                raise ValueError('繁体自动编码不等价')
        else:
            raise ValueError('繁体存储类型无效')
        if not row['titles']:
            raise ValueError('缺少标题署名')
        for source in row['titles']:
            if source['site'] not in ('zhwiki', 'zhwiktionary') or source['title'] != text or source['line'] <= 0:
                raise ValueError('标题来源不符')
            domain = 'zh.wikipedia.org' if source['site'] == 'zhwiki' else 'zh.wiktionary.org'
            if source['page'] != 'https://' + domain + '/wiki/' + quote(text):
                raise ValueError('标题署名链接不符')
    return {'added_words': len(rows), 'explicit_records': sum(r['storage'] == 'explicit' for r in rows)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--package', type=Path, default=Path(__file__).resolve().parents[1] / 'candidates/wahoo_main_traditional')
    print(json.dumps(validate(parser.parse_args().package), ensure_ascii=False))
