#!/bin/bash
# Build mainline 7.3.1 for changxing60 (小牛) using its own 6.18 config as the base.
#
# Inside the mu300-mainline-build container: /work = upstream dir, /src = source volume
#   bash /work/build-changxing.sh
#
# Differences from upstream build.sh:
#   - config base = configs/changxing60-6.18.config (the device's /proc/config.gz)
#   - make olddefconfig handles options renamed/removed in 7.3
#   - forces mainline UFS + LZ4 initrd
#   - optional PSTORE_BLK=1: mirror the kernel log into /dev/sda51 (blackbox)
set -eo pipefail

KV=${KV:-7.3.1}
OUT=/work/${OUTDIR:-out-cx}
CFG=/work/configs/changxing60-6.18.config
major=${KV%%.*}

# ---- 1. source ----
if [ ! -d /src/linux-$KV ]; then
    base=https://cdn.kernel.org/pub/linux/kernel/v${major}.x
    dl=/src/.dl-$KV
    rm -rf "$dl" && mkdir -p "$dl"
    echo ">> download $base/linux-$KV.tar.xz"
    curl -fsSL -o "$dl/linux-$KV.tar.xz" "$base/linux-$KV.tar.xz"
    tar -xJf "$dl/linux-$KV.tar.xz" -C "$dl"
    mv "$dl/linux-$KV" /src/linux-$KV
    rm -rf "$dl"
fi
cd /src/linux-$KV

# ---- 2. port patches (idempotent) ----
echo ">> port/install.py"
python3 /work/port/install.py .
for p in /work/patches/*.patch /work/patches/"$(echo "$KV" | cut -d. -f1,2)"/*.patch; do
    [ -e "$p" ] || continue
    s=$(sha256sum < "$p" | cut -d' ' -f1)
    grep -qx "$s" .mu300-patches 2>/dev/null && continue
    if patch -p1 -N -s --dry-run < "$p" >/dev/null 2>&1; then
        patch -p1 -N -s < "$p"
        echo "   applied $(basename "$p")"
    elif patch -p1 -R -s -f --dry-run < "$p" >/dev/null 2>&1; then
        :
    else
        echo "   SKIP (does not apply) $(basename "$p")" >&2
    fi
    echo "$s" >> .mu300-patches
done

# ---- 3. config: changxing60 baseline ----
O=/src/out-cx-$KV
mkdir -p "$O"
echo ">> config base: $CFG"
cp "$CFG" "$O/.config"

./scripts/config --file "$O/.config" \
    --set-str LOCALVERSION "-changxing60-7.3" \
    --disable LOCALVERSION_AUTO \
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
    --enable SERIAL_SPRD \
    --disable SPRD_DMA

if [ "${PSTORE_BLK:-0}" = 1 ]; then
    echo ">> pstore_blk -> /dev/sda51 (blackbox)"
    ./scripts/config --file "$O/.config" \
        --enable PSTORE \
        --enable PSTORE_BLK \
        --enable PSTORE_CONSOLE \
        --enable PSTORE_PMSG \
        --set-str PSTORE_BLK_BLKDEV "/dev/sda51" \
        --set-val PSTORE_BLK_KMSG_SIZE 4096 \
        --set-val PSTORE_BLK_PMSG_SIZE 1024 \
        --set-val PSTORE_BLK_CONSOLE_SIZE 4096
fi

make O="$O" ARCH=arm64 olddefconfig >/dev/null

# append boot params to the built-in cmdline (CONFIG_CMDLINE_FORCE overrides the loader)
if [ "${PSTORE_BLK:-0}" = 1 ]; then
    cur=$(sed -n 's/^CONFIG_CMDLINE="\(.*\)"$/\1/p' "$O/.config")
    ./scripts/config --file "$O/.config" --set-str CMDLINE \
        "$cur pstore_blk.blkdev=/dev/sda51 pstore.backend=pstore_blk"
    echo ">> CMDLINE = $cur pstore_blk.blkdev=/dev/sda51 pstore.backend=pstore_blk"
    make O="$O" ARCH=arm64 olddefconfig >/dev/null
fi

echo ">> key options:"
for k in CONFIG_LOCALVERSION CONFIG_SCSI_UFS_SPRD CONFIG_RD_LZ4 CONFIG_CMDLINE_FORCE \
         CONFIG_ARM64_4K_PAGES CONFIG_EXT4_FS CONFIG_DEVTMPFS_MOUNT CONFIG_PSTORE_BLK; do
    grep -E "^$k=" "$O/.config" || echo "   (unset) $k"
done
grep -E '^CONFIG_CMDLINE=' "$O/.config" | cut -c1-160

# ---- 4. build ----
echo ">> build Image"
make O="$O" ARCH=arm64 -j"$(nproc)" Image > "$O/build.log" 2>&1 || {
    grep -n -E ": (fatal )?error: |undefined reference|No such file|\*\*\*" -A3 "$O/build.log" | head -60
    tail -20 "$O/build.log"
    exit 1
}

mkdir -p "$OUT"
cp "$O/arch/arm64/boot/Image" "$OUT/"
cp "$O/modules.builtin" "$O/modules.builtin.modinfo" "$OUT/" 2>/dev/null || true
echo "$KV-changxing60-7.3" > "$OUT/kernel.release"

echo ">> build modules"
make O="$O" ARCH=arm64 -j"$(nproc)" modules >> "$O/build.log" 2>&1 || {
    tail -30 "$O/build.log"
    exit 1
}
rm -rf "$O/mod-install"
make O="$O" ARCH=arm64 INSTALL_MOD_PATH="$O/mod-install" INSTALL_MOD_STRIP=1 DEPMOD=true \
     modules_install >> "$O/build.log" 2>&1 || true

mkdir -p "$OUT/modules"
find "$O/mod-install/lib/modules" -name '*.ko' -exec cp {} "$OUT/modules/" \; 2>/dev/null || true
echo ">> modules: $(ls "$OUT/modules"/*.ko 2>/dev/null | wc -l)"

echo ">> done"
ls -la "$OUT" | head -20
