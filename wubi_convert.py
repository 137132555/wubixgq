#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""五笔码表转换工具：把「词组<TAB>编号」词库转成微软五笔可用的「编码 词组 位置」文本。

默认行为（不带参数直接运行）：
    读取  码表/原微软五笔86.txt   （没有则找 桌面/微软五笔.txt）
    输出  码表/微软五笔86.txt     （与原文件同目录；文件名去掉开头的「原」）

编码来源：Rime 五笔86 字典（wubi86.dict.yaml，随脚本放在同目录；缺失时自动下载）。
取码规则（五笔86 词组）：
    单字       该字在码表中的最长全码（3 或 4 个字母）
    二字词     第1字前2码 + 第2字前2码
    三字词     第1字首码 + 第2字首码 + 第3字前2码
    四字及以上 第1、2、3字首码 + 末字首码
位置：同一编码下按原文件出现顺序从 1 开始编号，超过 --max-pos（默认 9）的截为该值。
无法编码的条目（非汉字、码表里没有的偏旁部首等）会被跳过并打印出来。

用法：
    python wubi_convert.py                      # 自动找文件并转换
    python wubi_convert.py 输入.txt             # 指定输入，输出放在同目录
    python wubi_convert.py 输入.txt -o 输出.txt # 指定输入输出
    python wubi_convert.py --max-pos 9 --skip-log skipped.txt
