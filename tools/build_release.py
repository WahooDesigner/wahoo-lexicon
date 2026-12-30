#!/usr/bin/env python3
"""Build independent baseline and wiki release archives from pinned repository inputs only."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import zipfile

import build_reviewed_trial as trial
import build_ice_8105 as standard_chars
import traditional_runtime
import simplified_runtime
import traditional_mixed_admission
import simplified_frequency
import symbol_admission
import traditional_user_removal
import traditional_character_replacement
import traditional_percentage_update
import traditional_reading_update
import traditional_word_readings
import traditional_official_readings
import traditional_missing_readings
import traditional_shan_reading
import traditional_compaction
import traditional_title_admission
import wiki_runtime
import current_source
import sys

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = {'traditional': ['luna'], 'simplified': ['wahoo_main']}
NAMES = {'luna': 'wahoo_traditional', 'wahoo_ice_8105': 'wahoo_ice_8105', 'wahoo_main': 'wahoo_main'}


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8', newline='\n')


def write_json(path, value):
    write(path, json.dumps(value, ensure_ascii=False, indent=2)+"\n")


def copy(source, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)


def version_dictionary(text, name, version):
    header, body = text.split('\n...\n', 1)
    header = header.splitlines()
    if (sum(line.startswith('name:') for line in header) != 1
            or sum(line.startswith('version:') for line in header) != 1):
        raise ValueError('Dictionary must have one name and version')
    # Replace only the two Wahoo comments, retaining all upstream attribution
    # and the physical record line numbers used by provenance.tsv.
    if len(header) < 2 or not all(line.startswith('#') for line in header[:2]):
        raise ValueError('Expected two leading working-copy comments')
    header[:2] = ['# Wahoo Lexicon release '+version,
                  '# Sources and exact-record changes: ../metadata/; original notices retained.']
    header = [('name: '+name if line.startswith('name:') else
               'version: "'+version+'"' if line.startswith('version:') else line)
              for line in header]
    return '\n'.join(header)+'\n...\n'+body


def schema(baseline, version):
    dependencies = f'  dependencies: [wahoo_{baseline}_mixed]\n'
    translators = 'script_translator, lua_translator@*wahoo_mixed'
    algebra = ('  algebra:\n    - abbrev/^([a-z]).+$/$1/\n'
               '    - abbrev/^([zcs]h).+$/$1/\n')
    mixed = (f"\nmixed_words:\n  dictionary: wahoo_{baseline}_mixed\n"
             f"  prism: wahoo_{baseline}_mixed\n  enable_user_dict: false\n"
             "  enable_completion: false\n"
             "  initial_quality: 1\n")
    return f'''schema:
  schema_id: wahoo_{baseline}
  name: {'萬豪繁體' if baseline == 'traditional' else '万豪简体'}
  version: "{version}"
{dependencies}engine:
  processors: [speller, selector, navigator, express_editor]
  segmentors: [abc_segmentor, fallback_segmentor]
  translators: [{translators}]
speller:
  alphabet: abcdefghijklmnopqrstuvwxyz
  delimiter: " '"
{algebra}translator:
  dictionary: wahoo_{baseline}
  enable_user_dict: false
  enable_sentence: true
  enable_completion: false
menu:
  page_size: 9
{mixed}'''


def copy_runtime(folder, lock):
    """复制经过来源锁校验的混合词组句拦截模块。"""
    name = 'runtime/lua/wahoo_mixed.lua'
    trial.check_file(ROOT, name, lock['inputs'][name])
    copy(ROOT/name, folder/'rime/lua/wahoo_mixed.lua')


def copy_package_support(folder, baseline, lock):
    """随包提供锁定的模块许可与本体系维护说明。"""
    if baseline not in PACKAGES:
        raise ValueError('Unknown package baseline: ' + baseline)
    assets = {
        'LICENSE': 'licenses/wahoo-runtime/LICENSE',
        'runtime/NOTICE.md': 'licenses/wahoo-runtime/NOTICE.md',
        f'docs/{baseline}-compaction.md': f'docs/{baseline}-compaction.md',
    }
    for name in assets:
        trial.check_file(ROOT, name, lock['inputs'][name])
    for name, destination in assets.items():
        copy(ROOT/name, folder/destination)


def zip_tree(folder, archive):
    # Fixed timestamps and mode make archives independent of build time and host.
    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(folder.rglob('*')):
            if p.is_file():
                info = zipfile.ZipInfo(folder.name+'/'+p.relative_to(folder).as_posix(), (2026, 12, 14, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                z.writestr(info, p.read_bytes(), compresslevel=9)


SIMPLIFIED_SUPPLEMENT_METADATA = (
    *current_source.FILES,
    "metadata/mixed-code-routing-ice-restoration-20261227.json",
    'metadata/ice-restoration-20261227/source.lock.json',
    'metadata/ice-restoration-20261227/records.json.gz',
    'metadata/mixed-code-routing-word-corrections-20261223.json',
    'metadata/user-word-corrections-20261223.json',
    'metadata/mixed-code-routing-compaction-20261221.json',
    'metadata/equivalent-compaction-20261221/source.lock.json',
    'metadata/equivalent-compaction-20261221/records.tsv.gz',
    'metadata/mixed-code-routing-arrows-20261220.json',
    symbol_admission.METADATA,
    'metadata/mixed-code-routing-20261220.json',
    simplified_runtime.ROUTING_METADATA,
    'metadata/mixed-admission-20261220/records.json',
    'metadata/mixed-admission-20261220/source.lock.json',
    'metadata/header-defaults-20261220.json',
    'metadata/empty-weight-format-20261220.json',
    'metadata/character-integration-20261219/records.jsonl.gz',
    'metadata/character-integration-20261219/source.lock.json',
    'metadata/frequency-migration-20261219/records.tsv.gz',
    'metadata/frequency-migration-20261219/source.lock.json',
    'metadata/numeric-text-exclusions-20261216/records.json',
    'metadata/numeric-text-exclusions-20261216/source.lock.json',
    'metadata/doubao-simplified-20261215/entries.tsv',
    'metadata/doubao-simplified-20261215/provenance.jsonl',
    'metadata/doubao-simplified-20261215/source.lock.json',
    'metadata/numeric-pinyin-aliases-20261216/aliases.json',
    'metadata/numeric-pinyin-aliases-20261216/source.lock.json',
)


def check_numeric_text_policy(path, dictionary=False):
    body = not dictionary
    with path.open(encoding='utf-8-sig') as stream:
        for number, line in enumerate(stream, 1):
            if not body:
                if line.strip() == '...':
                    body = True
                continue
            if not line.strip() or line.startswith('#'):
                continue
            text = line.split('\t', 1)[0]
            if any(character.isdecimal() for character in text):
                raise ValueError(f'词条文本含禁止收录的数字：{path.name}:{number}: {text}')


def copy_main(folder, lock):
    source = ROOT/'candidates/wahoo_main'
    manifest = trial.read_json(source/'manifest.json')
    if manifest['package'] != 'wahoo_main' or manifest['baseline'] != 'simplified':
        raise ValueError('Invalid simplified main dictionary')
    for name, entry in manifest['artifacts'].items():
        trial.check_file(source, name, entry['sha256'])
    current_source.validate(source)
    simplified_frequency.validate(source)
    check_numeric_text_policy(source/'wahoo_main.dict.yaml', dictionary=True)
    check_numeric_text_policy(source/'wahoo_simplified_essay.txt')
    copy(source/'wahoo_simplified_essay.txt', folder/'rime/wahoo_simplified_essay.txt')
    metadata = folder/'metadata/wahoo_main'
    for name in ['changes.json', 'provenance.tsv']:
        archive = source/(name+'.gz')
        with gzip.open(archive, 'rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != manifest['uncompressed'][name]['sha256']:
                raise ValueError('Invalid compressed main metadata: '+name)
        copy(archive, metadata/archive.name)
    for name in ['manifest.json', 'NOTICE.md', 'parent-snapshot.lock.json']:
        copy(source/name, metadata/name)
    # Only exact source/reproduction metadata, never local reports.
    for name in SIMPLIFIED_SUPPLEMENT_METADATA:
        copy(source/name, metadata/name)
    for name in ['LICENSE', 'upstream_base.dict_header.txt', 'upstream_ext.dict_header.txt']:
        copy(source/name, folder/'licenses/wahoo_main'/name)
    text = (source/'wahoo_main.dict.yaml').read_text(encoding='utf-8')
    routing = trial.read_json(source/simplified_runtime.ROUTING_METADATA)
    if routing['essay_sha256'] != trial.sha(source/'wahoo_simplified_essay.txt'):
        raise ValueError('简体分流词频来源锁不一致')
    pinyin, mixed = simplified_runtime.split_dictionary(text, routing, lock['version'])
    write(folder/'rime/wahoo_main.dict.yaml', version_dictionary(pinyin, 'wahoo_main', lock['version']))
    write(folder/'rime/wahoo_simplified_mixed.dict.yaml', mixed)
    write(folder/'rime/wahoo_simplified_mixed.schema.yaml', simplified_runtime.mixed_schema(lock['version'], routing))


# Explicit asset allowlist: analysis reports are never release inputs.
TRADITIONAL_METADATA = (
    *current_source.FILES,
    "metadata/mixed-code-routing-title-admission-20261230.json",
    'metadata/mixed-code-routing-compaction-20261221.json',
    'metadata/title-admission-20261230/source.lock.json',
    'metadata/title-admission-20261230/records.json.gz',
    'metadata/title-admission-20261230/model.json',
    'metadata/title-admission-20261230/frequency-records.tsv.gz',
    'metadata/title-admission-20261230/scale-anchors.tsv.gz',
    'metadata/title-admission-20261230/LICENSE',
    'metadata/title-admission-20261230/NOTICE.md',
    'metadata/equivalent-compaction-20261221/source.lock.json',
    'metadata/equivalent-compaction-20261221/records.tsv.gz',
    'metadata/mixed-code-routing-shan-reading-20261221.json',
    traditional_shan_reading.METADATA,
    "metadata/mixed-code-routing-missing-words-20261221.json",
    traditional_missing_readings.METADATA,
    "metadata/mixed-code-routing-official-words-20261221.json",
    traditional_official_readings.METADATA,
    "metadata/mixed-code-routing-explicit-words-20261221.json",
    traditional_word_readings.METADATA,
    "metadata/mixed-code-routing-yu-reading-fix-20261221.json",
    traditional_reading_update.YU_METADATA,
    "metadata/mixed-code-routing-reading-update-20261221.json",
    traditional_reading_update.METADATA,
    "metadata/mixed-code-routing-four-percent-clear-20261220.json",
    traditional_percentage_update.FOLLOWUP_METADATA,
    "metadata/mixed-code-routing-percentage-update-20261220.json",
    traditional_percentage_update.METADATA,
    "metadata/mixed-code-routing-character-replacement-20261220.json",
    traditional_character_replacement.METADATA,
    "metadata/mixed-code-routing-user-removal-20261220.json",
    traditional_user_removal.METADATA,
    "metadata/mixed-code-routing-arrows-20261220.json",
    symbol_admission.METADATA,
    'metadata/mixed-code-routing-20261220.json',
    'metadata/mixed-code-routing-20261217.json',
    'metadata/mixed-admission-from-simplified-20261220/records.json',
    'metadata/mixed-admission-from-simplified-20261220/source.lock.json',
    'metadata/zero-weight-percentage-20261220.json',
    traditional_runtime.ROUTING_METADATA,
    'metadata/source-character-restoration-20261217.json',
    'metadata/source-character-restoration-20261216.json',
    'metadata/likelihood-reading-20261216.json',
    'metadata/frequency-calibration-20261216.json',
    'metadata/frequency-calibration-20261217.json',
    'metadata/tiao-reading-20261216.json',
    'metadata/numeric-text-exclusions-20261216/records.json',
    'metadata/numeric-text-exclusions-20261216/source.lock.json',
    'manifest.json', 'NOTICE.md', 'changes.json', 'review_changes.json',
    'metadata/runtime-names-20261216.json',
    'provenance.tsv', 'essay.provenance.tsv',
    'metadata/parent-conversion-changes.json', 'metadata/parent-sources.lock.json',
    'metadata/reviewed-parent.lock.json', 'metadata/routed-current-records.json',
    'metadata/sources.lock.json',
    'metadata/doubao-20261215/entries.tsv',
    'metadata/doubao-20261215/provenance.jsonl',
    'metadata/doubao-20261215/source.lock.json',
    'metadata/supplement-20261215/entries.tsv',
    'metadata/supplement-20261215/provenance.jsonl',
    'metadata/supplement-20261215/source.lock.json',
    'metadata/frequency-policy-20261216/records.jsonl',
    'metadata/frequency-policy-20261216/essay-additions.tsv',
    'metadata/frequency-policy-20261216/assessment-policy.json',
    'metadata/frequency-policy-20261216/source.lock.json',
)
TRADITIONAL_LICENSES = (
    'licenses/title-admission/LICENSE', 'licenses/title-admission/NOTICE.md',
    'licenses/luna/LICENSE', 'licenses/luna/AUTHORS',
    'licenses/essay/LICENSE', 'licenses/essay/AUTHORS',
)


def copy_traditional(folder, lock):
    source = ROOT/'candidates/wahoo_main_traditional'
    trial.check_file(ROOT, 'candidates/wahoo_main_traditional/manifest.json',
                     lock['inputs']['candidates/wahoo_main_traditional/manifest.json'])
    manifest = trial.read_json(source/'manifest.json')
    if (manifest['package'], manifest['baseline'], manifest['source']) != (
            'wahoo_main_traditional', 'traditional', 'luna'):
        raise ValueError('Invalid traditional main dictionary')
    for name, digest in manifest['artifacts'].items():
        trial.check_file(source, name, digest)
    expected = set(TRADITIONAL_METADATA)-{'manifest.json'}
    expected.update(TRADITIONAL_LICENSES)
    expected.update(['LICENSE', 'licenses/GPL-3.0.txt', 'wahoo_traditional_essay.txt',
                     'wahoo_main_traditional.dict.yaml', 'wahoo_main_traditional.schema.yaml'])
    if set(manifest['artifacts']) != expected:
        raise ValueError('Unexpected traditional snapshot files')
    trial.check_file(source, 'wahoo_traditional_essay.txt', lock['essay_sha256'])
    check_numeric_text_policy(source/'wahoo_main_traditional.dict.yaml', dictionary=True)
    check_numeric_text_policy(source/'wahoo_traditional_essay.txt')
    current_source.validate(source)
    traditional_title_admission.validate(source)
    for name in TRADITIONAL_METADATA:
        copy(source/name, folder/'metadata/wahoo_main_traditional'/name)
    for name in TRADITIONAL_LICENSES:
        copy(source/name, folder/name)
    copy(source/'LICENSE', folder/'LICENSE')
    copy(source/'wahoo_traditional_essay.txt', folder/'rime/wahoo_traditional_essay.txt')
    copy(ROOT/'sources.lock.json', folder/'metadata/sources.lock.json')
    text = (source/'wahoo_main_traditional.dict.yaml').read_text(encoding='utf-8')
    if 'vocabulary: wahoo_traditional_essay' not in text.split('\n...\n', 1)[0].splitlines():
        raise ValueError('Traditional dictionary must name its own frequency resource')
    routing = trial.read_json(source/traditional_runtime.ROUTING_METADATA)
    pinyin, mixed = traditional_runtime.split_dictionary(text, routing, lock['version'])
    write(folder/'rime/wahoo_traditional.dict.yaml',
          version_dictionary(pinyin, 'wahoo_traditional', lock['version']))
    write(folder/'rime/wahoo_traditional_mixed.dict.yaml', mixed)
    write(folder/'rime/wahoo_traditional_mixed.schema.yaml',
          traditional_runtime.mixed_schema(lock['version']))


def check_payloads(folder, packages, lock):
    for package in packages:
        path = folder/'rime'/(NAMES[package]+'.dict.yaml')
        body = path.read_bytes().split(b'\n...\n', 1)[1]
        if package == 'luna':
            routing = trial.read_json(folder/'metadata/wahoo_main_traditional'/traditional_runtime.ROUTING_METADATA)
            mixed = (folder/'rime/wahoo_traditional_mixed.dict.yaml').read_bytes().split(b'\n...\n', 1)[1]
            body = traditional_runtime.restore_source_body(body, mixed, routing)
        elif package == 'wahoo_main':
            routing = trial.read_json(folder/'metadata/wahoo_main'/simplified_runtime.ROUTING_METADATA)
            mixed = (folder/'rime/wahoo_simplified_mixed.dict.yaml').read_bytes().split(b'\n...\n', 1)[1]
            body = simplified_runtime.restore_source_body(body, mixed, routing)
        if hashlib.sha256(body).hexdigest() != lock['dictionary_payload_sha256'][package]:
            raise ValueError('Unexpected release payload: '+package)


def build(destination, *, archives=True):
    lock = trial.read_json(ROOT/'release.json')
    version = lock['version']
    standard_chars.build(ROOT, check=True)
    # 8105字表是已合并的历史来源快照：校验其自身锁，不随发行版本改写。
    if (ROOT/'VERSION').read_text(encoding='utf-8').strip() != version:
        raise ValueError('VERSION does not match release.json')
    for name, digest in lock['inputs'].items():
        trial.check_file(ROOT, name, digest)
    config_path = ROOT/next(n for n in lock['inputs'] if 'release-overrides' in n)
    config = trial.read_json(config_path)
    if config['baseline_policy'] != lock['baseline_policy']:
        raise ValueError('Release baseline policy mismatch')
    destination = destination.resolve()
    if destination.exists():
        raise ValueError('Output exists; choose a new directory')
    if not destination.is_relative_to((ROOT/'reports').resolve()) or destination == ROOT/'reports':
        raise ValueError('Build staging must be a new child of local reports/')
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.release-', dir=destination.parent) as tmp:
        tmp = Path(tmp)
        stage = tmp/'artifacts'
        stage.mkdir()
        for baseline, packages in PACKAGES.items():
            folder = stage/f'wahoo-lexicon-{version}-{baseline}'
            folder.mkdir()
            write(folder/'VERSION', version+'\n')
            copy(ROOT/'licenses/GPL-3.0.txt', folder/'licenses/GPL-3.0.txt')
            if baseline == 'traditional':
                copy_traditional(folder, lock)
            else:
                copy(ROOT/'candidates/wahoo_main/LICENSE', folder/'LICENSE')
                copy_main(folder, lock)
                chars = ROOT/'candidates/wahoo_ice_8105'
                copy(chars/'wahoo_ice_8105.dict.yaml', folder/'metadata/wahoo_ice_8105/wahoo_ice_8105.dict.yaml')
                for filename in ('provenance.tsv', 'manifest.json', 'NOTICE.md'):
                    copy(chars/filename, folder/'metadata/wahoo_ice_8105'/filename)
                for filename in ('LICENSE', 'UNICODE-LICENSE', 'upstream_8105_header.txt', 'upstream_custom_phrase_header.txt'):
                    copy(chars/filename, folder/'licenses/wahoo_ice_8105'/filename)
                copy(ROOT/'sources-8105.lock.json', folder/'metadata/sources-8105.lock.json')
                copy(ROOT/'data/upstream/unicode-17.0.0/kTGH.txt', folder/'metadata/wahoo_ice_8105/kTGH.txt')
                write(folder/'rime/wahoo_simplified.dict.yaml',
                      '---\nname: wahoo_simplified\nversion: "'+version+'"\nsort: by_weight\n'
                      'vocabulary: wahoo_simplified_essay\nimport_tables:\n'+
                      ''.join('  - '+NAMES[p]+'\n' for p in packages)+'...\n')
            copy_runtime(folder, lock)
            copy_package_support(folder, baseline, lock)
            write(folder/'rime'/f'wahoo_{baseline}.schema.yaml', schema(baseline, version))
            write(folder/'rime/default.custom.yaml',
                  'patch:\n  schema_list:\n    - schema: wahoo_'+baseline+'\n')
            check_payloads(folder, packages, lock)
            names = [NAMES[p]+'.dict.yaml' for p in packages]
            names.append(f'wahoo_{baseline}_mixed.dict.yaml')
            write_json(folder/'metadata/profile.json', {
                'version': version, 'baseline': baseline, 'source': 'luna' if baseline == 'traditional' else 'ice',
                'schema': 'wahoo_'+baseline, 'dictionaries': names,
                'automatic_script_conversion': False, 'cross_baseline_loading': False,
                'runtime_requirements': ['librime-lua：支持模块自动加载及Component.ScriptTranslator'],
                'mixed_sentence_filter': 'rime/lua/wahoo_mixed.lua',
                'prepared_text_conversion': lock['traditional_preparation'] if baseline == 'traditional' else None})
            label = '朙月繁体' if baseline == 'traditional' else '雾凇简体'
            if baseline == 'simplified':
                details = ('简体主词库与独立词频表配套加载。405条英文及混合词通过独立翻译器和prism加载。'
                           '当前主表与词频的逐记录来源关联见 metadata/wahoo_main/metadata/current-source-20261230/；'
                           '既有批次来源与许可随包保留。')
            else:
                details = ('繁体主词库及词频表补充维基词汇15,001条。\n\n'
                           '406条英文及混合词通过独立翻译器和prism加载。'
                           '当前主表与词频来源关联见 metadata/wahoo_main_traditional/metadata/current-source-20261230/，'
                           '标题资料、项目拼音与词频证据见 metadata/wahoo_main_traditional/metadata/title-admission-20261230/。')
            license_scope = (
                '本包简体主词库、英文／混合词分流表及配套 wahoo_simplified_essay.txt 以雾凇拼音为基线，'
                '适用 GPL-3.0-only（仅 GNU GPL 第3版），许可全文见本包 LICENSE。'
                '仓库根目录的 LGPL 声明不替代上述简体数据许可；其他第三方材料保留各自许可和署名。'
                if baseline == 'simplified' else
                '本包繁体朙月基线词库及其原有词频沿用 LGPL 第3版，'
                '许可全文见本包 LICENSE，GPL 第3版全文见 licenses/GPL-3.0.txt；'
                '新增15,001条标题同名补充词及其词频适用 CC BY-SA 4.0，许可与署名见 licenses/title-admission/；逐条范围见 metadata/wahoo_main_traditional/metadata/title-admission-20261230/records.json.gz。其他第三方材料保留各自许可和署名。'
            )
            license_scope += ('\n\n运行模块 rime/lua/wahoo_mixed.lua 为 Wahoo Lexicon 项目原创，采用 GNU LGPL 第3版。'
                              '模块源码随包提供，许可全文与署名见 licenses/wahoo-runtime/LICENSE 和 '
                              'licenses/wahoo-runtime/NOTICE.md；引用的 GPL 全文见 licenses/GPL-3.0.txt。'
                              '模块许可不替代本包词库数据及其他第三方材料的许可。')
            write(folder/'README.md', f'''# Wahoo Lexicon v{version} · {label}

{license_scope}

请在独立的 Rime 用户目录中复制本包 rime/ 下的文件，重新部署并选择 wahoo_{baseline}。
随包方案需要支持模块自动加载及 Component.ScriptTranslator 的 librime-lua。请连同 lua/wahoo_mixed.lua 复制完整 rime/ 目录；该模块自动加载，无需覆盖或修改已有 rime.lua。它仅拦截独立混合翻译器生成的组句候选，保留已有词条、部分匹配及中文组句；不保证底层不执行组句计算。缺少 Lua 支持时请先补齐运行依赖，不能退回无效的 enable_sentence: false 来宣称已阻止混合组句。

本包使用独立词频文件 wahoo_{baseline}_essay.txt。请勿覆盖日常使用的 default.custom.yaml。随包的最小测试方案关闭了用户学习和补全。

配套词频是完整部署所必需的文件。请将同一发行包的主表、入口字典、混合词表与 wahoo_{baseline}_essay.txt 一起复制。遗漏、改名或错配词频，在重新编译时可能使自动生成词缺失，并改变显式空权重／百分比记录的基础值。部署结束不等于词库完整，旧编译缓存也可能掩盖文件缺失；应完整替换配套文件后重新部署。混合表的 vocabulary 同样用于读取基础词频，须保留。

精简机制、来源映射及维护方法见本包 [维护说明](docs/{baseline}-compaction.md)。

{details}

简繁两个包分别加载，运行时不自动转换字形，不跨体系合并或转移权重。本包不包含输入法程序。

本包版本为 v{version}。从 GitHub Release 下载的附件，其对应源码见该 Release 的同名 Git 标签；本地自行构建的包以实际使用的源码版本为准。项目源码及发布页面：https://github.com/WahooDesigner/wahoo-lexicon 。复现正式附件时，请检出对应标签，再使用 Python 3.12 运行 `python tools/build_release.py --output-dir reports/release-build` 构建三个独立 ZIP；ZIP 整包字节还可能受 Python 和压缩环境影响，内容可按 build-manifest.json 核验。
''')
            write(folder/'NOTICE.md', f'''# 来源与修改声明 · v{version} · {label}

{license_scope}

{details}

词典名称、版本头和测试配置由 Wahoo Lexicon 提供。原作者声明和许可见 licenses/。各部分沿用各自许可。
''')
            files = {p.relative_to(folder).as_posix(): trial.sha(p)
                     for p in sorted(folder.rglob('*')) if p.is_file()}
            write_json(folder/'build-manifest.json', {
                'version': version, 'channel': lock['channel'], 'baseline': baseline,
                'source_repository': 'https://github.com/WahooDesigner/wahoo-lexicon',
                'source_tag': 'v'+version if lock['channel']=='release' else None, 'release_lock_sha256': trial.sha(ROOT/'release.json'),
                'builder_sha256': trial.sha(Path(__file__)), 'files': files})
            if archives:
                zip_tree(folder, stage/(folder.name+'.zip'))
        wiki_folder = stage/f'wahoo-lexicon-{version}-wiki'
        wiki_runtime.build(wiki_folder, lock, sys.modules[__name__])
        if archives:
            zip_tree(wiki_folder, stage/(wiki_folder.name+'.zip'))
        if archives:
            write(stage/'SHA256SUMS', ''.join(trial.sha(p)+'  '+p.name+'\n' for p in sorted(stage.glob('*.zip'))))
        stage.rename(destination)
    return destination


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--no-archives', action='store_true', help='只生成并校验发行目录，不生成ZIP或SHA256SUMS')
    args = parser.parse_args()
    print(build(args.output_dir, archives=not args.no_archives))
