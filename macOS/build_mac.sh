#!/bin/bash
# macOS 版本打包脚本（需在 Mac 上运行，安装指南及随包第三方材料适用于 Apple 芯片）
#
# 使用方法：
#   chmod +x build_mac.sh && ./build_mac.sh
#
# 产物：
#   dist/盯帧·素材总览报告工具.app           本地可运行版（约 90-100 MB，内置 ffmpeg/ffprobe + 全部依赖）
#   dist/盯帧·素材总览报告工具-V1.0.7.dmg           拖入 Applications 安装。当前脚本未对最终 DMG 签名和公证。
#   dist/盯帧·素材总览报告工具-V1.0.7-macOS.zip     备选包（应用和使用说明）
#
# 签名双模式（自动检测）——解决"首次运行被提示不安全"问题：
#
#   模式 A  Developer ID + 公证 （应用签名和公证，首次打开仍可能需要确认）
#           触发条件：钥匙串里有 "Developer ID Application" 证书，
#                     或设置了 SIGN_IDENTITY 环境变量
#           流程：由内到外签名（先把 bundle 内 100+ 个嵌套 Mach-O 逐个签掉，
#                 再签外层 bundle；不再用 Apple 不推荐的 --deep 一把梭）
#                 + Hardened Runtime + 安全时间戳 + entitlements
#                 （macos_entitlements.plist：Python/tkinter 应用必需三件套）
#                 + zip → notarytool submit --wait → stapler staple → spctl 验证
#           公证凭据（二选一）：
#             a) 一次性存钥匙串（推荐，密码不落明文）：
#                xcrun notarytool store-credentials "dit-notarize" \
#                  --apple-id 你的邮箱 --team-id 你的TeamID \
#                  --password 应用专用密码
#                （应用专用密码：appleid.apple.com → 登录与安全 → 应用专用密码）
#             b) 仅在本机设置签名配置，切勿提交任何凭据
#           前提：$99/年 Apple Developer Program 会员 + Developer ID Application 证书
#           （证书：developer.apple.com → Certificates → Developer ID Application，
#             用"钥匙串访问 → 证书助理 → 从证书颁发机构请求证书"生成 CSR 后安装）
#
#   模式 B  ad-hoc 签名（免费，钥匙串无 Developer ID 证书时默认）
#           仅供内部测试，不包含解除系统隔离的脚本。
# 环境变量开关：
#   FORCE_ADHOC=1        有 Developer ID 证书也强制走模式 B
#   SKIP_NOTARIZE=1      模式 A 只签名不公证（测试签名流程用）
#   SIGN_IDENTITY="..."  手动指定签名身份（优先于钥匙串自动检测）
#   NOTARY_PROFILE="..." 钥匙串里的公证凭据名（默认 dit-notarize）

set -e

SCRIPT_DIR="$( cd "$( dirname "$0" )" && pwd )"
cd "$SCRIPT_DIR"

# 在独立副本中打包，保留已有构建。
if [[ -e build || -e dist || -L build || -L dist ]] || compgen -G "*.spec" >/dev/null; then
    echo "请在没有 build、dist、spec 文件的独立工作副本中构建。" >&2
    exit 1
fi


PYTHON=python3
[[ -x ".venv/bin/python" ]] && PYTHON=".venv/bin/python"
APP_NAME=$("$PYTHON" -B -c 'from main import APP_NAME;print(APP_NAME)')
APP_VERSION=$("$PYTHON" -B -c 'from main import APP_VERSION;print(APP_VERSION)')
BUNDLE_ID=$("$PYTHON" -B -c 'from main import APP_BUNDLE_ID;print(APP_BUNDLE_ID)')
APP="dist/${APP_NAME}.app"
DIST_ZIP="dist/${APP_NAME}-V${APP_VERSION}-macOS.zip"
DIST_DMG="dist/${APP_NAME}-V${APP_VERSION}.dmg"
ENTITLEMENTS_FILE="macos_entitlements.plist"

echo "========================================="
echo " ${APP_NAME} V${APP_VERSION} - macOS 打包脚本"
echo "========================================="

# ---- 签名模式检测 ----
SIGN_IDENTITY="${SIGN_IDENTITY:-}"
if [ "${FORCE_ADHOC:-0}" = "1" ]; then
  SIGN_IDENTITY=""
elif [ -z "$SIGN_IDENTITY" ]; then
  SIGN_IDENTITY="$(security find-identity -v -p codesigning 2>/dev/null \
    | grep "Developer ID Application" | head -1 | sed -E 's/.*"(.+)".*/\1/')"
fi
if [ -n "$SIGN_IDENTITY" ]; then
  SIGN_MODE="developer-id"
