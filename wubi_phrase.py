# -*- coding: utf-8 -*-
"""
五笔助手（Python 版）
====================

用 Python 复刻 wubi-lex-master（aardio/wubi-lex）的「码表」与「短语」功能，
包含 3 个切换页面：

    页面1「码表」：查询系统码表 / 合并安装到系统码表（4 个前缀 × 9 个候选）
    页面2「短语」：读取系统短语 / 安装到系统短语（对应原 phrase.aardio）
    页面3「组合短语」：文本框 + 组合插入 / 替换 / 删除（对系统短语词库 EUDP 操作）

对应关系（wubi-lex-master 源码 → 本文件）：
    dlg/dict/phrase.aardio       —— PhraseFrame（短语页面）
    dlg/dict/phraseHelp.aardio   —— HELP_TEXT + show_help
    lib/wubi/phrase.aardio       —— load_map / load / save_to_system（短语二进制）
    lib/wubi/lexFile.aardio      —— parse_lex_binary / build_lex_binary（码表二进制）
    lib/wubi/text.aardio         —— encode_text / decode_text
    lib/tsfUtil.aardio           —— install_to_system / install_lex_merge

仅使用 Python 标准库（tkinter / struct / subprocess / winreg / re / threading …）。

用法：
    python wubi_phrase.py            # 打开主窗口
    python wubi_phrase.py --selftest # 运行二进制往返自测（不触碰系统文件）

说明：
    - 窗口位置/大小退出时保存到脚本同目录 win-location.txt（x,y,宽,高），下次启动恢复。
    - 系统短语文件：%APPDATA%\\Microsoft\\InputMethod\\Chs\\ChsWubiEUDPv1.lex / v2.lex
    - 系统码表文件：%WINDIR%\\InputMethod\\CHS\\ChsWubiNew.lex / ChsWubi.lex
    - 安装码表/短语需要管理员权限（写系统码表会结束 ctfmon/ChsIME 并借用文件权限）。
"""

import os
import re
import sys
import time
import struct
import shutil
import queue
import threading
import subprocess
import ctypes

try:
    import winreg
except ImportError:  # 非 Windows 环境
    winreg = None

import tkinter as tk
from tkinter import ttk, messagebox, filedialog

try:  # 可选：安装 tkinterdnd2 后可拖拽短语文件
    from tkinterdnd2 import DND_FILES, TkinterDnD
    HAS_DND = True
except Exception:
    HAS_DND = False


# --------------------------------------------------------------------------- #
# 常量
# --------------------------------------------------------------------------- #

PHRASE_MAGIC = b"mschxudp"   # 系统短语二进制文件魔数
LEX_MAGIC = b"imscwubi"      # 系统码表二进制文件魔数

APP_TITLE = "五笔助手"


# --------------------------------------------------------------------------- #
# 空白字符编解码（对应 lib/wubi/text.aardio）
# --------------------------------------------------------------------------- #

_WHITESPACE_RE = re.compile(r"[\t\n\r\f\v ]")
_DECODE_RE = re.compile(r"%(?:20|09|0D|0A)")


def encode_text(txt):
    """把文本中的空白字符编码为 %XX，避免与短语格式中的分隔符混淆。"""
    return _WHITESPACE_RE.sub(lambda m: "%" + format(ord(m.group(0)), "02X"), txt)


def decode_text(txt):
    """把 %20 / %09 / %0D / %0A 还原为对应空白字符。"""
    def repl(m):
        return chr(int(m.group(0)[1:], 16))
    return _DECODE_RE.sub(repl, txt)


# --------------------------------------------------------------------------- #
# 默认短语（对应 wubi.phrase.default）
# --------------------------------------------------------------------------- #

DEFAULT_PHRASES = """aar=aardio
zzrq=2,%yyyy%年%MM%月%dd%日
zzsj=2,%yyyy%年%MM%月%dd%日 %HH%:%mm%:%ss%
z=$[『』 「」 🤝 ✊ 👍 👋 💪 🙏 └──] 
zzkh=$[「」『』〖〗《》〈〉〔〕【】≮≯≤≥]
zzbd=$[．· …… … ～ ── ─ ‖ ∵ ∴ ☆ ★ ○ ● ◎ ◇ ◆ □ ■ △ ▲ ※ 〓]
zzbq=$[🤝👍💪👋🙏😄😂🤣😍☹😭😇]
zzfh=$[🆗☑❎✔❌🉑🈲🈴💯ℹ💬✍♀♂✉☎☯☝✈✂📈✨]
zzsx=$[.%‰√×÷＋－＜＝＞±∈∏∑∕∝∞∟∠∣∥∧∨∩∪∫∮∴∵∷∽≈≌≒≠≡≤≥≦≧≮≯⊕⊙⊥⊿]
zzjt=$[→↑←↓↖↗↘↔↕↰↱↲↳↴↵↶↷↼↽↾↿⇀⇁⇂⇃↹↺↻⇄⇅⇆⇇⇈⇉⇊⇋⇌⇍⇎⇏⇐⇑⇒⇓⇔⇕⇖⇗⇘⇙⇚⇛⇜⇝⇞⇟⇠⇡⇢⇣⇤⇥⇦⇧⇨⇩⇪]
zzys=$[①②③④⑤⑥⑦⑧⑨⑩⓪]
zzsz=$[❶❷❸❹❺❻❼❽❾❿]
zzdl=$[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩⅪⅫ]
zzxl=$[ⅰⅱⅲⅳⅴⅵⅶⅷⅸⅹ]
zzds=$[⒈⒉⒊⒋⒌⒍⒎⒏⒐⒑⒒⒓⒔⒕⒖⒗⒘⒙⒚⒛]
zzzm=$[ⓐⓑⓒⓓⓔⓕⓖⓗⓘⓙⓚⓛⓜⓝⓞⓟⓠⓡⓢⓣⓤⓥⓦⓧⓨⓩ]
zzzs=$[㈠㈡㈢㈣㈤㈥㈦㈧㈨㈩]
zzqx=$[☀☁☂☃☼♨☄๑]
zzts=$[℃°♂♀§№＃＆＠＼＾＿￣]
zzxx=$[αβγδεζηθικλμνξοπρστυφχψω]
zzzy=$[ㄅㄆㄇㄈㄉㄊㄋㄌㄍㄎㄏㄐㄑㄒㄓㄔㄕㄖㄗㄘㄙㄧㄨㄩㄚㄛㄜㄝㄞㄟㄠㄡㄢㄣㄤㄥㄦ]
zzry=$[あいうえおかきくけこさしすせそたちつてとなにぬねのはひふへほまみむめもやゆよらりるれろわをん]
zzrz=$[がぎぐげござじずぜぞだぢづでどばびぶべぼぱぴぷぺぽゃゅょ]
zzpj=$[アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワヲン]
zzpz=$[ガギグゲゴザジズゼゾダヂヅデドバビブベボパピプペポャュョ]
zzpy=$[āáǎàōóǒòêēéěèīíǐìǖǘǚǜüūúǔù]
zzey=$[АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩъыьЭЮЯ]
zzxe=$[абвгдеёжзийклмнопрстуфхцчшщъыьэюя]
zzfy=$[ÀÉÈÊÎÏÙÛÇàâäéèêëìîïôöùûüœç]
zzdz=$[子丑寅卯辰巳午未申酉戌亥]
zzbg=$[乾☰ 兑☱ 离☲ 震☳ 巽☴ 坎☵ 艮☶ 坤☷ ⚊ ⚋]
zzxq=$[♔♕♖♗♘♙♚♛♜♝♞♟]
zzpk=$[♠♡♢♣♤♥♦♧]
zzwx=$[♩♪♫♬♭♮♯]
"""


# --------------------------------------------------------------------------- #
# 后台线程工具：worker 在后台执行，结果通过队列回到主线程回调（线程安全）
# --------------------------------------------------------------------------- #

