#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""五笔/形码词库转换工具：把「词组<TAB>编号」词库转成「编码 词组 位置」文本。

默认行为（不带参数直接运行）：
    扫描程序目录下的 码表/原*.txt，逐个转换，输出到同目录去掉「原」的文件名，
    例如 码表/原五笔98.txt -> 码表/五笔98.txt。

各输入方案直接使用 WubiLex（五笔助手）官方二进制码表取码（首次自动下载并缓存到
程序目录的 lex_cache/）：
    原微软五笔86.txt   -> 微软五笔86  (ChsWubi86.lex.lzma)
    原五笔98.txt       -> 五笔98      (ChsWubi98.lex.lzma)
    原新世纪.txt       -> 新世纪      (06.lex.lzma)
    原五笔092.txt      -> 五笔092     (092/092wbp.lex.lzma)
    原点儿091.txt      -> 五笔091     (091.lex.lzma)
    原郑码6.6.txt      -> 郑码6.6     (zhengma/zhengma6.6.lex.lzma)
    原小鹤音形.txt     -> 小鹤音形    (xhyx.lex.lzma)
    原表形码win95.txt  -> 表形码Win95 (bxm.win95.lex.lzma)
    原表形码威码.txt   -> 表形码威码  (bxm.wei.lex.lzma)
方案按文件名关键字自动识别。

取码规则：词在码表中出现多次时，取最长编码（全码）；同长度取码表中靠前的条目。
输出位置：同一编码下按原文件出现顺序从 1 开始编号，超过 --max-pos（默认 9）截为该值。
输出格式：每行「编码 词组 位置」，空格分隔，UTF-8 带 BOM，CRLF 换行。
码表里查不到的词会被跳过并列出。

用法：
    python wubi_convert.py                     # 批量转换 码表/原*.txt
    python wubi_convert.py 文件.txt 目录/       # 指定文件或目录（目录内找 原*.txt）
    python wubi_convert.py 原五笔98.txt -o 输出.txt
    python wubi_convert.py --list              # 查看支持的方案
