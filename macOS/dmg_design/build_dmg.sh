#!/bin/bash
# 只打包现有 .app，不改动应用签名。需要 Finder 和屏幕录制权限（验收截图）。
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
cd "$ROOT"
PYTHON=python3
[[ -x "$ROOT/.venv/bin/python" ]] && PYTHON="$ROOT/.venv/bin/python"
VOL=$("$PYTHON" -B -c 'from main import APP_NAME;print(APP_NAME)')
VERSION=$("$PYTHON" -B -c 'from main import APP_VERSION;print(APP_VERSION)')
APP="${1:-dist/$VOL.app}"
OUT="${2:-dist/$VOL-V$VERSION.dmg}"
SHOT="${3:-dmg_design/preview_dmg.png}"
GUIDE="欢迎使用盯帧.pdf"
[[ -s "$HERE/$GUIDE" ]] || { echo "缺少安装指南 $HERE/$GUIDE" >&2; exit 1; }
MNT="/Volumes/$VOL"
if [[ -e "$MNT" ]]; then echo "请先推出 ${MNT} 再打包，避免改到同名卷。" >&2; exit 1; fi
codesign --verify --deep --strict "$APP"
cmp "$HERE/B2/DingZhen.icns" "$APP/Contents/Resources/app_icon.icns"
cmp "$HERE/B2/DingZhen-B2-512.png" "$APP/Contents/Resources/dmg_design/app_icon_512.png"
[[ "$(plutil -extract CFBundleShortVersionString raw "$APP/Contents/Info.plist")" == "$VERSION" ]] || { echo "应用版本与源码不一致" >&2; exit 1; }
[[ "$(plutil -extract CFBundleName raw "$APP/Contents/Info.plist")" == "$VOL" ]] || { echo "应用名称与源码不一致" >&2; exit 1; }
"$PYTHON" -B "$HERE/generate_assets.py" --background-only
mkdir -p "$(dirname "$OUT")" "$(dirname "$SHOT")"
TMP="$(mktemp -d)"
MOUNTED=0
cleanup(){
  if [[ "$MOUNTED" == 1 ]]; then hdiutil detach "$MNT" >/dev/null || return; fi
  rm -rf "$TMP"
}
trap cleanup EXIT
mount_image(){
  hdiutil attach -noautoopen -mountpoint "$MNT" "$1" >/dev/null
  MOUNTED=1
}
unmount_image(){
  hdiutil detach "$MNT" >/dev/null
  MOUNTED=0
}

mkdir -p "$TMP/stage/.assets"
ditto "$APP" "$TMP/stage/$VOL.app"
cp -X "$HERE/$GUIDE" "$TMP/stage/$GUIDE"
swift "$HERE/guide_icon.swift" "$TMP/stage/$GUIDE" "$HERE/app_icon_512.png"
ln -s /Applications "$TMP/stage/Applications"
cp "$HERE/.bg.tiff" "$TMP/stage/.assets/bg.tiff"
cp "$HERE/app_icon.icns" "$TMP/stage/.VolumeIcon.icns"
hdiutil create -volname "$VOL" -srcfolder "$TMP/stage" -format UDRW "$TMP/work.dmg" >/dev/null
mount_image "$TMP/work.dmg"
SetFile -a C "$MNT"
chflags hidden "$MNT/.assets"
# 700×476 pt 内容区，标题栏另占 28 pt。只操作当前映像的 Finder 窗口。
osascript <<OSA
set volRef to POSIX file "$MNT" as alias
set bgFile to POSIX file "$MNT/.assets/bg.tiff"
tell application "Finder"
    open volRef
    delay 1
    set win to container window of disk "$VOL"
    set current view of win to icon view
    set toolbar visible of win to false
    set statusbar visible of win to false
    set bounds of win to {340, 125, 1040, 629}
    tell icon view options of win to set arrangement to not arranged
    tell icon view options of win to set icon size to 104
    tell icon view options of win to set shows icon preview to false
    tell icon view options of win to set text size to 13
    tell icon view options of win to set background picture to bgFile
    set position of item "$VOL.app" of win to {180, 186}
    set position of item "Applications" of win to {520, 186}
    set position of item "$GUIDE" of win to {180, 350}
    delay 0.8
    close win
end tell
OSA
for i in {1..15}; do [[ -s "$MNT/.DS_Store" ]] && break; sleep 0.4; done
test -s "$MNT/.DS_Store"
unmount_image
hdiutil convert "$TMP/work.dmg" -format UDZO -imagekey zlib-level=9 -o "$TMP/release.dmg" >/dev/null
swift "$HERE/set_dmg_icon.swift" "$HERE/app_icon.icns" "$TMP/release.dmg"
hdiutil verify "$TMP/release.dmg" >/dev/null
mount_image "$TMP/release.dmg"
codesign --verify --deep --strict "$MNT/$VOL.app"
cmp "$HERE/$GUIDE" "$MNT/$GUIDE"
cmp "$HERE/.bg.tiff" "$MNT/.assets/bg.tiff"
cmp "$HERE/app_icon.icns" "$MNT/.VolumeIcon.icns"
test "$(readlink "$MNT/Applications")" = "/Applications"
id=$(osascript <<OSA
tell application "Finder"
    open (POSIX file "$MNT" as alias)
    activate
    delay 1.5
    set win to container window of disk "$VOL"
    return id of win
end tell
OSA
)
screencapture -x -o -l"$id" "$TMP/preview.png"
unmount_image
mv -f "$TMP/release.dmg" "$OUT"
mv -f "$TMP/preview.png" "$SHOT"
echo "已验证 ${OUT}，实机截图 ${SHOT}"
