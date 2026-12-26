"""生成随机演示数据到 examples/ 目录（全部虚构，可放心提交到仓库）。

用法：python scripts/generate_sample_data.py [输出目录] [--seed 2024]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from counselor_toolbox.sample_data import write_examples  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="生成随机演示数据")
    parser.add_argument("out_dir", nargs="?", default=str(ROOT / "examples"))
    parser.add_argument("--seed", type=int, default=2024)
    args = parser.parse_args()
    result = write_examples(Path(args.out_dir), seed=args.seed)
    print(f"已生成 {result['students']} 名虚构学生，共 {len(result['files'])} 个文件 → {args.out_dir}")


if __name__ == "__main__":
    main()