def _run_async(root, worker, done):
    """在后台线程执行 worker()，完成后在主线程回调 done(result, err)。

    约定：worker 返回结果 result；若 worker 抛异常则回调 done(None, 异常信息)。
    done 始终在主线程被调用（通过 after 轮询队列，不跨线程直接操作 Tk）。
    """
    q = queue.Queue()

    def _target():
        try:
            q.put((True, worker()))
        except Exception as e:  # noqa: BLE001 —— 后台线程兜底，避免进程崩溃
            q.put((False, str(e)))

    threading.Thread(target=_target, daemon=True).start()

    def _poll():
        try:
            ok, payload = q.get_nowait()
        except queue.Empty:
            root.after(50, _poll)
            return
        if ok:
            done(payload, None)
        else:
            done(None, payload)

    root.after(50, _poll)


# --------------------------------------------------------------------------- #
# 系统短语路径（对应 wubi.phrase.getWubiUdpPrimaryPath）
# --------------------------------------------------------------------------- #

def get_wubi_udp_primary_path():
    appdata = os.environ.get("APPDATA")
    if not appdata:
        return None
    chs = os.path.join(appdata, "Microsoft", "InputMethod", "Chs")
    p1 = os.path.join(chs, "ChsWubiEUDPv1.lex")
    p2 = os.path.join(chs, "ChsWubiEUDPv2.lex")

    if not os.path.exists(p2):
        return p1
    if not os.path.exists(p1):
        return p2
    try:
        t1 = os.path.getmtime(p1)
    except OSError:
        return p2
    try:
        t2 = os.path.getmtime(p2)
    except OSError:
        return p1
    return p1 if t1 > t2 else p2


# --------------------------------------------------------------------------- #
# 读取：二进制短语 → 映射表（对应 wubi.phrase.loadMap）
# --------------------------------------------------------------------------- #

def load_map(path):
    if not os.path.exists(path):
        return None, "短语词库为空"
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        return None, "不支持当前版本的短语词库格式"

    if not data:
        return None, "短语词库内容为空"
    if data[:8] != PHRASE_MAGIC:
        return None, "不支持当前版本的短语词库格式"
    if len(data) < 64:
        return None, "短语词库格式错误"

    (magic, version, phrase_offset_start, phrase_start,
     phrase_end, count, timestamp) = struct.unpack_from("<7i", data, 8)

    if count <= 0:
        return None, "短语词库内容为空"
    if phrase_offset_start < 0 or phrase_offset_start + count * 4 > len(data):
        return None, "短语词库格式错误"

    offsets = list(struct.unpack_from("<%di" % count, data, phrase_offset_start))
    offsets.append(phrase_end - phrase_start)

    phrase_map = {}
    for i in range(count):
        prev_offset = offsets[i]
        next_offset = offsets[i + 1]
        pos = phrase_start + prev_offset
        if pos + 16 > len(data):
            break

        (cb_size, cb_size2, off, candidate, unknown, unknown2,
         deleted, reserved, reserved2) = struct.unpack_from("<HHHBBBBHI", data, pos)

        if cb_size != 16:
            return None, "不支持当前版本的短语词库格式"

        code_units = (off - cb_size) // 2
        code_bytes = code_units * 2
        if code_bytes < 0 or pos + 16 + code_bytes > len(data):
            break
        code = data[pos + 16: pos + 16 + code_bytes].decode("utf-16-le", "replace")
        code = code.rstrip("\x00")

        text_bytes = next_offset - prev_offset - off
        text_units = text_bytes // 2
        if text_bytes < 0:
            continue
        text_pos = pos + off
        if text_pos + text_units * 2 > len(data):
            break
        text = data[text_pos: text_pos + text_units * 2].decode("utf-16-le", "replace")
        text = text.rstrip("\x00")

        if not deleted:
            phrase_map.setdefault(code, []).append([text, candidate, text_units - 1])

    return phrase_map, None


# --------------------------------------------------------------------------- #
# 读取：映射表 → 文本短语（对应 wubi.phrase.load）
# --------------------------------------------------------------------------- #

def load(path):
    phrase_map, err = load_map(path)
    if phrase_map is None:
        return None, err

    code_list = sorted(phrase_map.keys())
    lines = []

    for code in code_list:
        phrases = phrase_map[code]
        phrases.sort(key=lambda p: p[1])

        if len(phrases) > 1:
            chars = []
            ok = True
            for idx, p in enumerate(phrases, start=1):
                if p[1] != idx or p[2] > 2:
                    ok = False
                    break
                chars.append(encode_text(p[0]))
            if ok and len(chars) == len(phrases):
                lines.append("%s\t$[%s]\r\n" % (code, " ".join(chars)))
                continue

        for p in phrases:
            if not p[0]:
                continue
            lines.append("%s\t%s\t%d\r\n" % (code, encode_text(p[0]), p[1]))

    return "".join(lines), None


def load_from_system():
    path = get_wubi_udp_primary_path()
    if path:
        return load(path)
    return None, "系统短语词库为空"


# --------------------------------------------------------------------------- #
# 写入：文本短语 → 短语数组（对应 wubi.phrase.saveToSystem 的解析部分）
# --------------------------------------------------------------------------- #

_TIME_VAR_MAP = {
    "year": "%yyyy%",
    "year_yy": "%yy%",
    "month_mm": "%MM%",
    "month": "%M%",
    "day": "%dd%",
    "day_dd": "%dd%",
    "fullhour": "%HH%",
    "minute": "%mm%",
    "second": "%ss%",
}


def _replace_time_vars(s):
    def repl(m):
        return _TIME_VAR_MAP.get(m.group(1), m.group(0))
    return re.sub(r"\$(\w+)", repl, s)


def parse_phrase_text(phrase_text):
    phrase_text = re.sub(r"/\*.*?\*/", "", phrase_text, flags=re.S)

    phrase_array = []
    order_map = {}
    multiline = False

    for raw_line in phrase_text.splitlines():
        line = raw_line.strip()
        if line == "":
            continue

        code = phrase = None
        order = None

        m = re.match(r"([a-z]+)\s*=\s*(\d+)\s*,\s*(.+)", line)
        if m:
            code, order, phrase = m.group(1), int(m.group(2)), m.group(3)
            order_map[code] = order
            phrase_array.append([code, phrase, order])
            multiline = False
            continue

        m = re.match(r"([a-z]+),(\d+)=#?(.*)", line)
        if m:
            code, order, phrase = m.group(1), int(m.group(2)), m.group(3)
            order_map[code] = order
            phrase = _replace_time_vars(phrase)
            if not phrase.startswith("$"):
                phrase_array.append([code, phrase, order])
                multiline = (phrase == "")
                continue
            else:
                order = None
        else:
            m = re.match(r"([a-z]+)\s*=\s*(.*)", line)
            if m:
                code, phrase = m.group(1), m.group(2)
                order = None
                multiline = (phrase == "")
            elif multiline:
                if phrase_array:
                    last = phrase_array[-1]
                    last[1] = last[1] + ("\n" if last[1] else "") + line
                continue
            elif re.search(r"\s+\d+$", line):
                m = re.match(r"([a-z]+)\s+(.+?)\s+(\d+)$", line)
                if m:
                    code, phrase, order = m.group(1), m.group(2), int(m.group(3))
            else:
                order = None
                m = re.match(r"([a-z]+)\s+(.+)", line)
                if m:
                    code, phrase = m.group(1), m.group(2)
                else:
                    m = re.match(r"^([^\s]\S*)\s+([a-z]{1,4})[\s\d]*$", line)
                    if m:
                        phrase, code = m.group(1), m.group(2)

        if code is not None and phrase is not None:
            if order is None:
                m = re.match(r"^\$\[(.+)\]$", phrase)
                if m:
                    content = m.group(1)
                    if " " in content:
                        items = re.sub(r"  +", " ", content).split(" ")
                    else:
                        items = list(content)
                    for i, item in enumerate(items, start=1):
                        phrase_array.append([code, item, i])
                    order_map[code] = len(items)
                    continue
                else:
                    order = int(order_map.get(code, 0)) + 1

            if order:
                order_map[code] = order
                phrase_array.append([code, phrase, order])

    return phrase_array


