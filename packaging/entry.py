"""PyInstaller 入口：包内使用相对导入，所以需要这个顶层脚本来启动。"""

import sys

from counselor_toolbox.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