else
  SIGN_MODE="adhoc"
fi
echo " 签名模式: ${SIGN_MODE}${SIGN_IDENTITY:+ → ${SIGN_IDENTITY}}"
echo ""

# ---- 检查 Python ----
if ! command -v python3 &> /dev/null; then
    echo "错误: 未找到 python3，请先安装 Python 3.10+"
    exit 1
fi
PYTHON="python3"
# 优先使用虚拟环境（如果存在）
if [ -f ".venv/bin/python" ]; then
    PYTHON=".venv/bin/python"
    echo "使用虚拟环境: .venv"
fi

# ---- 检查 Homebrew ----
if ! command -v brew &> /dev/null; then
    echo ""
    echo "错误: 未找到 Homebrew (brew)"
    echo "请先安装: /bin/bash -c \"\$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)\""
    exit 1
fi

# ---- 安装/检查依赖 ----
echo ""
echo "▶  检查系统依赖 (ffmpeg, dylibbundler)..."
brew list ffmpeg &>/dev/null || brew install ffmpeg
brew list dylibbundler &>/dev/null || brew install dylibbundler
echo "  ✅ 系统依赖就绪"

echo ""
echo "▶  安装 Python 依赖..."
# 由项目环境管理 pip 版本，打包时保持不变。
"$PYTHON" -m pip install -q -r requirements.txt
echo "  ✅ Python 依赖就绪"

# ---- 收集 ffmpeg + dylib ----
echo ""
echo "▶  收集 ffmpeg/ffprobe 及依赖 dylib..."
FFMPEG_BUNDLE="$(mktemp -d)/ffmpeg_bundle"
mkdir -p "$FFMPEG_BUNDLE/bin" "$FFMPEG_BUNDLE/lib"

cp "$(which ffmpeg)" "$FFMPEG_BUNDLE/bin/"
cp "$(which ffprobe)" "$FFMPEG_BUNDLE/bin/"

dylibbundler -od -b \
  -x "$FFMPEG_BUNDLE/bin/ffmpeg" \
  -x "$FFMPEG_BUNDLE/bin/ffprobe" \
  -d "$FFMPEG_BUNDLE/lib/" \
  -p "@executable_path/../lib/" \
  >/dev/null

chmod +x "$FFMPEG_BUNDLE/bin/ffmpeg" "$FFMPEG_BUNDLE/bin/ffprobe"
echo "  ✅ ffmpeg bundle 就绪 ($(du -sh "$FFMPEG_BUNDLE" | cut -f1))"

# ---- PyInstaller 打包 ----
"$PYTHON" -B dmg_design/generate_assets.py --icons-only
echo ""
echo "▶  PyInstaller 打包 (onedir + windowed)..."

"$PYTHON" -m PyInstaller --noconfirm --onedir --windowed \
  --name "$APP_NAME" \
  --osx-bundle-identifier "$BUNDLE_ID" \
  --icon dmg_design/app_icon.icns \
  --hidden-import=tkinterdnd2 \
  --add-data "dmg_design/app_icon_512.png:dmg_design" --add-data "third_party:third_party" --collect-all tkinterdnd2 \
  --collect-all reportlab \
  --collect-all pillow \
  --collect-all pymediainfo \
  --exclude-module=matplotlib \
  --exclude-module=numpy \
  --exclude-module=scipy \
  --exclude-module=tkinter.test \
  --exclude-module=unittest \
  --exclude-module=pytest \
  main.py

# tkinterdnd2 自带其他平台的动态库。只保留当前 Python 对应的目录。
DND_TARGET=$("$PYTHON" -B - <<'PYDND'
import platform, tkinter
folder = {"arm64": "osx-arm64", "x86_64": "osx-x64"}[platform.machine()]
print(folder + ("-tcl9" if tkinter.TclVersion >= 9 else ""))
PYDND
)
for part in Frameworks Resources; do
  DND_ROOT="$APP/Contents/$part/tkinterdnd2/tkdnd"
  if [[ ! -d "$DND_ROOT/$DND_TARGET" ]]; then
    echo "缺少拖放组件 $DND_TARGET" >&2
    exit 1
  fi
  mkdir -p "build/other-tkdnd/$part"
  for item in "$DND_ROOT"/*; do
    if [[ "${item##*/}" != "$DND_TARGET" ]]; then
      mv "$item" "build/other-tkdnd/$part/"
    fi
  done
done

PLIST="$APP/Contents/Info.plist"
plutil -replace CFBundleShortVersionString -string "$APP_VERSION" "$PLIST"
plutil -replace CFBundleVersion -string "$APP_VERSION" "$PLIST"
echo "  ✅ PyInstaller 打包完成"

