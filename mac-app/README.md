# mac-app

video-cut 홈 화면의 맥 앱 껍데기(Electron). 켜면 저장소의 홈 서버(`scripts/home_server.py`, 포트 8764)를 띄우고 그 화면을 창에 연다. 화면과 일은 모두 파이썬 쪽이 하고, Electron은 창 · 메뉴 · 서버 켜고 끄기만 맡는다.

```sh
bash mac-app/install.sh   # 빌드해서 ~/Applications/Video Cut.app 에 넣는다(다시 돌리면 덮는다)
cd mac-app && npm install && npm start   # 개발 중: 이 저장소의 서버로 바로 띄운다
VIDEO_CUT_APP_PORT=8790 npm start        # 시험: 쓰는 앱과 겹치지 않는 포트 · 저장 폴더로 띄운다
```

## 동작

- 서버가 이미 떠 있으면(터미널에서 켠 것 등) 새로 띄우지 않고 그대로 쓴다.
- 검토 · 분할 화면(127.0.0.1의 다른 포트)도 같은 창에서 연다. 바깥 주소는 기본 브라우저로 연다.
- 창을 닫아도 앱과 서버는 남는다. Dock 아이콘을 누르면 홈 화면이 다시 열린다. 창 크기와 위치는 기억한다.
- 브라우저가 해 주던 것을 채운다: 오른쪽 클릭 메뉴, 뒤로(⌘[) · 앞으로(⌘]), 새로운 윈도우(⌘N). 앱에는 `prompt()`가 없으니 화면은 쓰지 않는다(입력은 화면 안 모달).
- 서버가 없어 화면을 못 열면 서버를 다시 띄우고 연다. 서버가 갑자기 꺼지면 뒤에서 한 번 다시 띄우고, 1분 안에 또 꺼지면 알린다.
- ⌘Q는 `/api/shutdown`으로 서버를 끄고 닫는다. 영상 처리 중이라 서버가 거절하면 "앱만 닫기"(처리는 계속)를 묻는다.
- 저장소 위치는 `install.sh`가 앱의 package.json(`videoCutRepo`)에 적는다. 그 폴더가 없어지면 `~/.claude/plugins/cache/*/video-cut/*`에서 가장 최근 것을 쓴다.
- 기록: `~/Library/Logs/Video Cut/`(`app.log`, `server.log`). 메뉴의 "로그 폴더 열기".
- 서명하지 않는다. 이 맥에서 만들어 이 맥에서 쓰는 앱이다.

아이콘은 `build/icon.png`(1024×1024, 몸통 824×824, SF Symbol `scissors`, `#2b8bff`→`#0058c0`).