def _build_phrase_binary(phrase_array):
    phrase_array = sorted(phrase_array, key=lambda x: x[0])
    count = len(phrase_array)
    phrase_start = 64 + 4 * count
    timestamp = int(time.time())

    records = []
    for code, text, order in phrase_array:
        code_utf16 = code.encode("utf-16-le")
        code_units = len(code_utf16) // 2
        offset_field = 16 + (code_units + 1) * 2
        candidate = int(order) if order else 1
        candidate = max(0, min(candidate, 255))

        rec_header = struct.pack(
            "<HHHBBBBHI", 16, 16, offset_field, candidate, 6, 0, 0, 0, 0)
        text_decoded = decode_text(text)
        rec = (rec_header + code_utf16 + b"\x00\x00"
               + text_decoded.encode("utf-16-le") + b"\x00\x00")
        records.append(rec)

    offsets = []
    pos = 0
    for rec in records:
        offsets.append(pos)
        pos += len(rec)

    body = b"".join(records)
    phrase_end = phrase_start + pos
    offsets_bin = struct.pack("<%di" % count, *offsets) if count else b""

    header = (PHRASE_MAGIC
              + struct.pack("<7i", 0x00600002, 1, 64, phrase_start,
                            phrase_end, count, timestamp)
              + b"\x00" * 28)

    return header + offsets_bin + body


# --------------------------------------------------------------------------- #
# 写入系统短语（对应 wubi.phrase.saveToSystem / tsfUtil.intallPhrase）
# --------------------------------------------------------------------------- #

def _run_cmd(args):
    try:
        subprocess.run(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception:
        pass


def _kill_process(name):
    """快速结束指定映像名的进程（Toolhelp 快照 + TerminateProcess，无子进程开销）。"""
    if os.name != "nt":
        return
    try:
        TH32CS_SNAPPROCESS = 0x00000002
        PROCESS_TERMINATE = 0x0001

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [
                ("dwSize", ctypes.c_ulong),
                ("cntUsage", ctypes.c_ulong),
                ("th32ProcessID", ctypes.c_ulong),
                ("th32DefaultHeapID", ctypes.c_void_p),
                ("th32ModuleID", ctypes.c_ulong),
                ("cntThreads", ctypes.c_ulong),
                ("th32ParentProcessID", ctypes.c_ulong),
                ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", ctypes.c_ulong),
                ("szExeFile", ctypes.c_wchar * 260),
            ]

        kernel32 = ctypes.windll.kernel32
        kernel32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
        kernel32.OpenProcess.restype = ctypes.c_void_p
        kernel32.Process32FirstW.argtypes = [ctypes.c_void_p, ctypes.POINTER(PROCESSENTRY32W)]
        kernel32.Process32NextW.argtypes = [ctypes.c_void_p, ctypes.POINTER(PROCESSENTRY32W)]
        kernel32.TerminateProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]

        snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if not snap or snap == ctypes.c_void_p(-1).value:
            return
        try:
            entry = PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
            if not kernel32.Process32FirstW(snap, ctypes.byref(entry)):
                return
            target = name.lower()
            while True:
                exe = entry.szExeFile.lower() if entry.szExeFile else ""
                if exe == target:
                    h = kernel32.OpenProcess(PROCESS_TERMINATE, False, entry.th32ProcessID)
                    if h:
                        kernel32.TerminateProcess(h, 0)
                        kernel32.CloseHandle(h)
                if not kernel32.Process32NextW(snap, ctypes.byref(entry)):
                    break
        finally:
            kernel32.CloseHandle(snap)
    except Exception:
        pass


def _write_phrase_binary_to_system(content):
    """把已构建好的短语二进制内容写入系统短语词库（v1/v2）。

    短语文件位于用户目录，通常可直接覆盖写入（无权限/占用问题），
    仅在失败时才回退到「结束输入法进程 → 重试」的慢路径。
    """
    appdata = os.environ.get("APPDATA")
    if not appdata:
        return None, "写入系统短语词库失败"
    chs_dir = os.path.join(appdata, "Microsoft", "InputMethod", "Chs")
    path_v1 = os.path.join(chs_dir, "ChsWubiEUDPv1.lex")
    path_v2 = os.path.join(chs_dir, "ChsWubiEUDPv2.lex")

    try:
        os.makedirs(chs_dir, exist_ok=True)
    except OSError:
        pass

    def _write():
        with open(path_v2, "wb") as f:
            f.write(content)
        shutil.copyfile(path_v2, path_v1)

    try:
        _write()
    except OSError:
        _kill_process("ctfmon.exe")
        _kill_process("ChsIME.exe")
        time.sleep(0.1)
        try:
            _write()
        except OSError as e:
            return None, "写入系统短语词库失败：%s" % e

    return True, None


def save_to_system(phrase_text):
    if not phrase_text:
        return None, "输入文本为空"
    phrase_array = parse_phrase_text(phrase_text)
    content = _build_phrase_binary(phrase_array)
    return _write_phrase_binary_to_system(content)


def install_to_system(phrase_text):
    if winreg is not None:
        try:
            with winreg.CreateKey(
                    winreg.HKEY_CURRENT_USER,
                    r"Software\Microsoft\InputMethod\Settings\CHS") as key:
                winreg.SetValueEx(key, "Enable Wubi EUDP", 0, winreg.REG_DWORD, 1)
        except OSError:
            pass
    return save_to_system(phrase_text)


# --------------------------------------------------------------------------- #
# 系统版本判断（对应界面中的 is1703Later）
# --------------------------------------------------------------------------- #

def is_1703_later():
    try:
        v = sys.getwindowsversion()
    except AttributeError:
        return False
    return v.major > 10 or (v.major == 10 and (v.minor > 0 or v.build >= 15063))


# --------------------------------------------------------------------------- #
# 系统码表（对应 wubi.lexFile：imscwubi 二进制读写）
# --------------------------------------------------------------------------- #

def get_system_lex_path():
    windir = os.environ.get("WINDIR", r"C:\Windows")
    for name in ("ChsWubiNew.lex", "ChsWubi.lex"):
        p = os.path.join(windir, "InputMethod", "CHS", name)
        if os.path.exists(p):
            return p
    return os.path.join(windir, "InputMethod", "CHS", "ChsWubiNew.lex")


def _parse_lex_binary_data(data):
    """解析 imscwubi 二进制码表，返回 [(code, word, weight), ...]。"""
    if data[:8] != LEX_MAGIC or len(data) < 64:
        return None

    (major, minor, index_offset, table_offset,
     file_size, unknown) = struct.unpack_from("<HHiiii", data, 8)

    result = []
    pos = table_offset
    end = min(file_size, len(data))
    while pos + 14 <= end:
        length, weight, code_len, c0, c1, c2, c3 = struct.unpack_from("<HHHHHHH", data, pos)
        code = data[pos + 6: pos + 14][: code_len * 2].decode("utf-16-le", "replace")
        text_len = length - 16
        if text_len < 0:
            break
        word = data[pos + 14: pos + 14 + text_len].decode("utf-16-le", "replace")
        result.append((code, word, weight))
        pos += length
    return result


def parse_lex_binary(path):
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        return None
    return _parse_lex_binary_data(data)


def _lex_record(code, word, weight):
    code_utf16 = code.encode("utf-16-le")
    code_units = len(code_utf16) // 2
    code_padded = code_utf16[:8].ljust(8, b"\x00")
    word_utf16 = word.encode("utf-16-le")
    length = 16 + len(word_utf16)
    weight = max(0, min(int(weight) or 0, 0xFFFF))
    return (struct.pack("<HHH", length, weight, code_units)
            + code_padded + word_utf16 + b"\x00\x00")


