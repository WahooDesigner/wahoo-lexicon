# 万豪维基来源词库的加载

本模块独立维护57,833条词形与项目拼音，独立词频文件为 `wahoo_wiki_essay.txt`，数据按CC BY-SA 4.0分发。它不是雾凇或朙月的衍生主表，也不自动转换为简体或繁体。标题来源、词频估值、参考资料许可与逐条署名见发行包 `metadata/wahoo_wiki/NOTICE.md` 或仓库 `candidates/wahoo_wiki/NOTICE.md`。

将本包完整 `rime/` 文件复制到独立Rime测试用户目录，部署后选择 **万豪维基**（`wahoo_wiki`）。已有用户目录不要直接覆盖 `default.custom.yaml`，应把 `wahoo_wiki` 加入自己的方案列表。主翻译器加载57,805条不含ASCII字母的记录，28条英文／混合词通过独立 `wahoo_wiki_mixed` 翻译器及prism加载；不能把混合表导入中文表。该独立方案只服务本模块收录的词，不代替完整日常中文方案。

普通主表行不填固定权重。必须同时复制 `wahoo_wiki_essay.txt`，否则重编译时会影响基础权重和排序。`vocabulary` 同时供中文表与混合表读取。混合词中的连续英文编码保持完整，中文部分可简拼；输入有音节歧义时可用单引号明确分隔音节。

随包最小方案关闭用户学习与补全，依赖支持模块自动加载及 `Component.ScriptTranslator` 的 librime-lua。请保留 `lua/wahoo_mixed.lua`，它只过滤混合词翻译器的组句候选，不改中文组句。源码及LGPL第3版许可随包提供，无需覆盖已有 `rime.lua`。

完整源表和精确分流清单置于 `metadata/wahoo_wiki/`；运行中文表为保持来源行号，在已分流位置留下空行，混合表保存原词形和编码。两个运行表可以无损还原源数据。源完整表不能和运行分流表重复加载。将本模块集成到自定义方案时，应使用独立翻译器与prism，并单独验证候选竞争、完整上屏和残余输入；本版不自动改写简繁主库或已安装输入法。

构建命令：`python tools/build_release.py --output-dir reports/release-build`。从对应Git标签导出的公开源码即可构建，不需本机工作簿或语料。发行附件的 `build-manifest.json` 提供逐文件哈希；词频可用 `tools/build_wiki_frequency.py` 从公开数值证据重算。
