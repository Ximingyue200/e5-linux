#!/bin/bash
# 用「小牛自己的 6.18 配置」当基线编 7.3.1
#
# 在 mu300-mainline-build 容器里跑：/work = upstream 目录，/src = 源码卷
#   bash /work/build-changxing.sh
#
# 与 build.sh 的区别：
#   - 不用 mu300-mainline.config（那是 MU300 的板级配置）
#   - 用 configs/changxing60-6.18.config（小牛 /proc/config.gz 原样）
#   - make olddefconfig 自动处理 7.3 里改名/删除的选项
#   - 强制补齐 mainline 版 UFS 与 LZ4 ramdisk
set -eo pipefail

KV=${KV:-7.3.1}
OUT=/work/${OUTDIR:-out-cx}
CFG=/work/configs/changxing60-6.18.config

major=${KV%%.*}

# --- 1. 取源码（与 build.sh 相同来源，跳过签名校验以省时间）---
if [ ! -d /src/linux-$KV ]; then
    base=https://cdn.kernel.org/pub/linux/kernel/v${major}.x
    dl=/src/.dl-$KV
    rm -rf "$dl" && mkdir -p "$dl"
    echo ">> 下载 $base/linux-$KV.tar.xz"
    curl -fsSL -o "$dl/linux-$KV.tar.xz" "$base/linux-$KV.tar.xz"
    tar -xJf "$dl/linux-$KV.tar.xz" -C "$dl"
    mv "$dl/linux-$KV" /src/linux-$KV
    rm -rf "$dl"
fi
cd /src/linux-$KV

# --- 2. 应用 MU300 移植补丁（幂等）+ 版本专用补丁 ---
echo ">> port/install.py"
python3 /work/port/install.py .
for p in /work/patches/*.patch /work/patches/"$(echo "$KV" | cut -d. -f1,2)"/*.patch; do
    [ -e "$p" ] || continue
    s=$(sha256sum < "$p" | cut -d' ' -f1)
    grep -qx "$s" .mu300-patches 2>/dev/null && continue
    if patch -p1 -N -s --dry-run < "$p" >/dev/null 2>&1; then
        patch -p1 -N -s < "$p"
        echo "   applied $(basename $p)"
    elif patch -p1 -R -s -f --dry-run < "$p" >/dev/null 2>&1; then
        :
    else
        echo "   SKIP (does not apply) $(basename $p)" >&2
    fi
    echo "$s" >> .mu300-patches
done

# --- 3. 用小牛的配置 ---
O=/src/out-cx-$KV
mkdir -p $O
echo ">> 以小牛配置为基线"
cp "$CFG" $O/.config
./scripts/config --file $O/.config \
    --set-str LOCALVERSION "-changxing60-7.3" \
    --enable SCSI_UFSHCD \
    --enable SCSI_UFSHCD_PLATFORM \
    --enable SCSI_UFS_SPRD \
    --enable RD_LZ4 \
    --enable RD_GZIP \
    --enable BLK_DEV_INITRD \
    --enable DEVTMPFS \
    --enable DEVTMPFS_MOUNT \
    --enable EXT4_FS \
    --enable SERIAL_8250 \
    --enable SERIAL_8250_DW \
    --enable SERIAL_SPRD \
    --disable LOCALVERSION_AUTO
make O=$O ARCH=arm64 olddefconfig >/dev/null

echo ">> 最终关键选项："
for k in CONFIG_LOCALVERSION CONFIG_SCSI_UFS_SPRD CONFIG_RD_LZ4 CONFIG_CMDLINE_FORCE \
         CONFIG_ARM64_4K_PAGES CONFIG_EXT4_FS CONFIG_DEVTMPFS_MOUNT CONFIG_DRM; do
    grep -E "^$k=" $O/.config || echo "  (未设置) $k"
done

# --- 4. 编译 ---
echo ">> 编译 Image"
make O=$O ARCH=arm64 -j"$(nproc)" Image > $O/build.log 2>&1 || {
    grep -n -E ": (fatal )?error: |undefined reference|No such file|\*\*\*" -A3 $O/build.log | head -60
    tail -20 $O/build.log
    exit 1
}

mkdir -p $OUT
cp $O/arch/arm64/boot/Image $OUT/
cp $O/modules.builtin $O/modules.builtin.modinfo $OUT/ 2>/dev/null || true
[ -f $O/arch/arm64/boot/dts/sprd/ums9620-changxing60.dtb ] && \
    cp $O/arch/arm64/boot/dts/sprd/ums9620-changxing60.dtb $OUT/ 2>/dev/null || true
echo "$KV-changxing60-7.3" > $OUT/kernel.release

echo ">> 编译模块"
make O=$O ARCH=arm64 -j"$(nproc)" modules >> $O/build.log 2>&1 || {
    tail -30 $O/build.log
    exit 1
}
rm -rf "$O/mod-install"
make O=$O ARCH=arm64 INSTALL_MOD_PATH="$O/mod-install" INSTALL_MOD_STRIP=1 DEPMOD=true \
     modules_install >> $O/build.log 2>&1 || true

mkdir -p $OUT/modules
find "$O/mod-install/lib/modules" -name '*.ko' -exec cp {} $OUT/modules/ \; 2>/dev/null || true
echo ">> 模块数: $(ls $OUT/modules/*.ko 2>/dev/null | wc -l)"

echo ">> 完成"
ls -la $OUT | head -20
