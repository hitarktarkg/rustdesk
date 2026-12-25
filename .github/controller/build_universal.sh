#!/bin/bash
# 把 Intel 和 ARM 两个仅控制端包合成一个通用包。
# 两边的 Flutter 引擎版本不同，资源不能共用，所以内层原样保留两个包，外层只加一个启动程序。
# 用法: ./build_universal.sh <Intel 的 RustDesk.app> <ARM 的 RustDesk.app> <输出目录>
set -euo pipefail

[ $# -eq 3 ] || { echo "用法: $0 <Intel 的 .app> <ARM 的 .app> <输出目录>"; exit 2; }
here="$(cd "$(dirname "$0")" && pwd)"
intel="${1%/}"; arm="${2%/}"; mkdir -p "$3"; out="$(cd "$3" && pwd)"
app="$out/RustDesk-client.app"
# 不覆盖已有成品，避免误删
[ ! -e "$app" ] || { echo "已存在: ${app}，请先移走"; exit 1; }

plist() { /usr/libexec/PlistBuddy -c "$2" "$1"; }
cdhash() { codesign -dv --verbose=4 "$1" 2>&1 | sed -n 's/^CDHash=//p'; }

lipo "$intel/Contents/MacOS/RustDesk" -verify_arch x86_64 || { echo "第一个包不是 Intel 版"; exit 1; }
lipo "$arm/Contents/MacOS/RustDesk" -verify_arch arm64 || { echo "第二个包不是 ARM 版"; exit 1; }
v_intel="$(plist "$intel/Contents/Info.plist" 'Print :CFBundleShortVersionString')"
v_arm="$(plist "$arm/Contents/Info.plist" 'Print :CFBundleShortVersionString')"
[ "$v_intel" = "$v_arm" ] || { echo "两个包版本不同: $v_intel / $v_arm"; exit 1; }
min_intel="$(plist "$intel/Contents/Info.plist" 'Print :LSMinimumSystemVersion')"
min_arm="$(plist "$arm/Contents/Info.plist" 'Print :LSMinimumSystemVersion')"

# 内层：原样复制，不重新签名
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources" "$app/Contents/Helpers/x86_64" "$app/Contents/Helpers/arm64"
ditto "$intel" "$app/Contents/Helpers/x86_64/RustDesk-client.app"
ditto "$arm" "$app/Contents/Helpers/arm64/RustDesk-client.app"

# 外层：启动程序、图标、说明
tmp="$(mktemp -d)"
clang -Wall -Wextra -O2 -arch x86_64 -mmacosx-version-min="$min_intel" "$here/launcher.c" -o "$tmp/x86_64"
clang -Wall -Wextra -O2 -arch arm64 -mmacosx-version-min="$min_arm" "$here/launcher.c" -o "$tmp/arm64"
lipo -create "$tmp/x86_64" "$tmp/arm64" -output "$app/Contents/MacOS/RustDesk-client"
cp "$arm/Contents/Resources/AppIcon.icns" "$app/Contents/Resources/"
info="$app/Contents/Info.plist"
cp "$arm/Contents/Info.plist" "$info"
plist "$info" 'Set :CFBundleExecutable RustDesk-client'
plist "$info" 'Set :CFBundleName RustDesk-client'
# 外层用单独的标识，避免系统把它和官方版混淆；rustdesk:// 链接也继续由原来的程序处理
plist "$info" 'Set :CFBundleIdentifier com.carriez.rustdesk.client-launcher'
plist "$info" 'Delete :CFBundleURLTypes'
plist "$info" 'Delete :NSMainNibFile'
plist "$info" 'Delete :LSMinimumSystemVersion'
plist "$info" 'Add :LSMinimumSystemVersionByArchitecture dict'
plist "$info" "Add :LSMinimumSystemVersionByArchitecture:x86_64 string $min_intel"
plist "$info" "Add :LSMinimumSystemVersionByArchitecture:arm64 string $min_arm"
codesign --force --sign - "$app"

# 检查
codesign --verify --deep --strict "$app"
[ "$(cdhash "$intel")" = "$(cdhash "$app/Contents/Helpers/x86_64/RustDesk-client.app")" ] || { echo "Intel 内层签名变了"; exit 1; }
[ "$(cdhash "$arm")" = "$(cdhash "$app/Contents/Helpers/arm64/RustDesk-client.app")" ] || { echo "ARM 内层签名变了"; exit 1; }
lipo "$app/Contents/MacOS/RustDesk-client" -verify_arch x86_64 arm64

ditto -c -k --keepParent "$app" "$out/RustDesk-client-$v_arm-universal.zip"
echo "完成: 版本 ${v_arm}，Intel 最低 macOS ${min_intel}，ARM 最低 macOS $min_arm"
du -sh "$app" "$out/RustDesk-client-$v_arm-universal.zip"