"""
from __future__ import annotations

import argparse
import collections
import sys
import urllib.request
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
DICT_FILENAME = "wubi86.dict.yaml"
DICT_URLS = (
    "https://gcore.jsdelivr.net/gh/rime/rime-wubi@master/wubi86.dict.yaml",
    "https://fastly.jsdelivr.net/gh/rime/rime-wubi@master/wubi86.dict.yaml",
    "https://cdn.jsdelivr.net/gh/rime/rime-wubi@master/wubi86.dict.yaml",
)
MIN_DICT_SIZE = 1_000_000  # 正常码表约 2.2 MB，小于此值视为下载不完整
VALID_KEYS = set("abcdefghijklmnopqrstuvwxy")  # 五笔字根键；z 是通配/占位，不是有效编码
DEFAULT_INPUT_NAMES = ("原微软五笔86.txt", "微软五笔.txt")
OUTPUT_SUFFIX = "_编码_词组_位置"


def default_input() -> Path:
    """按顺序找默认输入文件：脚本目录/码表 → 脚本目录 → 桌面。"""
    candidates = [SCRIPT_DIR / "码表" / name for name in DEFAULT_INPUT_NAMES]
    candidates += [SCRIPT_DIR / name for name in DEFAULT_INPUT_NAMES]
    candidates += [Path.home() / "Desktop" / name for name in DEFAULT_INPUT_NAMES]
    for p in candidates:
        if p.is_file():
            return p
    raise FileNotFoundError(
        "找不到默认输入文件（原微软五笔86.txt / 微软五笔.txt），"
        "请把词库放在程序目录的「码表」文件夹，或直接用参数指定输入文件。"
    )


def default_output(input_path: Path) -> Path:
    """输出到输入同目录：去掉文件名开头的「原」，否则追加后缀。"""
    stem = input_path.stem
    if stem.startswith("原") and len(stem) > 1:
        new_stem = stem[1:]
    else:
        new_stem = stem + OUTPUT_SUFFIX
    return input_path.with_name(new_stem + ".txt")


def download_dict(dest: Path) -> None:
    """从镜像下载五笔86码表，校验完整性后写入 dest。"""
    last_err: Exception | None = None
    for url in DICT_URLS:
        try:
            print(f"下载五笔86码表: {url}", file=sys.stderr)
            req = urllib.request.Request(url, headers={"User-Agent": "wubi-convert/1.0"})
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = resp.read()
            if len(data) < MIN_DICT_SIZE or b"\n...\n" not in data:
                raise ValueError(f"文件不完整（{len(data)} 字节）")
            dest.write_bytes(data)
            return
        except Exception as exc:  # 换下一个镜像
            last_err = exc
            print(f"  失败: {exc}", file=sys.stderr)
    raise SystemExit(f"无法下载五笔86码表（已尝试 {len(DICT_URLS)} 个镜像）: {last_err}")


def parse_dict(path: Path) -> dict[str, str]:
    """解析 Rime 五笔86 码表，返回 单字 -> 最长全码。"""
    chars: dict[str, list[str]] = collections.defaultdict(list)
    started = False
    with path.open(encoding="utf-8") as f:
        for line in f:
            if line.startswith("..."):
                started = True
                continue
            if not started:
                continue
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            parts = line.rstrip("\r\n").split("\t")
            if len(parts) < 2:
                continue
            text, code = parts[0], parts[1].strip().lower()
            if len(text) != 1:
                continue
            if not code or len(code) > 4 or any(ch not in VALID_KEYS for ch in code):
                continue
            chars[text].append(code)
    if not chars:
        raise SystemExit(f"码表为空或格式不对: {path}")
    # 取最长全码（去掉一级简码等短码）；同长度保留先出现的
    return {ch: max(codes, key=len) for ch, codes in chars.items()}


def wubi_code(word: str, full: dict[str, str]) -> str | None:
    """返回词组的五笔86全码；有字不在码表（或只有占位码）时返回 None。"""
    if not word or any(ch not in full for ch in word):
        return None
    codes = [full[ch] for ch in word]
    if len(word) == 1:
        return codes[0]
    if len(word) == 2:
        return codes[0][:2] + codes[1][:2]
    if len(word) == 3:
        return codes[0][0] + codes[1][0] + codes[2][:2]
    return codes[0][0] + codes[1][0] + codes[2][0] + codes[-1][0]


def read_lines(path: Path) -> list[str]:
    """按 UTF-8(带/不带BOM) 读取，失败则按 GB18030 读取。"""
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "gb18030"):
        try:
            return raw.decode(enc).splitlines()
        except UnicodeDecodeError:
            continue
    raise SystemExit(f"无法识别文件编码: {path}")


def convert(input_path: Path, output_path: Path, full: dict[str, str],
            max_pos: int = 9, skip_log: Path | None = None) -> dict:
    rows: list[tuple[str, str]] = []            # (编码, 词组)，保持原文件顺序
    skipped: list[tuple[int, str, str]] = []    # (行号, 原文, 原因)

    for lineno, line in enumerate(read_lines(input_path), 1):
        if not line.strip():
            continue
        word = line.split("\t")[0].strip()
        if not word:
            skipped.append((lineno, line, "空词组"))
            continue
        code = wubi_code(word, full)
        if code is None:
            skipped.append((lineno, line, "含码表中没有的字"))
            continue
        rows.append((code, word))

    rank: collections.Counter[str] = collections.Counter()
    groups: collections.Counter[str] = collections.Counter()
    out_lines: list[str] = []
    capped = 0
    for code, word in rows:
        rank[code] += 1
        groups[code] += 1
        pos = rank[code]
        if pos > max_pos:
            capped += 1
            pos = max_pos
        out_lines.append(f"{code} {word} {pos}")

    output_path.write_bytes(("\r\n".join(out_lines) + "\r\n").encode("utf-8-sig"))

    if skip_log is not None:
        log_lines = [f"{ln}\t{content}\t{reason}" for ln, content, reason in skipped]
        skip_log.write_bytes(("\r\n".join(log_lines) + ("\r\n" if log_lines else "")).encode("utf-8-sig"))

    return {
        "input": len(rows) + len(skipped),
        "written": len(out_lines),
        "skipped": skipped,
        "unique_codes": len(groups),
        "multi_groups": sum(1 for n in groups.values() if n > 1),
        "multi_words": sum(n for n in groups.values() if n > 1),
        "capped": capped,
        "big_groups": {c: n for c, n in groups.items() if n > max_pos},
    }


def main(argv: list[str] | None = None) -> int:
    try:  # 防止控制台编码无法显示个别生僻字
        sys.stdout.reconfigure(errors="replace")
        sys.stderr.reconfigure(errors="replace")
    except Exception:
        pass

    parser = argparse.ArgumentParser(
        description="把「词组<TAB>编号」词库转换为「编码 词组 位置」文本（五笔86）",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("input", nargs="?", help="输入词库文本；省略时自动在 码表/、程序目录、桌面 查找")
    parser.add_argument("-o", "--output", help="输出文件；默认与输入同目录，文件名去掉开头的「原」")
    parser.add_argument("--dict", dest="dict_path", help=f"五笔86码表路径，默认 {DICT_FILENAME}（与脚本同目录）")
    parser.add_argument("--max-pos", type=int, default=9, help="候选项位置上限")
    parser.add_argument("--skip-log", help="把无法编码的条目写入该文件")
    args = parser.parse_args(argv)

    if args.input:
        input_path = Path(args.input)
        if not input_path.is_file():
            parser.error(f"输入文件不存在: {input_path}")
    else:
        try:
            input_path = default_input()
        except FileNotFoundError as exc:
            parser.error(str(exc))

    output_path = Path(args.output) if args.output else default_output(input_path)
    dict_path = Path(args.dict_path) if args.dict_path else SCRIPT_DIR / DICT_FILENAME
    if not dict_path.is_file() or dict_path.stat().st_size < MIN_DICT_SIZE:
        download_dict(dict_path)

    full = parse_dict(dict_path)
    stats = convert(input_path, output_path, full, args.max_pos,
                    Path(args.skip_log) if args.skip_log else None)

    print(f"输入: {input_path}")
    print(f"码表字头: {len(full)}  输入条目: {stats['input']}  已输出: {stats['written']}")
    print(f"不同编码: {stats['unique_codes']}  有重码的编码: {stats['multi_groups']}（涉及 {stats['multi_words']} 条）")
    print(f"位置超过 {args.max_pos} 被截断的条目: {stats['capped']}")
    for code, n in sorted(stats["big_groups"].items(), key=lambda kv: -kv[1]):
        print(f"  重码超限编码 {code}: {n} 条")
    for ln, content, reason in stats["skipped"]:
        print(f"  跳过 第{ln}行 [{reason}]: {content!r}")
    print(f"输出文件: {output_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
