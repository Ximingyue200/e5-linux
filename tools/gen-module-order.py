#!/usr/bin/env python3
"""生成 /etc/module-order：保留原顺序里仍存在的模块，再补上厂商模块。

用法: gen-module-order.py <模块目录> <原顺序文件> <输出文件>
"""
import os
import sys

if len(sys.argv) < 4:
    print(__doc__)
    sys.exit(2)

moddir, old_file, out_file = sys.argv[1], sys.argv[2], sys.argv[3]

mods = set(m for m in os.listdir(moddir) if m.endswith(".ko"))
try:
    with open(old_file) as f:
        old = [l.strip() for l in f if l.strip()]
except FileNotFoundError:
    old = []

keep = [m for m in old if m in mods]
missing = [m for m in old if m not in mods]

# 厂商模块：init 里早期必须加载的
PREFIX = (
    "sipc", "sipa", "sprd_", "wcn", "sc2355", "ump9620", "sc27xx",
    "bq256", "sprdbt", "mu300", "sprd_modem", "sprd_pmic", "sprd_dvfs",
)
extra = sorted(m for m in mods if m not in keep and m.startswith(PREFIX))

order = keep + [m for m in extra if m not in keep]
with open(out_file, "w") as f:
    f.write("\n".join(order) + "\n")

print("模块总数        : %d" % len(mods))
print("原顺序          : %d 项" % len(old))
print("保留            : %d" % len(keep))
print("原顺序里缺失    : %d %s" % (len(missing), missing[:10]))
print("新补厂商模块    : %d" % len(extra))
print("新 module-order : %d 项" % len(order))
print("前 25           : %s" % order[:25])