def build_lex_binary(entries):
    """把 [(code, word, weight), ...] 序列化为 imscwubi 二进制码表。"""
    entries = sorted(entries, key=lambda e: (e[0], e[2]))

    code_order = []
    code_words = {}
    for code, word, weight in entries:
        if code not in code_words:
            code_words[code] = []
            code_order.append(code)
        code_words[code].append((word, weight))
    code_order.sort()

    table_offset = 0xA8
    records = []
    byte_len = 0
    alpha_index = [0] * 26
    prev_alpha = ord('a') - 1

    for code in code_order:
        first_ord = ord(code[0])
        while prev_alpha < first_ord:
            prev_alpha += 1
            if prev_alpha <= ord('z'):
                alpha_index[prev_alpha - ord('a')] = byte_len
        for word, weight in code_words[code]:
            rec = _lex_record(code, word, weight)
            records.append(rec)
            byte_len += len(rec)

    while prev_alpha < ord('z'):
        prev_alpha += 1
        alpha_index[prev_alpha - ord('a')] = byte_len

    body = b"".join(records)
    file_size = table_offset + byte_len
    header = (LEX_MAGIC
              + struct.pack("<HHiiii", 1, 1, 0x40, table_offset, file_size, 0x78563412)
              + b"\x00" * 36)
    alpha_bin = struct.pack("<26i", *alpha_index)
    return header + alpha_bin + body


def _grant_write(path):
    if not os.path.exists(path):
        return
    _run_cmd(["takeown", "/f", path])
    _run_cmd(["icacls", path, "/grant", "Administrators:(F)"])


def _restore_owner(path):
    if not os.path.exists(path):
        return
    _run_cmd(["icacls", path, "/setowner", "NT SERVICE\\TrustedInstaller"])


def write_system_lex(binary):
    """把二进制码表写入系统码表文件（ChsWubiNew.lex 与 ChsWubi.lex）。

    快路径：系统码表通常已对 Administrators 授予完全控制，管理员进程可直接覆写；
    仅在无权限时才回退到「takeown + icacls 授权 → 写 → 恢复所有者」的慢路径。
    """
    windir = os.environ.get("WINDIR", r"C:\Windows")
    chs = os.path.join(windir, "InputMethod", "CHS")
    targets = [os.path.join(chs, "ChsWubiNew.lex"),
               os.path.join(chs, "ChsWubi.lex")]

    _kill_process("ctfmon.exe")
    _kill_process("ChsIME.exe")

    for p in targets:
        try:
            with open(p, "wb") as f:
                f.write(binary)
        except OSError:
            _grant_write(p)
            try:
                with open(p, "wb") as f:
                    f.write(binary)
            except OSError as e:
                _restore_owner(p)
                return None, "写入系统码表失败（需要管理员权限）：%s" % e
            _restore_owner(p)
    return True, None


def install_lex_merge(grid_words):
    """合并安装：把 grid_words 里各编码的候选更新进系统码表，其余编码保留。

    grid_words: {code: [word, ...]}（已按候选顺序排列）。
    """
    path = get_system_lex_path()
    entries = parse_lex_binary(path)
    if entries is None:
        return None, "系统码表不能为空"

    code_map = {}
    code_order = []
    for code, word, weight in entries:
        if code not in code_map:
            code_map[code] = []
            code_order.append(code)
        code_map[code].append((word, weight))

    for code, words in grid_words.items():
        new_list = [(w, i) for i, w in enumerate(words, 1)]
        if new_list:
            if code not in code_map:
                code_order.append(code)
            code_map[code] = new_list
        else:
            code_map.pop(code, None)
            if code in code_order:
                code_order.remove(code)

    new_entries = []
    for code in sorted(code_order):
        for word, weight in code_map[code]:
            new_entries.append((code, word, weight))

    binary = build_lex_binary(new_entries)
    return write_system_lex(binary)


def _utf16_units(s):
    return len(s.encode("utf-16-le")) // 2


def sync_grid_to_phrase(grid_words):
    """页1安装后的同步：把网格里的候选同时写入系统短语（EUDP）。

    对 grid_words 里的每个编码：短语词库中该编码的候选也改成同样的词（顺序为 1..n）；
    空列表则把该编码从短语词库删掉。这样页1/页2两边看到的数据一致。
    """
    path = get_wubi_udp_primary_path()
    phrase_map = {}
    if path and os.path.exists(path):
        phrase_map, err = load_map(path)
        if phrase_map is None:
            return None, err

    for code, words in grid_words.items():
        if words:
            phrase_map[code] = [[w, i, _utf16_units(w)] for i, w in enumerate(words, 1)]
        else:
            phrase_map.pop(code, None)

    arr = []
    for code, phrases in phrase_map.items():
        for text, candidate, _units in phrases:
            arr.append([code, text, candidate])

    content = _build_phrase_binary(arr)
    return _write_phrase_binary_to_system(content)


def sync_phrase_text_to_lex(phrase_text):
    """页2安装后的同步：把文本短语里出现的编码同时写进系统码表。

    每个编码的候选词按文本中的候选位置排序后作为码表候选（权重 = 候选顺序 1..n）。
    """
    phrase_array = parse_phrase_text(phrase_text)
    by_code = {}
    for code, text, order in phrase_array:
        by_code.setdefault(code, []).append(
            (int(order) if order else 1, decode_text(text)))

    grid_words = {}
    for code, items in by_code.items():
        items.sort(key=lambda x: x[0])
        grid_words[code] = [w for _, w in items]

    return install_lex_merge(grid_words)


# --------------------------------------------------------------------------- #
# 页面3：组合短语 —— 对系统短语词库做 组合插入 / 替换 / 删除
# --------------------------------------------------------------------------- #

def parse_combo_lines(text):
    """解析组合短语文本：每行 编码<Tab>候选词<Tab>候选词位置。

    返回 (items, errors)：items 为 [(code, word, position), ...]。
    """
    items = []
    errors = []
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        parts = line.split("\t")
        if len(parts) < 3:
            parts = line.split(None, 2)
        if len(parts) < 3:
            errors.append("第 %d 行格式不对（应为 编码<Tab>候选词<Tab>候选词位置）：%s"
                          % (lineno, line))
            continue
        code = parts[0].strip().lower()
        word = parts[1].strip()
        pos_s = parts[2].strip()
        if not re.fullmatch(r"[a-z]{1,4}", code):
            errors.append("第 %d 行编码不对：%s" % (lineno, code))
            continue
        if not word:
            errors.append("第 %d 行候选词为空" % lineno)
            continue
        try:
            pos = int(pos_s)
        except ValueError:
            errors.append("第 %d 行候选位置不是数字：%s" % (lineno, pos_s))
            continue
        if pos < 1:
            errors.append("第 %d 行候选位置必须 >= 1" % lineno)
            continue
        items.append((code, decode_text(word), pos))
    return items, errors


def _phrase_units(s):
    return len(s.encode("utf-16-le")) // 2


def _combo_insert(phrase_map, items):
    """组合插入：在候选位置 pos 插入新词，原来 pos 及之后的候选整体后移一位。"""
    for code, word, pos in items:
        lst = phrase_map.setdefault(code, [])
        for e in lst:
            if e[1] >= pos:
                e[1] = min(e[1] + 1, 255)
        lst.append([word, pos, _phrase_units(word)])
    return phrase_map


def _combo_replace(phrase_map, items):
    """替换：按（编码 + 候选词位置）匹配，用文本里的新词替换旧词。"""
    for code, word, pos in items:
        for e in phrase_map.get(code, []):
            if e[1] == pos:
                e[0] = word
                e[2] = _phrase_units(word)
    return phrase_map


def _combo_delete(phrase_map, items):
    """删除：按（编码 + 候选词）匹配删除；其余候选的候选词位置数字保持不动。"""
    for code, word, pos in items:
        lst = phrase_map.get(code)
        if not lst:
            continue
        keep = [e for e in lst if e[0] != word]
        if keep:
            phrase_map[code] = keep
        else:
            phrase_map.pop(code, None)
    return phrase_map


