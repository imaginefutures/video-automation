#!/bin/bash
# Video Cut 맥 앱을 만들어 ~/Applications 에 넣는다. 다시 돌리면 새로 만들어 덮는다.
# 앱은 이 저장소의 위치를 기억해 두고 켤 때 그 홈 서버를 띄운다.
# 옛 바탕화면 아이콘("홈 서버 켜기"·"홈 서버 끄기")이 남아 있으면 지운다.
#
# 사용: bash mac-app/install.sh
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
DEST="${VIDEO_CUT_APP_DIR:-$HOME/Applications}"  # 시험할 때 바꾼다
NAME="Video Cut"

[ "$(uname)" = "Darwin" ] || { echo "맥에서만 만들 수 있어요"; exit 1; }
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
command -v npm >/dev/null || { echo "npm이 없어요 - https://nodejs.org 에서 Node.js를 먼저 설치해 주세요"; exit 1; }

cd "$HERE"
echo "준비 중(처음에는 몇 분 걸려요)..."
npm install --no-audit --no-fund --loglevel=error
rm -rf release
npx electron-builder --mac dir --config.extraMetadata.videoCutRepo="$REPO" >/dev/null

APP="$(ls -d release/mac*/"$NAME.app" | head -1)"
[ -d "$APP" ] || { echo "앱을 만들지 못했어요"; exit 1; }

# 켜져 있는 앱은 서버를 끄지 않게 창만 닫는다(새 앱이 같은 서버를 이어서 쓴다)
pkill -f "$DEST/$NAME.app/Contents/MacOS/" 2>/dev/null || true
mkdir -p "$DEST"
rm -rf "$DEST/$NAME.app"
cp -R "$APP" "$DEST/"
rm -rf release

# 옛 바탕화면 아이콘과 그 길잡이
rm -rf "$HOME/Desktop/홈 서버 켜기.app" "$HOME/Desktop/홈 서버 끄기.app" "$HOME/Library/Application Support/video-cut"

echo "만들었어요: $DEST/$NAME.app"