"""
from __future__ import annotations

import argparse
import collections
import lzma
import re
import struct
import sys
import urllib.request
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
TABLE_DIR = SCRIPT_DIR / "码表"
CACHE_DIR = SCRIPT_DIR / "lex_cache"
BASE_URL = "https://wubi.aardio.com/download/lex/"
MIN_LEX_SIZE = 100_000          # 压缩后正常都大于几百 KB
LEX_MAGIC = b"imscwubi"
CODE_RE = re.compile(r"^[a-z]{1,4}$")
OUTPUT_SUFFIX = "_编码_词组_位置"

# (方案关键字列表, 缓存文件名, 显示名, 下载相对路径)
SCHEMES = [
    (("092",), "wubi092.lex.lzma", "五笔092(超集)", "092/092wbp.lex.lzma"),
    (("091", "点儿"), "wubi091.lex.lzma", "五笔091", "091.lex.lzma"),
    (("微软五笔86", "五笔86"), "wubi86.lex.lzma", "微软五笔86", "ChsWubi86.lex.lzma"),
    (("98",), "wubi98.lex.lzma", "五笔98", "ChsWubi98.lex.lzma"),
    (("新世纪",), "wubi06.lex.lzma", "五笔新世纪", "06.lex.lzma"),
    (("郑码",), "zhengma66.lex.lzma", "郑码6.6", "zhengma/zhengma6.6.lex.lzma"),
    (("小鹤",), "xhyx.lex.lzma", "小鹤音形", "xhyx.lex.lzma"),
    (("表形码", "win95"), "bxm95.lex.lzma", "表形码Win95", "bxm.win95.lex.lzma"),
    (("表形码", "威"), "bxmwei.lex.lzma", "表形码威码", "bxm.wei.lex.lzma"),
    (("表形码",), "bxm95.lex.lzma", "表形码Win95", "bxm.win95.lex.lzma"),
]


def detect_scheme(path: Path):
    """按文件名识别输入方案，返回 (缓存文件名, 显示名, 下载相对路径) 或 None。"""
    name = path.stem
    low = name.lower()
    for keywords, cache_name, label, rel_url in SCHEMES:
        if all(k.lower() in low for k in keywords):
            return cache_name, label, rel_url
    return None


def _download(url: str, dest: Path) -> None:
    print(f"下载码表: {BASE_URL}{url}", file=sys.stderr)
    req = urllib.request.Request(BASE_URL + url, headers={"User-Agent": "wubi-convert/2.0"})
    with urllib.request.urlopen(req, timeout=180) as resp:
        data = resp.read()
    if len(data) < MIN_LEX_SIZE:
        raise ValueError(f"下载内容过小（{len(data)} 字节）")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    tmp.write_bytes(data)
    tmp.replace(dest)


def _decompress_lex(path: Path) -> bytes:
    raw = path.read_bytes()
    if raw[:8] == LEX_MAGIC:      # 已是未压缩的 lex
        return raw
    return lzma.decompress(raw)


def _parse_lex(data: bytes) -> list[tuple[str, str, int]]:
    """解析 WubiLex/Microsoft 的 imscwubi 二进制码表：[(编码, 词, 权重), ...]。"""
    if data[:8] != LEX_MAGIC:
        raise ValueError("不是 imscwubi 格式码表")
    _major, _minor, _index_offset, table_offset, file_size, _unknown = \
        struct.unpack_from("<HHiiii", data, 8)
    records: list[tuple[str, str, int]] = []
    pos = table_offset
    end = min(file_size, len(data))
    while pos + 16 <= end:
        length, weight, code_len = struct.unpack_from("<HHH", data, pos)
        text_len = length - 16
        if text_len < 0:
            break
        code = data[pos + 6: pos + 14][:code_len * 2].decode("utf-16-le", "replace")
        word = data[pos + 14: pos + 14 + text_len].decode("utf-16-le", "replace")
        records.append((code, word, weight))
        pos += length
    return records


def load_word_codes(path: Path):
    """返回 (word -> 全码 字典, 码表记录数)。缓存缺失或损坏时自动下载。"""
    cache_name, label, rel_url = path
    cache_file = CACHE_DIR / cache_name
    data = None
    if cache_file.is_file():
        try:
            data = _decompress_lex(cache_file)
            if data[:8] != LEX_MAGIC:
                data = None
        except Exception:
            data = None
    if data is None:
        _download(rel_url, cache_file)
        data = _decompress_lex(cache_file)
    records = _parse_lex(data)

    best: dict[str, str] = {}
    for code, word, _weight in records:      # 按码表顺序
        if not word or not CODE_RE.match(code):
            continue
        old = best.get(word)
        if old is None or len(code) > len(old):
            best[word] = code
    if not best:
        raise SystemExit(f"码表为空或格式不对: {cache_file} ({label})")
    return best, len(records)


def read_lines(path: Path) -> list[str]:
    """按 UTF-8(带/不带BOM) 读取，失败则按 GB18030 读取。"""
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "gb18030"):
        try:
            return raw.decode(enc).splitlines()
        except UnicodeDecodeError:
            continue
    raise SystemExit(f"无法识别文件编码: {path}")


def output_path_for(input_path: Path) -> Path:
    stem = input_path.stem
    if stem.startswith("原") and len(stem) > 1:
        stem = stem[1:]
    else:
        stem = stem + OUTPUT_SUFFIX
    return input_path.with_name(stem + ".txt")


def convert_file(input_path: Path, output_path: Path, word_code: dict[str, str],
                 max_pos: int = 9) -> dict:
    rows: list[tuple[str, str]] = []
    skipped: list[tuple[int, str]] = []
    for lineno, line in enumerate(read_lines(input_path), 1):
        if not line.strip():
            continue
        word = line.split("\t")[0].strip()
        if not word:
            skipped.append((lineno, line))
            continue
        code = word_code.get(word)
        if code is None:
            skipped.append((lineno, word))
            continue
        rows.append((code, word))

    rank: collections.Counter[str] = collections.Counter()
    groups: collections.Counter[str] = collections.Counter()
    out: list[str] = []
    capped = 0
    for code, word in rows:
        rank[code] += 1
        groups[code] += 1
        pos = rank[code]
        if pos > max_pos:
            capped += 1
            pos = max_pos
        out.append(f"{code} {word} {pos}")

    output_path.write_bytes(("\r\n".join(out) + "\r\n").encode("utf-8-sig"))
    return {
        "total": len(rows) + len(skipped),
        "written": len(out),
        "skipped": skipped,
        "unique_codes": len(groups),
        "multi_groups": sum(1 for n in groups.values() if n > 1),
        "capped": capped,
        "max_group": max(groups.values()) if groups else 0,
        "over": sorted(((c, n) for c, n in groups.items() if n > max_pos),
                       key=lambda kv: -kv[1]),
    }


def main(argv: list[str] | None = None) -> int:
    try:  # 防止控制台编码无法显示个别生僻字
        sys.stdout.reconfigure(errors="replace")
        sys.stderr.reconfigure(errors="replace")
    except Exception:
        pass

    parser = argparse.ArgumentParser(
        description="把 码表/原*.txt 词库转换为「编码 词组 位置」文本（自动识别输入方案）",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("inputs", nargs="*", help="输入文件或目录；省略时转换 码表/原*.txt")
    parser.add_argument("-o", "--output", help="输出文件（仅单输入文件时可用）")
    parser.add_argument("--max-pos", type=int, default=9, help="候选位置上限")
    parser.add_argument("--list", action="store_true", help="列出支持的方案并退出")
    args = parser.parse_args(argv)

    if args.list:
        for _keywords, cache_name, label, rel_url in SCHEMES:
            print(f"{label:10s} 缓存 {cache_name:22s} {BASE_URL}{rel_url}")
        return 0

    files: list[Path] = []
    if args.inputs:
        for item in args.inputs:
            p = Path(item)
            if p.is_dir():
                files += sorted(p.glob("原*.txt"))
            elif p.is_file():
                files.append(p)
            else:
                parser.error(f"路径不存在: {item}")
    else:
        if not TABLE_DIR.is_dir():
            parser.error(f"找不到码表目录: {TABLE_DIR}")
        files = sorted(TABLE_DIR.glob("原*.txt"))
    if not files:
        parser.error("没有找到要转换的 原*.txt 文件")
    if args.output and len(files) != 1:
        parser.error("-o/--output 只能在单个输入文件时使用")

    print(f"共 {len(files)} 个文件：")
    scheme_cache: dict[str, tuple[dict[str, str], int]] = {}
    failed = 0
    for idx, src in enumerate(files, 1):
        scheme = detect_scheme(src)
        print(f"\n[{idx}/{len(files)}] {src.name}")
        if scheme is None:
            print("  跳过：无法从文件名识别输入方案（支持：86/98/新世纪/092/091/郑码/小鹤音形/表形码）")
            failed += 1
            continue
        cache_name, label, _url = scheme
        if cache_name not in scheme_cache:
            scheme_cache[cache_name] = load_word_codes(scheme)
        word_code, rec_count = scheme_cache[cache_name]
        dst = Path(args.output) if args.output else output_path_for(src)
        stats = convert_file(src, dst, word_code, args.max_pos)
        print(f"  方案: {label}（码表 {rec_count} 条，字词 {len(word_code)} 个）")
        print(f"  输入 {stats['total']} 条 -> 输出 {stats['written']} 条到 {dst.name}")
        print(f"  不同编码 {stats['unique_codes']}，有重码 {stats['multi_groups']} 个，"
              f"最大重码 {stats['max_group']}，超上限截断 {stats['capped']} 条")
        if stats["over"]:
            top = "，".join(f"{c}:{n}" for c, n in stats["over"][:6])
            print(f"  超过 {args.max_pos} 的编码（前6）：{top}")
        for ln, word in stats["skipped"]:
            print(f"  跳过 第{ln}行（码表无此词）: {word!r}")
    print(f"\n完成：成功 {len(files) - failed} 个，失败 {failed} 个")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