def apply_combo_operation(operation, text):
    """对系统短语词库执行组合操作：insert / replace / delete。返回 (ok, message)。"""
    items, errors = parse_combo_lines(text)
    if errors:
        return None, "\n".join(errors[:10])
    if not items:
        return None, "文本框为空（每行格式：编码<Tab>候选词<Tab>候选词位置）"

    path = get_wubi_udp_primary_path()
    phrase_map = {}
    if path and os.path.exists(path):
        phrase_map, err = load_map(path)
        if phrase_map is None:
            return None, err

    if operation == "insert":
        _combo_insert(phrase_map, items)
        verb = "插入"
    elif operation == "replace":
        _combo_replace(phrase_map, items)
        verb = "替换"
    elif operation == "delete":
        _combo_delete(phrase_map, items)
        verb = "删除"
    else:
        return None, "未知操作：%s" % operation

    arr = []
    for code, phrases in phrase_map.items():
        phrases.sort(key=lambda e: e[1])
        for text_, candidate, _units in phrases:
            arr.append([code, text_, candidate])

    content = _build_phrase_binary(arr)
    ret, err = _write_phrase_binary_to_system(content)
    if not ret:
        return None, err or "写入系统短语词库失败"

    # 和页2安装一致：同步写进系统码表，保证页1/页2 两边数据一致
    grid_words = {}
    for code, phrases in phrase_map.items():
        ordered = sorted(phrases, key=lambda p: p[1])
        grid_words[code] = [p[0] for p in ordered]
    ret, err = install_lex_merge(grid_words)
    if not ret:
        return None, err or "同步系统码表失败"

    return True, "已%s %d 条" % (verb, len(items))


def build_char_code_map(records):
    """单字 → 最长的、长度 >= 2 的按键编码（对应 lexFile.getCachCharCodes）。"""
    m = {}
    for code, word, weight in records:
        if len(code) < 2:
            continue
        if len(word) == 1:
            cur = m.get(word)
            if cur is None or len(cur) < len(code):
                m[word] = code
    return m


def combine(char_code_map, s):
    arr = list(s)
    if len(arr) < 2:
        return None
    c = [None] * 5
    c[1] = char_code_map.get(arr[0])
    c[2] = char_code_map.get(arr[1])
    if not (c[1] and c[2]):
        return None
    if len(arr) >= 3:
        c[3] = char_code_map.get(arr[2])
        if not c[3]:
            return None
    if len(arr) >= 4:
        c[4] = char_code_map.get(arr[-1])
        if not c[4]:
            return None

    if len(arr) == 2:
        return c[1][:2] + c[2][:2]
    if len(arr) == 3:
        return c[1][:1] + c[2][:1] + c[3][:1] + c[3][:2]
    return c[1][:1] + c[2][:1] + c[3][:1] + c[4][:1]


# --------------------------------------------------------------------------- #
# 文本文件编码探测
# --------------------------------------------------------------------------- #

def read_text_file(path):
    with open(path, "rb") as f:
        raw = f.read()
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", "replace")
    if raw.startswith(b"\xff\xfe"):
        return raw[2:].decode("utf-16-le", "replace")
    if raw.startswith(b"\xfe\xff"):
        return raw[2:].decode("utf-16-be", "replace")
    for enc in ("utf-8", "gbk", "utf-16-le"):
        try:
            return raw.decode(enc)
        except (UnicodeDecodeError, ValueError):
            continue
    return raw.decode("utf-8", "replace")


# --------------------------------------------------------------------------- #
# 配置持久化
# --------------------------------------------------------------------------- #

def _config_dir():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "wubi_phrase")


