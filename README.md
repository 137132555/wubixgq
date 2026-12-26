# 五笔修改器

以[aardio / wubi-lex](https://github.com/aardio/wubi-lex)为底使用WorkBuddy DeepSeek-V4 flash,使用 Python 做程序语言，按照个人想法修改了一些效果的五笔工具

提供码表合并安装、系统短语读写、组合短语编辑，以及一个可批量转换多种形码 / 五笔方案词库的脚本 `wubi_convert.py`。

## 功能

- **码表**：查询系统码表，把自定义码表按「4 个前缀 × 9 个候选」合并安装到系统码表。
- **短语**：读取、编辑、安装系统短语，支持 `WubiLex` 风格的短语写法（多候选、`%0D`/`%0A`/`%20` 转义、时间变量、`$[...]` 短语数组）。
- **组合短语**：以文本框方式对系统短语词库（EUDP）做组合插入 / 替换 / 删除。
- **词库转换**（`wubi_convert.py`）：把「词组<TAB>编号」词库转成「编码 词组 位置」文本，内置 86 / 98 / 新世纪 / 092 / 091 / 郑码 / 小鹤音形 / 表形码 等方案。

## 下载

前往 [Releases](https://github.com/137132555/wubixgq/releases) 下载 `wubi-helper.exe`，双击运行即可。安装码表 / 短语需要管理员权限，程序启动时会自动请求 UAC 提权。

> 系统要求：Windows 10 1703 及以上（系统短语词库格式限制）。

## 使用说明

### 码表

查询系统码表，或导入自定义码表后合并安装。写入系统码表会结束 `ctfmon` / `ChsIME` 进程并借用文件权限，桌面输入可能短暂中断。

### 短语

每行一个短语配置，包含 3 个部分：`按键 输出短语 候选词排列位置`，可用空格、制表符或 `按键,位置=短语` 写法：

```text
zzxx	测试短语	1
zzxx	测试短语2	2
zzsj=2,%yyyy%年%MM%月%dd%日 %HH%:%mm%:%ss%
```

- `%0D` 回车、`%0A` 换行、`%20` 空格、`%09` 制表符。
- `$[...]` 表示多候选短语数组（仅 WubiLex 及本工具支持，系统设置页不支持）。
- 省略候选位置时按添加顺序自动排列。
- 在系统设置页修改短语会导致时间变量失效。

更完整的语法见程序内「帮助」按钮。

### 组合短语

每行 `编码<Tab>候选词<Tab>候选位置`，可在文本框中直接编辑，再执行组合插入 / 替换 / 删除。

### 系统文件位置

| 内容     | 路径                                                               |
| ------ | ---------------------------------------------------------------- |
| 系统短语词库 | `%APPDATA%\Microsoft\InputMethod\Chs\ChsWubiEUDPv1.lex`、`v2.lex` |
| 系统码表   | `%WINDIR%\InputMethod\CHS\ChsWubiNew.lex`、`ChsWubi.lex`          |

修改前建议先自行备份上述文件。

## 从源码运行

只依赖 Python 标准库（`tkinter` 等）；安装 `tkinterdnd2` 后可拖拽短语文件。

```bash
python wubi_phrase.py            # 打开主窗口
python wubi_phrase.py --selftest # 运行二进制往返自测（不触碰系统文件）
```

## 词库转换：wubi_convert.py

把「词组<TAB>编号」格式的词库转换为微软五笔可用的「编码 词组 位置」文本（UTF-8 带 BOM、CRLF）：

```bash
python wubi_convert.py                    # 批量转换 码表/原*.txt
python wubi_convert.py 文件.txt 目录/     # 指定文件或目录（目录内找 原*.txt）
python wubi_convert.py 原五笔98.txt -o 输出.txt
python wubi_convert.py --list             # 查看支持的方案
python wubi_convert.py --max-pos 9        # 候选位置上限，默认 9
```

- 取码使用 WubiLex 官方二进制码表（首次运行自动下载并缓存到 `lex_cache/`）；同一词出现多次取最长编码，同长度取靠前条目。
- 同一编码下按原文件顺序从 1 编号，超过上限截断。
- 查不到编码的词会被跳过并列出。

已转换好的码表放在 `码表/` 目录：

| 方案        | 文件                |
| --------- | ----------------- |
| 微软五笔 86   | `码表/微软五笔86.txt`   |
| 五笔 98     | `码表/五笔98.txt`     |
| 新世纪五笔     | `码表/新世纪.txt`      |
| 五笔 092    | `码表/五笔092.txt`    |
| 点儿五笔 091  | `码表/点儿091.txt`    |
| 郑码 6.6    | `码表/郑码6.6.txt`    |
| 小鹤音形      | `码表/小鹤音形.txt`     |
| 表形码 Win95 | `码表/表形码win95.txt` |
| 表形码威码     | `码表/表形码威码.txt`    |

## 仓库结构

```text
wubi_phrase.py      主程序（码表 / 短语 / 组合短语）
wubi_convert.py     词库转换脚本
五笔助手.spec        PyInstaller 打包配置
码表/               已转换的新码表（原始词库 原*.txt 未提交）
docs/               设计决策记录
```

## 致谢与许可

- 功能与格式参考 [WubiLex](https://github.com/aardio/wubi-lex)，码表取码来源为 WubiLex 官方二进制码表。
- 本项目以 [Apache License 2.0](LICENSE) 许可发布。
