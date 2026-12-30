# 万豪维基来源词库

本目录为正式独立来源模块 `wahoo_wiki`，当前包含64,565条词形与项目整理拼音，基础词频独立维护在 `wahoo_wiki_essay.txt`。当前来源关联见 `metadata/current-source-20261230/`；逐批标题来源、项目拼音与统计证据保留在各批来源记录中。本模块不进行繁简转换，不并入雾凇或朙月基线，也不覆盖其词频。

## 来源、署名与核验范围

用户说明《57,833条维基数据.xlsx》的原始采集来源为中文维基词典（zhwiktionary）标题数据，拼音由项目自行添加。此声明作为历史来源记录保留。标题转储不含拼音，本模块不是维基词典全文，也不声称其中读音由维基词典核定。

本次以哈希固定的中文维基词典标题快照核查同名记录；不是所有词形都能在该快照精确命中，不能据此声称已还原全部历史筛选链。逐词同名行号见 `metadata/title-attribution-20261228/records.tsv.gz`，空值表示该快照未精确命中，不表示词条无效。

初始57,833词另有经核验的中文维基百科（zhwiki）标题或标题子串证据；公开逐条保存实际标题、快照行号、截取位置及页面链接，能够重建本批词形。此证据不替代用户声明的原始采集来源。子串命中不证明独立词义或读音正确，可能包含人名、专名和不常用片段。

维基来源词库及词频表补充维基词汇6,741条。

词条标题资料署名：中文维基词典贡献者、中文维基百科贡献者。对应页面链接见逐条来源及标题证据；页面历史提供贡献者信息。

- 中文维基词典标题转储：https://dumps.wikimedia.org/zhwiktionary/latest/zhwiktionary-latest-all-titles-in-ns0.gz
- 中文维基百科标题转储：https://dumps.wikimedia.org/zhwiki/latest/zhwiki-latest-all-titles-in-ns0.gz
- Wikimedia 使用条款：https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use

本模块词条整理、项目自行添加的拼音、独立词频及其逐词证据按 **CC BY-SA 4.0** 分发，许可全文见 `LICENSE`，在线文本为 https://creativecommons.org/licenses/by-sa/4.0/ 。保留维基来源署名、页面链接与修改说明；不宣称对单个事实、通用词或标题享有排他权利。该许可不替代其他词库的 GPL/LGPL，也不是对用户历史采集链或闭源集成方式的法律认证。

## 基础词频与修改

先使用万豪自制工具统计语料生成词频，最后为无有效统计值的词补初始基础词频10，尺度换算后的最终值为29。统计按文档去重并以内容哈希留出15%数据，单篇计数封顶12次；采用从左到右的长词优先匹配。至少出现5次且涉及3篇训练文档的词，按类别加权的每百万汉字指标乘1000取整；不足门槛的词最后补基础值。

正文统计属于语料使用指标，不是实际输入次数或用户选择概率；初值10是本批兜底估值。只分发逐词统计证据、模型参数和语料快照摘要，不分发原始正文、评论或例句。另以相同语料和计数规则统计简体主库参照词，按2、3、4字词分层计算稳健比值，统一乘2.853889作尺度校准；主库原值不变。初始基础值10同样换算，最终为29。繁体主库未参与标定。

普通字典行仅保留词形与拼音，基础词频全部写在独立词频表。运行时把30条英文／混合词按精确清单分流到独立翻译器与prism，源主表仍完整保留。运行方案及加载方法见仓库 `docs/wiki-loading.md`；本模块以独立发行包提供。

## 公开文件与复现

- `wahoo_wiki.dict.yaml`、`wahoo_wiki_essay.txt`：完整源主表与独立词频。
- `provenance.tsv.gz`：工作簿行号、词形拼音、标题比对证据及源主表行号。
- `metadata/title-attribution-20261228/records.tsv.gz`：逐词可复核标题截取、页面署名链接及维基词典同名记录。
- `metadata/initial-frequency-20261228/records.tsv.gz`、`model.json`：逐词正文统计、估值及固定参数。
- `metadata/initial-frequency-20261228/scale-anchors.tsv.gz`：同语料主库参照词统计证据；对照公开简体词频快照可复算尺度系数。
- `metadata/mixed-routing-20261230.json`：当前精确运行分流清单；此前清单保留作历史记录。
- `metadata/admission-20261230/`：新增词同名标题、注音调整、逐词正文统计、独立批次模型及可逆接入记录。
- `sources.lock.json`：全部输入摘要、产出与许可文件哈希。

仓库根目录运行 `python tools/build_wiki_frequency.py` 可从公开逐词证据离线复算词频，`--output 新路径` 可另存且拒绝覆盖。运行 `python tools/wiki_runtime.py --check` 可验证词形、读音、标题证据、分流、来源行号及全部锁定文件。正式发行使用 `python tools/build_release.py --output-dir reports/release-build`，不依赖原工作簿、本机语料或历史报告。此复现范围不等于从在线最新版转储重跑全部历史采集过程。