def load_editor_text():
    p = os.path.join(_config_dir(), "editor.txt")
    try:
        with open(p, "r", encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def save_editor_text(text):
    try:
        os.makedirs(_config_dir(), exist_ok=True)
        with open(os.path.join(_config_dir(), "editor.txt"), "w", encoding="utf-8") as f:
            f.write(text)
    except OSError:
        pass


def _app_dir():
    """程序所在目录（打包为 exe 后取 exe 所在目录，而不是临时解压目录）。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def _location_file():
    return os.path.join(_app_dir(), "win-location.txt")


# --------------------------------------------------------------------------- #
# 格式说明文本（对应 dlg/dict/phraseHelp.aardio）
# --------------------------------------------------------------------------- #

HELP_TEXT = """每行表示一个短语配置，每行包含 3 个部分：按键 输出短语 候选词排列位置。
3 个部分使用空格或制表符分隔，使用小写字母串表示按键，输出文本可包含空白字符。
例如按 zzxx 键输出短语「测试短语」以及「测试短语2」：

    zzxx\t测试短语(可以包含空格、制表符等)\t1
    zzxx\t测试短语(可以使用%0D表示回车,%0A表示换行,%20表示空格,%09表示制表符)\t2

省略候选词排列位置则按添加短语的先后顺序自动设置。
我们也可以用等号、逗号作为分隔符，例如上面的例子，也可以写成下面这样：

    zzxx,1=测试短语(可以包含空格、制表符等)
    zzsj=2,%yyyy%年%MM%月%dd%日 %HH%:%mm%:%ss%
    zzsj=2,%yy%年%M%月%d%日 %H%:%m%:%s%
    /*上面百分号包含的是时间变量，注意：在系统设置页修改短语会导致时间变量失效*/

候选词排列位置可以省略(同时省略逗号)，可在等号后，也可放在等号前，
等号后立即换行支持多行文本。

输出短语也可以写为 $[短语数组] 这种格式，短语数组可以按候选位置一次性排列包含多个短语，
短语间使用空格分隔（不能使用制表符分隔），如果所有短语都是单个字符，可以省略分隔符。
请看下面的例子：

    zzxx=测试短语
    zzbd=$[．· …… … ～ ── ─ ‖ ∵ ∴ ☆ ★ ○ ● ◎ ◇ ◆ □ ■ △ ▲ ※ 〓]
    zzkh=$[「」『』〖〗《》〈〉〔〕【】≮≯≤≥]
    /*必须使用 WubiLex 才能使用这种写法（系统短语设置页面并不支持）。*/

注意1：码表不可使用系统短语词库已占用的编码，在码表编辑器右键菜单中点
「提取短语 -> 提取系统短语已占用编码」把冲突的词条提取到短语中可避免候选词排序出错。

注意2：在系统短语设置页修改短语会导致这里的时间变量变成固定时间。
"""


# --------------------------------------------------------------------------- #
# 页面1：码表查询/安装（LexQueryFrame）
# --------------------------------------------------------------------------- #

class LexQueryFrame(tk.Frame):
    def __init__(self, parent, root):
        super().__init__(parent, bg="#ffffff")
        self.root = root
        self.last_input = ""   # 上一次查询时输入框 A 的内容（小写，初始为空）
        self._busy = False
        self._build_ui()

        if os.name == "nt" and not is_admin():
            self.status.config(
                text="提示：当前不是管理员，安装到系统码表会失败（请以管理员身份运行程序）")

    def _build_ui(self):
        # 顶部：输入框 A（左）+ 按钮（右）
        top = tk.Frame(self, bg="#ffffff")
        top.pack(fill="x", padx=24, pady=(18, 6))

        self.entry_a = tk.Entry(top, font=("Microsoft YaHei", 12), width=20)
        self.entry_a.pack(side="left", fill="x", expand=True, ipady=5)
        self.entry_a.bind("<Return>", self.on_query_install)
        self.entry_a.focus_set()

        self.btn = tk.Button(top, text="查询|安装到系统码表", width=16,
                             command=self.on_query_install,
                             font=("Microsoft YaHei", 10, "bold"),
                             fg="#ffffff", bg="#42a875",
                             activebackground="#359166",
                             activeforeground="#ffffff", relief="flat")
        self.btn.pack(side="right", padx=(12, 0), ipady=5)
        self.btn.bind("<Return>", self.on_query_install)

        # 状态行
        self.status = tk.Label(self, text="", anchor="w", bg="#ffffff", fg="#3c3f41",
                               font=("Microsoft YaHei", 9))
        self.status.pack(fill="x", padx=24, pady=(0, 4))

        # 4 × (1 个前缀标签 + 9 个候选输入框)
        grid_frame = tk.Frame(self, bg="#ffffff")
        grid_frame.pack(anchor="center", padx=24, pady=(4, 0))

        self.prefix_labels = []
        self.grid_entries = []
        for r in range(4):
            lbl = tk.Label(grid_frame, text="", width=6, anchor="e", bg="#ffffff",
                           font=("Consolas", 11, "bold"), fg="#1a6f4f")
            lbl.grid(row=r, column=0, padx=(0, 10), sticky="e")
            self.prefix_labels.append(lbl)

            row_entries = []
            for c in range(9):
                num = tk.Label(grid_frame, text=str(c + 1), width=2, anchor="e",
                               bg="#ffffff", fg="#9aa0a6",
                               font=("Microsoft YaHei", 8))
                num.grid(row=r, column=1 + c * 2, padx=(6, 3), sticky="e")
                e = tk.Entry(grid_frame, width=5, justify="center",
                             font=("Microsoft YaHei", 10))
                e.grid(row=r, column=2 + c * 2, padx=(0, 4), pady=3, sticky="w")
                row_entries.append(e)
            self.grid_entries.append(row_entries)

    # ----- 主入口：查询 / 安装 -----
    def on_query_install(self, event=None):
        if self._busy:
            return "break"
        s = self.entry_a.get()
        if not re.fullmatch(r"[A-Za-z]{1,4}", s):
            messagebox.showerror(APP_TITLE, "请输入 1~4 个英文字符", parent=self)
            return "break"

        lower = s.lower()  # 大写只影响显示，实际查询/安装都用小写
        if lower == self.last_input:
            self._do_install(lower)
        else:
            self._do_query(lower)

        self.last_input = lower  # 在功能末尾保存输入框 A 的内容
        return "break"

    def _set_busy(self, busy, text=""):
        self._busy = busy
        self.btn.config(state="disabled" if busy else "normal")
        self.status.config(text=text)

    # ----- 查询 -----
    def _do_query(self, lower):
        for r in range(4):
            self.prefix_labels[r].config(text=lower[:r + 1] if r < len(lower) else "")
        for r in range(4):
            for c in range(9):
                self.grid_entries[r][c].delete(0, "end")

        self._set_busy(True, "正在读取系统码表…")

        def worker():
            entries = parse_lex_binary(get_system_lex_path())
            if entries is None:
                raise RuntimeError("系统码表不能为空")

            code_map = {}
            for code, word, weight in entries:
                code_map.setdefault(code, []).append((word, weight))

            result = []
            for r in range(len(lower)):
                prefix = lower[:r + 1]
                words = sorted(code_map.get(prefix, []), key=lambda x: x[1])
                result.append([w for w, _ in words[:9]])
            return result

        _run_async(self.root, worker, self._query_done)

    def _query_done(self, result, err):
        self._set_busy(False)
        if err:
            messagebox.showerror(APP_TITLE, err, parent=self)
            return
        for r, words in enumerate(result):
            for c in range(9):
                self.grid_entries[r][c].delete(0, "end")
                if c < len(words):
                    self.grid_entries[r][c].insert(0, words[c])
        self.status.config(text="已查询，可编辑后再点『查询|安装到系统码表』安装")

    # ----- 安装 -----
    def _do_install(self, lower):
        grid_words = {}
        for r in range(len(lower)):
            prefix = lower[:r + 1]
            words = []
            for c in range(9):
                val = self.grid_entries[r][c].get().strip()
                if val:
                    words.append(val)
            grid_words[prefix] = words

        self._set_busy(True, "正在安装到系统码表…")

        def worker():
            ret, err = install_lex_merge(grid_words)
            if not ret:
                raise RuntimeError(err or "安装到系统码表失败")
            # 同步写进系统短语，保证页1/页2 两边数据一致
            ret, err = sync_grid_to_phrase(grid_words)
            if not ret:
                raise RuntimeError(err or "同步系统短语失败")
            return True

        _run_async(self.root, worker, self._install_done)

    def _install_done(self, ret, err):
        self._set_busy(False)
        if not ret:
            messagebox.showerror(APP_TITLE, err or "安装到系统码表失败", parent=self)
        else:
            self.status.config(text="已安装到系统码表，并同步写入系统短语")


# --------------------------------------------------------------------------- #
# 页面2：短语（PhraseFrame，复用原 phrase.aardio 功能）
# --------------------------------------------------------------------------- #

class PhraseFrame(tk.Frame):
    def __init__(self, parent, root):
        super().__init__(parent, bg="#ffffff")
        self.root = root
        self.modified = False
        self._build_ui()

        saved = load_editor_text()
        initial = saved if saved is not None else DEFAULT_PHRASES
        self._set_text(initial)
        self.modified = False

    def _build_ui(self):
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        editor_frame = tk.Frame(self, bg="#ffffff")
        editor_frame.grid(row=0, column=0, sticky="nsew", padx=(13, 0), pady=(12, 0))
        editor_frame.grid_rowconfigure(0, weight=1)
        editor_frame.grid_columnconfigure(0, weight=1)

        self.text = tk.Text(editor_frame, wrap="none", undo=True,
                            font=("Microsoft YaHei", 11), relief="solid", bd=1)
        self.text.grid(row=0, column=0, sticky="nsew")

        vscroll = tk.Scrollbar(editor_frame, orient="vertical", command=self.text.yview)
        vscroll.grid(row=0, column=1, sticky="ns")
        hscroll = tk.Scrollbar(editor_frame, orient="horizontal", command=self.text.xview)
        hscroll.grid(row=1, column=0, sticky="ew")
        self.text.configure(yscrollcommand=vscroll.set, xscrollcommand=hscroll.set)

        bottom = tk.Frame(self, bg="#ffffff")
        bottom.grid(row=1, column=0, sticky="ew", padx=13, pady=(8, 12))
        bottom.grid_columnconfigure(0, weight=1)

        self.lbTip = tk.Label(
            bottom, text="可以直接拖拽文本格式短语文件（*.txt）到这里，或右键使用菜单",
            anchor="w", bg="#ffffff", fg="#3c3f41", font=("Microsoft YaHei", 9))
        self.lbTip.grid(row=0, column=0, sticky="w")

        self.btnHelp = tk.Button(bottom, text="格式说明", width=10,
                                 command=self.show_help, font=("Microsoft YaHei", 10))
        self.btnHelp.grid(row=0, column=1, padx=(6, 0))

        self.btnLoad = tk.Button(bottom, text="读取系统短语", width=12,
                                 command=self.load_system, font=("Microsoft YaHei", 10))
        self.btnLoad.grid(row=0, column=2, padx=(6, 0))

        self.btnSave = tk.Button(bottom, text="安装到系统短语", width=14,
                                 command=self.save_system,
                                 font=("Microsoft YaHei", 10, "bold"),
                                 fg="#ffffff", bg="#42a875",
                                 activebackground="#359166",
                                 activeforeground="#ffffff", relief="flat")
        self.btnSave.grid(row=0, column=3, padx=(6, 0))

        self.menu = tk.Menu(self, tearoff=0)
        self.menu.add_command(label="使用系统码表造词( 词语用空格或换行分开 )",
                              command=self.make_words)
        self.menu.add_separator()
        self.menu.add_command(label="保存短语文件", command=self.save_file)
        self.menu.add_command(label="加载短语文件", command=self.load_file)
        self.menu.add_separator()
        self.menu.add_command(label="恢复到范例", command=self.restore_default)
        self.text.bind("<Button-3>", self._show_menu)

        self.text.bind("<<Modified>>", self._on_modified)
        self.text.bind("<Tab>", self._on_tab)

        if HAS_DND:
            try:
                self.text.drop_target_register(DND_FILES)
                self.text.dnd_bind("<<Drop>>", self._on_drop)
            except Exception:
                pass

    def _get_text(self):
        return self.text.get("1.0", "end-1c")

    def _set_text(self, s):
        self.text.delete("1.0", "end")
        self.text.insert("1.0", s)
        self.text.edit_modified(False)
        self.modified = False

    def _on_modified(self, event):
        self.modified = True
        self.text.edit_modified(False)
        return None

    def _on_tab(self, event):
        self.text.insert(tk.INSERT, "\t")
        return "break"

    def _show_menu(self, event):
        has_sel = bool(self.text.tag_ranges("sel"))
        self.menu.entryconfigure(0, state="normal" if has_sel else "disabled")
        try:
            self.menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.menu.grab_release()

    def _on_drop(self, event):
        files = self.root.tk.splitlist(event.data)
        if files:
            self._load_phrase_from_file(files[0])

    def _tip(self, s=""):
        self.lbTip.config(text=s)

    def _set_busy(self, busy, text=""):
        if busy:
            self._tip(text)
            self.btnLoad.config(state="disabled")
            self.btnSave.config(state="disabled")
        else:
            self.btnLoad.config(state="normal")
            self.btnSave.config(state="normal")
            self._tip(text)

    def _confirm_discard(self):
        if not self.modified:
            return True
        return messagebox.askyesno(
            APP_TITLE, "编辑框内短语已修改且未保存，\n按确定继续操作（不保存修改内容）",
            parent=self)

    def load_system(self):
        self._tip("")
        if not is_1703_later():
            messagebox.showerror(APP_TITLE, "仅支持 Win10 1703 以上版本的五笔短语词库",
                                 parent=self)
            return
        if not get_wubi_udp_primary_path():
            messagebox.showerror(APP_TITLE, "系统短语词库为空", parent=self)
            return
        if not self._confirm_discard():
            return

        self._set_busy(True, "正在读取系统短语…")

        def worker():
            data, err = load_from_system()
            if data is None:
                raise RuntimeError(err or "读取系统短语失败")
            return data

        _run_async(self.root, worker, self._load_done)

    def _load_done(self, data, err):
        self._set_busy(False)
        if data is None:
            messagebox.showerror(APP_TITLE, err or "读取系统短语失败", parent=self)
        else:
            self._set_text(data)

    def save_system(self):
        save_editor_text(self._get_text())

        if not is_1703_later():
            messagebox.showerror(APP_TITLE, "仅支持 Win10 1703 以上版本的五笔短语词库",
                                 parent=self)
            return

        text = self._get_text()
        if not text.strip():
            self._set_text(DEFAULT_PHRASES)
            messagebox.showinfo(APP_TITLE, "短语内容不能为空", parent=self)
            return

        self._tip("")
        self._set_busy(True, "正在安装到系统短语…")

        def worker():
            ret, err = install_to_system(text)
            if not ret:
                raise RuntimeError(err or "安装短语遇到未知错误")
            # 同步写进系统码表，保证页1/页2 两边数据一致
            ret, err = sync_phrase_text_to_lex(text)
            if not ret:
                raise RuntimeError(err or "同步系统码表失败")
            return True

        _run_async(self.root, worker, self._save_done)

    def _save_done(self, ret, err):
        self._set_busy(False)
        if not ret:
            self._tip(err or "安装短语遇到未知错误")
        else:
            self._tip("更新成功（已同步码表），如果不能输入请按 WIN + 空格键切换一下输入法即可")

    def save_file(self):
        path = filedialog.asksaveasfilename(
            title="保存短语到文本文件", defaultextension=".phrase.txt",
            filetypes=[("短语文本", "*.phrase.txt"), ("文本文件", "*.txt"), ("所有文件", "*.*")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self._get_text())
            self.modified = False
            self.text.edit_modified(False)
        except OSError as e:
            messagebox.showerror(APP_TITLE, "保存失败：%s" % e, parent=self)

    def load_file(self):
        path = filedialog.askopenfilename(
            title="自文本文件加载短语",
            filetypes=[("短语文本", "*.phrase.txt *.txt"), ("所有文件", "*.*")])
        if path:
            self._load_phrase_from_file(path)

    def _load_phrase_from_file(self, path):
        if os.path.isdir(path):
            messagebox.showerror(APP_TITLE, "请指定文件而不是目录路径", parent=self)
            return
        if not self._confirm_discard():
            return
        self._tip("")

        def worker():
            try:
                with open(path, "rb") as f:
                    head = f.read(8)
            except OSError:
                raise RuntimeError("打开文件失败")

            if head == PHRASE_MAGIC:
                data, err = load(path)
                if data is None:
                    raise RuntimeError(err or "加载失败")
                return data
            try:
                return read_text_file(path)
            except OSError:
                raise RuntimeError("打开文件失败")

        _run_async(self.root, worker, self._file_load_done)

    def _file_load_done(self, data, err):
        if err:
            messagebox.showerror(APP_TITLE, err, parent=self)
        else:
            self._set_text(data)

    def restore_default(self):
        if not self._confirm_discard():
            return
        self._set_text(DEFAULT_PHRASES)

    def show_help(self):
        win = tk.Toplevel(self)
        win.title("短语格式说明")
        win.geometry("820x640")
        win.transient(self)
        win.configure(bg="#ffffff")

        txt = tk.Text(win, wrap="word", font=("Microsoft YaHei", 10),
                      relief="flat", padx=16, pady=12, bg="#ffffff")
        txt.pack(fill="both", expand=True)
        txt.insert("1.0", HELP_TEXT)
        txt.config(state="disabled")

    def make_words(self):
        rng = self.text.tag_ranges("sel")
        if not rng:
            return
        sel = self.text.get(rng[0], rng[1])
        if not sel.strip():
            return

        self._set_busy(True, "正在造词")

        def worker():
            records = parse_lex_binary(get_system_lex_path())
            if records is None:
                raise RuntimeError("系统码表不能为空")

            char_map = build_char_code_map(records)
            words = re.findall(r"\S+", sel)
            results = []
            for w in words:
                code = combine(char_map, w)
                if code:
                    results.append(code + "\t" + w)

            return ("\r\n".join(results), rng)

        _run_async(self.root, worker, self._make_words_done)

    def _make_words_done(self, payload, err):
        self._set_busy(False)
        if err:
            messagebox.showerror(APP_TITLE, err, parent=self)
            return
        result, rng = payload
        if rng:
            self.text.delete(rng[0], rng[1])
            self.text.insert(rng[0], result)
            self.text.edit_modified(False)
            self.modified = False

    def on_close(self):
        save_editor_text(self._get_text())


# --------------------------------------------------------------------------- #
# 页面3：组合短语（文本框 + 组合插入 / 替换 / 删除）
# --------------------------------------------------------------------------- #

class ComboPhraseFrame(tk.Frame):
    def __init__(self, parent, root):
        super().__init__(parent, bg="#ffffff")
        self.root = root
        self._busy = False
        self._build_ui()

    def _build_ui(self):
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        tip = tk.Label(
            self,
            text="把 .txt 文件拖到下面的文本框（每行：编码<Tab>候选词<Tab>候选词位置）",
            anchor="w", bg="#ffffff", fg="#3c3f41", font=("Microsoft YaHei", 9))
        tip.grid(row=0, column=0, sticky="w", padx=16, pady=(12, 6))

        editor = tk.Frame(self, bg="#ffffff")
        editor.grid(row=1, column=0, sticky="nsew", padx=16)
        editor.grid_rowconfigure(0, weight=1)
        editor.grid_columnconfigure(0, weight=1)

        self.text = tk.Text(editor, wrap="none", undo=True,
                            font=("Microsoft YaHei", 11), relief="solid", bd=1)
        self.text.grid(row=0, column=0, sticky="nsew")
        vscroll = tk.Scrollbar(editor, orient="vertical", command=self.text.yview)
        vscroll.grid(row=0, column=1, sticky="ns")
        hscroll = tk.Scrollbar(editor, orient="horizontal", command=self.text.xview)
        hscroll.grid(row=1, column=0, sticky="ew")
        self.text.configure(yscrollcommand=vscroll.set, xscrollcommand=hscroll.set)
        self.text.bind("<Tab>", self._on_tab)

        bottom = tk.Frame(self, bg="#ffffff")
        bottom.grid(row=2, column=0, sticky="ew", padx=16, pady=(8, 12))
        bottom.grid_columnconfigure(0, weight=1)

        self.status = tk.Label(bottom, text="", anchor="w", bg="#ffffff",
                               fg="#3c3f41", font=("Microsoft YaHei", 9))
        self.status.grid(row=0, column=0, sticky="w")

        self.btnFile = tk.Button(bottom, text="选择文件", width=10,
                                 command=self.choose_file,
                                 font=("Microsoft YaHei", 10))
        self.btnFile.grid(row=0, column=1, padx=(6, 0))

        self.btnInsert = tk.Button(bottom, text="组合插入", width=10,
                                   command=lambda: self.apply("insert"),
                                   font=("Microsoft YaHei", 10, "bold"),
                                   fg="#ffffff", bg="#42a875",
                                   activebackground="#359166",
                                   activeforeground="#ffffff", relief="flat")
        self.btnInsert.grid(row=0, column=2, padx=(6, 0))

        self.btnReplace = tk.Button(bottom, text="替换", width=8,
                                    command=lambda: self.apply("replace"),
                                    font=("Microsoft YaHei", 10))
        self.btnReplace.grid(row=0, column=3, padx=(6, 0))

        self.btnDelete = tk.Button(bottom, text="删除", width=8,
                                   command=lambda: self.apply("delete"),
                                   font=("Microsoft YaHei", 10))
        self.btnDelete.grid(row=0, column=4, padx=(6, 0))

        if HAS_DND:
            try:
                self.text.drop_target_register(DND_FILES)
                self.text.dnd_bind("<<Drop>>", self._on_drop)
            except Exception:
                pass

    def _on_tab(self, event):
        self.text.insert(tk.INSERT, "\t")
        return "break"

    def _get_text(self):
        return self.text.get("1.0", "end-1c")

    def _on_drop(self, event):
        files = self.root.tk.splitlist(event.data)
        if files:
            self.load_text_file(files[0])

    def choose_file(self):
        path = filedialog.askopenfilename(
            title="选择组合短语文本文件",
            filetypes=[("文本文件", "*.txt"), ("所有文件", "*.*")])
        if path:
            self.load_text_file(path)

    def load_text_file(self, path):
        try:
            content = read_text_file(path)
        except OSError as e:
            messagebox.showerror(APP_TITLE, "打开文件失败：%s" % e, parent=self)
            return
        self.text.delete("1.0", "end")
        self.text.insert("1.0", content)
        self.status.config(text="已载入：%s" % os.path.basename(path))

    def _set_busy(self, busy, text=""):
        self._busy = busy
        state = "disabled" if busy else "normal"
        for b in (self.btnFile, self.btnInsert, self.btnReplace, self.btnDelete):
            b.config(state=state)
        if text:
            self.status.config(text=text)

    def apply(self, operation):
        if self._busy:
            return
        text = self._get_text()
        if not text.strip():
            messagebox.showinfo(
                APP_TITLE, "文本框为空：请先拖入 .txt 文件或粘贴内容", parent=self)
            return
        self._set_busy(True, "正在处理…")

        def worker():
            ok, msg = apply_combo_operation(operation, text)
            if not ok:
                raise RuntimeError(msg)
            return msg

        _run_async(self.root, worker, self._apply_done)

    def _apply_done(self, msg, err):
        self._set_busy(False)
        if err:
            messagebox.showerror(APP_TITLE, err, parent=self)
        else:
            self.status.config(text=msg)


# --------------------------------------------------------------------------- #
# 主窗口（3 个标签页 + 窗口位置记忆）
# --------------------------------------------------------------------------- #

class MainApp:
    def __init__(self):
        root_class = TkinterDnD.Tk if HAS_DND else tk.Tk
        self.root = root_class()
        self.root.title(APP_TITLE)
        self.root.configure(bg="#ffffff")

        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True)

        self.lex_frame = LexQueryFrame(self.notebook, self.root)
        self.phrase_frame = PhraseFrame(self.notebook, self.root)
        self.combo_frame = ComboPhraseFrame(self.notebook, self.root)

        self.notebook.add(self.lex_frame, text="码表")
        self.notebook.add(self.phrase_frame, text="短语")
        self.notebook.add(self.combo_frame, text="组合短语")

        self._apply_initial_geometry()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ----- 窗口位置记忆 -----
    def _load_location(self):
        try:
            with open(_location_file(), "r", encoding="utf-8") as f:
                parts = f.read().strip().split(",")
            if len(parts) == 4:
                return tuple(int(p) for p in parts)
        except (OSError, ValueError):
            pass
        return None

    def _save_location(self):
        try:
            x = self.root.winfo_x()
            y = self.root.winfo_y()
            w = self.root.winfo_width()
            h = self.root.winfo_height()
            with open(_location_file(), "w", encoding="utf-8") as f:
                f.write("%d,%d,%d,%d" % (x, y, w, h))
        except OSError:
            pass

    def _apply_initial_geometry(self):
        loc = self._load_location()
        if loc:
            x, y, w, h = loc
            self.root.geometry("%dx%d+%d+%d" % (w, h, x, y))
            return

        # 首次启动：窗口底部 = 最下层输入框底部 + 20
        # （用页面1的自然高度 + 标签栏高度 + 底部留白 估算）
        self.root.update_idletasks()
        width = max(self.lex_frame.winfo_reqwidth(), 720)
        height = max(self.lex_frame.winfo_reqheight() + 55, 300)
        self.root.geometry("%dx%d" % (width, height))

    def _on_close(self):
        self._save_location()
        self.phrase_frame.on_close()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


# --------------------------------------------------------------------------- #
# 自测
# --------------------------------------------------------------------------- #

def selftest():
    import tempfile

    # 短语二进制往返
    phrase_array = parse_phrase_text(DEFAULT_PHRASES)
    assert phrase_array, "默认短语解析为空"
    content = _build_phrase_binary(phrase_array)
    tmp = os.path.join(tempfile.gettempdir(), "wubi_phrase_selftest.lex")
    with open(tmp, "wb") as f:
        f.write(content)
    text, err = load(tmp)
    os.remove(tmp)
    assert err is None, err
    round_array = parse_phrase_text(text)
    assert len(phrase_array) == len(round_array), "短语往返条目数不一致"
    assert content == _build_phrase_binary(round_array), "短语二进制往返不一致"
    print("[selftest] 短语：%d 条，二进制<->文本 往返一致" % len(phrase_array))

    # 码表二进制往返
    entries = [("a", "工", 1), ("g", "一", 1), ("g", "工", 2),
               ("gh", "下", 1), ("ghjk", "露", 1), ("zzxx", "测", 1)]
    lex_bin = build_lex_binary(entries)
    parsed = _parse_lex_binary_data(lex_bin)
    assert parsed is not None, "码表解析失败"
    assert sorted(entries) == sorted(parsed), "码表往返不一致"
    assert lex_bin == build_lex_binary(parsed), "码表二进制往返不一致"
    print("[selftest] 码表：%d 条，二进制往返一致" % len(entries))

    print("[selftest] OK")
    return True


def is_admin():
    """当前进程是否以管理员（已提权）权限运行。"""
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def elevate_self():
    """以管理员身份重新启动本程序（UAC 提权）。

    成功发起提权启动返回 True（之后当前进程应直接退出）。
    用户取消 UAC 或提权失败返回 False。
    """
    try:
        if getattr(sys, "frozen", False):
            exe = os.path.abspath(sys.executable)
            params = subprocess.list2cmdline(sys.argv[1:])
        else:
            exe = sys.executable
            params = subprocess.list2cmdline(
                [os.path.abspath(__file__)] + sys.argv[1:])
        rc = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", exe, params, _app_dir(), 1)
        return rc > 32
    except Exception:
        return False


def main():
    if "--selftest" in sys.argv:
        selftest()
        return
    # 系统码表（C:\Windows\InputMethod\CHS\ChsWubiNew.lex）属于 TrustedInstaller，
    # 只有管理员能写；原版 wubi-lex 在 main.aardio 顶部用 //RUNAS// 要求管理员权限。
    # 这里启动时自动请求 UAC 提权（用户取消时仍可按非管理员继续，只是页1安装会失败）。
    if os.name == "nt" and not is_admin():
        if elevate_self():
            return
    MainApp().run()


if __name__ == "__main__":
    main()
