"""把共用头文件 (isotp.h / uds_dict.h / phase_inputs.h) 内联进每个 p*.cpp.

背景: TSMaster 编译时把 .cpp 复制到 Build/<name>/, clang 找不到 CSrc/ 下的头.
与其折腾 include path, 不如把头内容直接展开到 .cpp, 模拟 #include 的效果.

工作方式 (幂等):

    #include "isotp.h"

第一次运行后变成:

    // INLINE BEGIN isotp.h
    <isotp.h 全文>
    // INLINE END isotp.h

再次运行: 找到 BEGIN/END 标记块, 用最新的头文件内容替换块内容.

真源 = MiniProgram/CSrc/{isotp.h, uds_dict.h, phase_inputs.h}.
改了任意一个头文件后, 运行本脚本一次, 12 个 .cpp 自动同步.
"""
import re
import sys
from pathlib import Path

CSRC_DIR = Path(__file__).resolve().parent / "MiniProgram" / "CSrc"
HEADERS_TO_INLINE = ["isotp.h", "uds_dict.h", "phase_inputs.h"]


def load_header(name):
    p = CSRC_DIR / name
    if not p.exists():
        return None
    return p.read_text(encoding="utf-8")


def inline_one(cpp_text, header_name, header_content):
    """处理一个头: 已有 INLINE 块 -> 刷新; 只有 #include -> 包成块."""
    begin = f"// INLINE BEGIN {header_name}"
    end = f"// INLINE END {header_name}"
    new_block = f"{begin}\n{header_content.rstrip()}\n{end}"

    # Case 1: 已存在 INLINE 块, 替换块内容
    pat_block = re.compile(
        re.escape(begin) + r".*?" + re.escape(end),
        re.DOTALL,
    )
    if pat_block.search(cpp_text):
        return pat_block.sub(lambda m: new_block, cpp_text)

    # Case 2: 还是裸 #include "xxx.h", 用 INLINE 块替换该行
    pat_inc = re.compile(
        r'^[ \t]*#include[ \t]+"' + re.escape(header_name) + r'"[ \t]*\r?\n?',
        re.MULTILINE,
    )
    if pat_inc.search(cpp_text):
        return pat_inc.sub(new_block + "\n", cpp_text, count=1)

    # Case 3: .cpp 里压根没引用这个头, 不动
    return cpp_text


def process_cpp(cpp_path, header_contents):
    text = cpp_path.read_text(encoding="utf-8")
    before = text
    for name, content in header_contents.items():
        if content is None:
            continue
        text = inline_one(text, name, content)
    if text != before:
        cpp_path.write_text(text, encoding="utf-8")
        return True
    return False


def main():
    print(f"[inline_common] CSrc dir = {CSRC_DIR}")

    if not CSRC_DIR.exists():
        print(f"[ERROR] CSrc dir not found")
        return 1

    header_contents = {}
    for name in HEADERS_TO_INLINE:
        content = load_header(name)
        if content is None:
            print(f"  [skip ] {name} not in CSrc/")
        else:
            print(f"  [load ] {name} ({len(content)} bytes)")
        header_contents[name] = content

    cpp_files = sorted(CSRC_DIR.glob("p*.cpp"))
    print(f"\n[inline_common] processing {len(cpp_files)} .cpp file(s):")
    n_changed = 0
    for cpp in cpp_files:
        changed = process_cpp(cpp, header_contents)
        if changed:
            n_changed += 1
        print(f"  [{'updated' if changed else 'no-op  '}] {cpp.name}")

    print(f"\n[inline_common] done. {n_changed}/{len(cpp_files)} file(s) updated.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