# ---- 把 ffmpeg bundle 拷进 .app ----
echo ""
echo "▶  集成 ffmpeg 到 .app bundle..."
# 放在 MacOS/bin/ 和 MacOS/lib/（get_binary_path 用 sys.executable 的目录定位）
# 注意：_MEIPASS 在 onedir+.app 模式下指向 Frameworks/，不是 MacOS/，所以不能用 _MEIPASS
APP_MACOS="dist/${APP_NAME}.app/Contents/MacOS"
mkdir -p "$APP_MACOS/bin" "$APP_MACOS/lib"
cp "$FFMPEG_BUNDLE"/bin/ffmpeg "$APP_MACOS/bin/"
cp "$FFMPEG_BUNDLE"/bin/ffprobe "$APP_MACOS/bin/"
cp "$FFMPEG_BUNDLE"/lib/*.dylib "$APP_MACOS/lib/"
chmod +x "$APP_MACOS/bin/ffmpeg" "$APP_MACOS/bin/ffprobe"
echo "  ✅ ffmpeg 已集成（MacOS/bin/ + MacOS/lib/）"

# ============================================================
#  签名（由内到外）
#  bundle 内有 100+ 个嵌套 Mach-O（Python dylib、PIL/媒体库、Tcl/Tk、
#  ffmpeg/ffprobe 及其依赖）。Apple 不推荐 codesign --deep（嵌套层容易
#  漏签/entitlements 落不到主程序），正确做法：
#    1) 先把 Contents 下所有 Mach-O 逐个签名（内层）
#    2) 最后签外层 bundle（ seals 资源 + 给主程序上 entitlements）
# ============================================================
sign_macho_inside_out() {
  # 参数: <bundle路径> <签名身份> [附加codesign参数...]
  local bundle="$1" identity="$2"
  shift 2
  local extra=("$@")
  local f n=0 failed=0

  while IFS= read -r -d '' f; do
    file -b "$f" 2>/dev/null | grep -q "Mach-O" || continue
    if codesign --force --sign "$identity" ${extra[@]+"${extra[@]}"} "$f" >/dev/null 2>&1; then
      n=$((n+1))
    else
      failed=$((failed+1))
      echo "    ⚠️  签名失败: $f"
    fi
  done < <(find "$bundle/Contents" -type f -print0)

  echo "  内层已签 $n 个 Mach-O（失败 ${failed}）"
  if [ "$failed" -ne 0 ]; then
    return 1
  fi
  codesign --force --sign "$identity" ${extra[@]+"${extra[@]}"} "$bundle"
}

NOTARIZED=0

echo ""
if [ "$SIGN_MODE" = "developer-id" ]; then
  # ---- 模式 A：Developer ID + Hardened Runtime (+ 公证) ----
  echo "▶  Developer ID 由内到外签名（Hardened Runtime）..."
  if [ ! -f "$ENTITLEMENTS_FILE" ]; then
    echo "错误: 未找到 $ENTITLEMENTS_FILE（应在项目根目录）"
    exit 1
  fi
  # 内层只加安全时间戳；entitlements 只落在主程序/外层
  sign_macho_inside_out "$APP" "$SIGN_IDENTITY" --timestamp
  codesign --force --sign "$SIGN_IDENTITY" --timestamp --options runtime \
    --entitlements "$ENTITLEMENTS_FILE" "$APP"
  echo "  ✅ Developer ID 签名完成"

  case "$SIGN_IDENTITY" in
    *"Developer ID"*) CAN_NOTARIZE=1 ;;
    *) CAN_NOTARIZE=0 ;;
  esac

  if [ "$CAN_NOTARIZE" != "1" ]; then
    echo "  ⚠️  当前身份不是 Developer ID 证书，无法公证（别人机器上仍会拦）: $SIGN_IDENTITY"
  elif [ "${SKIP_NOTARIZE:-0}" = "1" ]; then
    echo "  （SKIP_NOTARIZE=1，跳过公证）"
  else
    NOTARY_PROFILE="${NOTARY_PROFILE:-dit-notarize}"
    NOTARY_ARGS=()
    # 途径 b：sign_config.sh 明文配置
    if [ -f "sign_config.sh" ]; then
      # shellcheck disable=SC1091
      source sign_config.sh
      if [ -n "${APPLE_ID:-}" ] && [ -n "${TEAM_ID:-}" ] && [ -n "${APP_SPECIFIC_PASSWORD:-}" ]; then
        NOTARY_ARGS=(--apple-id "$APPLE_ID" --team-id "$TEAM_ID" --password "$APP_SPECIFIC_PASSWORD")
      fi
    fi
    # 途径 a：钥匙串存储的凭据
    if [ "${#NOTARY_ARGS[@]}" -eq 0 ]; then
      if security find-generic-password -l "$NOTARY_PROFILE" >/dev/null 2>&1; then
        NOTARY_ARGS=(--keychain-profile "$NOTARY_PROFILE")
      fi
    fi

    if [ "${#NOTARY_ARGS[@]}" -eq 0 ]; then
      echo ""
      echo "  ⚠️  未找到公证凭据 → 跳过公证（已签名，但发到别的机器仍会被拦）。"
      echo "     一次性配置（推荐，密码不落明文）:"
      echo "       xcrun notarytool store-credentials \"$NOTARY_PROFILE\" \\"
      echo "         --apple-id 你的邮箱 --team-id 你的TeamID --password 应用专用密码"
    else
      echo ""
      echo "▶  公证中: zip → notarytool submit --wait → stapler staple ..."
      NOTARY_ZIP="$(mktemp -d)/notarize_upload.zip"
      ditto -c -k --keepParent "$APP" "$NOTARY_ZIP"
      xcrun notarytool submit "$NOTARY_ZIP" ${NOTARY_ARGS[@]+"${NOTARY_ARGS[@]}"} --wait
      rm -rf "$(dirname "$NOTARY_ZIP")"
      xcrun stapler staple "$APP"
      xcrun stapler validate "$APP"
      NOTARIZED=1
      echo "  ✅ 公证 + 票据钉入完成"
    fi
  fi
else
  # ---- 模式 B：ad-hoc（免费默认） ----
  echo "▶  ad-hoc 由内到外重签名..."
  sign_macho_inside_out "$APP" -
  echo "  ✅ 签名完成（ad-hoc）"
fi

# ---- 最终验证 ----
echo ""
echo "▶  验证签名..."
codesign --verify --strict "$APP" && echo "  ✅ codesign --strict 通过"
echo "  Gatekeeper 评估: $(spctl -a -vvv "$APP" 2>&1 | tail -1)"

# ============================================================
#  发行包只包含应用和使用说明，保留框架内符号链接。
# ============================================================
rm -f "$DIST_ZIP"
STAGE="$(mktemp -d)"
{
  echo "$APP_NAME V$APP_VERSION"
  echo "适用于 Apple 芯片的 Mac。解压后将应用复制到「应用程序」文件夹。"
  if [[ "$NOTARIZED" != 1 ]]; then
    echo "此版本尚未通过 Apple 公证。系统可能阻止启动，请联系发布者获取公证版本。"
  fi
} > "$STAGE/使用说明.txt"
( cd "$SCRIPT_DIR/dist" && zip -X -q -ry "$SCRIPT_DIR/$DIST_ZIP" "$APP_NAME.app" )
( cd "$STAGE" && zip -X -q "$SCRIPT_DIR/$DIST_ZIP" "使用说明.txt" )
rm -rf "$STAGE"
echo "  ✅ 发行包: $DIST_ZIP"

# ---- DMG 磁盘映像（推荐分发方式）----
# DMG 提供拖放安装界面。即便应用已获公证，最终 DMG 仍应独立签名、提交公证并附票。
echo ""
echo "▶  生成 DMG 磁盘映像（Finder 排版美化：背景图/图标位置/窗口尺寸/卷图标）..."
"$SCRIPT_DIR/dmg_design/build_dmg.sh" "$APP" "$DIST_DMG" "$SCRIPT_DIR/dmg_design/preview_dmg.png"

# 清理临时文件
# 保留构建记录。
rm -rf "$FFMPEG_BUNDLE"

# ---- 汇总 ----
echo ""
echo "========================================="
echo " 🎉 打包成功！"
echo "========================================="
echo ""
echo "  产物:     $APP"
echo "  安装映像: $DIST_DMG"
echo "  备选发行包: $DIST_ZIP"
echo "  大小:   $(du -sh "$APP" | cut -f1)"
echo "  架构:   $(file "$APP/Contents/MacOS/$APP_NAME" | grep -o 'arm64\|x86_64' | head -1)"
echo "  签名:   $SIGN_MODE$([ "$NOTARIZED" = "1" ] && echo " + 已公证")"
echo ""
if [ "$NOTARIZED" = "1" ]; then
  echo "  已完成应用公证。最终 DMG 尚未签名或公证，请在发布前完成。"
else
  echo "  应用未公证，不能保证在其他 Mac 上通过 Gatekeeper。"
fi
echo "  安装：双击 DMG，将应用拖入 Applications，复制完成后推出映像。"
echo "========================================="
