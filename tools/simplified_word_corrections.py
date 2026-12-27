"""简体用户指定词形修正；精确还原到修正前的精简快照。"""
import hashlib
import json
import unicodedata
import simplified_ice_restoration

METADATA = 'metadata/user-word-corrections-20261223.json'
DICTIONARY = 'wahoo_main.dict.yaml'
ESSAY = 'wahoo_simplified_essay.txt'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def restore_parent(package, name, data):
    data = simplified_ice_restoration.restore_parent(package, name, data)
    path = package / METADATA
    if not path.exists():
        return data
    spec = json.loads(path.read_text(encoding='utf-8'))['files'].get(name)
    if spec is None or sha(data) != spec['after_sha256']:
        return data
    lines = data.decode('utf-8').splitlines(keepends=True)
    for change in spec['changes']:
        index = change['before_line'] - 1
        if change['after']:
            if lines[index] != change['after']:
                raise ValueError('词形修订当前行不匹配：' + name)
            lines[index] = change['before']
        else:
            lines.insert(index, change['before'])
    parent = ''.join(lines).encode('utf-8')
    if sha(parent) != spec['before_sha256']:
        raise ValueError('词形修订无法精确还原：' + name)
    return parent


def validate(package, historical):
    path = package / METADATA
    if not path.exists():
        return historical
    revision = json.loads(path.read_text(encoding='utf-8'))
    if revision['baseline'] != 'simplified' or set(revision['files']) != {DICTIONARY, ESSAY}:
        raise ValueError('词形修订基线或文件范围错误')
    entries = revision['entries']
    old_texts = {r['before'] for r in entries}
    if len(entries) != 28 or len(old_texts) != len(entries):
        raise ValueError('词形修订条数或唯一性错误')
    current, parent = {}, {}
    for name, spec in revision['files'].items():
        current[name] = simplified_ice_restoration.restore_parent(package, name, (package / name).read_bytes())
        if sha(current[name]) != spec['after_sha256']:
            raise ValueError('词形修订当前文件哈希错误：' + name)
        parent[name] = restore_parent(package, name, current[name])
        changes = {c['before_line']: c for c in spec['changes']}
        if len(changes) != len(entries):
            raise ValueError('词形修订精确记录不完整')
        line_key = 'dictionary_line' if name == DICTIONARY else 'essay_line'
        for row in entries:
            change = changes[row[line_key]]
            suffix = row['code'] if name == DICTIONARY else str(row['old_frequency'])
            expected_before = row['before'] + '\t' + suffix + '\n'
            expected_after = '' if row['action'] == 'merge_existing' else row['after'] + '\t' + suffix + '\n'
            if change['before'] != expected_before or change['after'] != expected_after:
                raise ValueError('修改超出指定词形范围')
    frequency = dict(l.split('\t') for l in current[ESSAY].decode().splitlines())
    essay_lines = current[ESSAY].decode().splitlines()
    rows = [l.split('\t') for l in current[DICTIONARY].decode().split('\n...\n', 1)[1].splitlines()]
    if len(frequency) != len(essay_lines) or len({tuple(r[:2]) for r in rows}) != len(rows):
        raise ValueError('词形修正后出现重复词频或字音')
    if old_texts & frequency.keys() or old_texts & {r[0] for r in rows}:
        raise ValueError('旧词形未完全移除')
    original_frequency = dict(l.split('\t') for l in parent[ESSAY].decode().splitlines())
    records = {(r[0], r[1]): r[2:] for r in rows}
    merged = 0
    for row in entries:
        if any(unicodedata.category(c) == 'Cf' or c.isdecimal() for c in row['after']):
            raise ValueError('目标词形含格式控制字符或数字')
        if frequency.get(row['after']) != str(row['frequency']):
            raise ValueError('目标词频不一致')
        if row['action'] == 'rename':
            if row['after'] in original_frequency or row['frequency'] != row['old_frequency']:
                raise ValueError('改字不得变更词频或覆盖已有词')
            if records.get((row['after'], row['code'])) != []:
                raise ValueError('目标显式读音或空权重不匹配')
        elif row['action'] == 'merge_existing':
            merged += 1
            if str(row['frequency']) != original_frequency.get(row['after']):
                raise ValueError('合并不得改变已有目标词频')
            mapping = row['existing_target_mapping']
            if mapping['text'] != row['after'] or mapping['code'] != row['code']:
                raise ValueError('已有目标的历史读音不匹配')
            if mapping['storage'] == 'explicit' and records.get((row['after'], row['code'])) != []:
                raise ValueError('已有目标显式记录丢失')
        else:
            raise ValueError('未知词形修改动作')
    if merged != 4 or len(rows) != historical['records'] - merged or len(frequency) != historical['words'] - merged:
        raise ValueError('词形修订数量不匹配')
    result = dict(historical)
    for key in ('records', 'words', 'compiled_records', 'explicit_records', 'frequency_texts'):
        result[key] -= merged
    return result
