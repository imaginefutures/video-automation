// Video Cut 맥 앱. 켜면 홈 서버(scripts/home_server.py)를 띄우고 그 화면을 창에 연다. ⌘Q로 끄면 서버도 끈다.
// Electron은 창 · 메뉴 · 서버 켜고 끄기만 맡는다. 화면과 일은 모두 저장소의 파이썬 코드가 한다.
const { app, BrowserWindow, Menu, dialog, shell } = require('electron');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const http = require('node:http');
const os = require('node:os');
const path = require('node:path');

const PORT = 8764; // 검토 화면의 "홈으로"가 이 포트를 본다(home_server.py 기본값)
const HOME = `http://127.0.0.1:${PORT}/`;
const READY_TIMEOUT_MS = 120_000; // 처음 켤 때는 uv가 파이썬 패키지를 받느라 오래 걸린다
const EXTRA_PATH = [path.join(os.homedir(), '.local/bin'), '/opt/homebrew/bin', '/usr/local/bin', path.join(os.homedir(), '.cargo/bin')];

let win = null;
let child = null; // 이 앱이 띄운 서버. 이미 떠 있던 서버를 쓰면 null
let quitting = false; // 서버를 끄고 앱을 닫는 중
let closed = false; // 서버까지 정리가 끝나 정말 끝내도 된다

function log(...parts) {
  try {
    const file = path.join(app.getPath('logs'), 'app.log');
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.appendFileSync(file, `${new Date().toISOString()} ${parts.map((p) => (p instanceof Error ? p.stack : String(p))).join(' ')}\n`);
  } catch {
    // 기록을 못 남겨도 앱은 계속한다
  }
}

if (!app.requestSingleInstanceLock()) app.quit();

// 저장소 위치: 개발 중에는 이 폴더의 부모, 설치한 앱은 install.sh가 package.json에 적어 둔 경로.
// 그 경로가 없어졌으면(플러그인 업데이트로 버전 폴더가 바뀐 경우) 플러그인 설치 폴더에서 가장 최근 것을 찾는다
function findRepo() {
  const ok = (dir) => dir && fs.existsSync(path.join(dir, 'scripts', 'home_server.py'));
  if (!app.isPackaged) return path.join(__dirname, '..');
  const recorded = require('./package.json').videoCutRepo;
  if (ok(recorded)) return recorded;
  const cache = path.join(os.homedir(), '.claude', 'plugins', 'cache');
  const found = [];
  for (const market of safeList(cache)) {
    for (const ver of safeList(path.join(cache, market, 'video-cut'))) {
      const dir = path.join(cache, market, 'video-cut', ver);
      if (ok(dir)) found.push({ dir, t: fs.statSync(dir).mtimeMs });
    }
  }
  found.sort((a, b) => b.t - a.t);
  return found[0]?.dir ?? null;
}

function safeList(dir) {
  try {
    return fs.readdirSync(dir);
  } catch {
    return [];
  }
}

function findUv() {
  return EXTRA_PATH.map((d) => path.join(d, 'uv')).find((p) => fs.existsSync(p)) ?? null;
}

// 홈 서버에 요청 하나. 서버가 켜지는 중에 끊긴 연결에서 내장 fetch(undici)가 내부 오류를 내서 http를 쓴다
function request(method, urlPath, timeout) {
  return new Promise((resolve) => {
    const req = http.request(`${HOME}${urlPath}`, { method, timeout, headers: { 'Content-Type': 'application/json' } }, (res) => {
      let body = '';
      res.setEncoding('utf8');
      res.on('data', (c) => (body += c));
      res.on('end', () => resolve({ status: res.statusCode, body }));
      res.on('error', () => resolve(null));
    });
    req.on('timeout', () => req.destroy());
    req.on('error', () => resolve(null));
    req.end(method === 'POST' ? '{}' : undefined);
  });
}

async function serverUp() {
  return (await request('GET', '', 1500))?.status === 200;
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// 서버가 이미 떠 있으면(터미널에서 켰거나 앞서 "앱만 닫기"로 남겨 둔 것) 그대로 쓴다. 없으면 띄우고 응답할 때까지 기다린다
async function startServer() {
  if (await serverUp()) return;
  const repo = findRepo();
  if (!repo) throw new Error("video-cut 설치 위치를 찾지 못했어요. Claude Code에서 'video-cut 앱 만들어줘'를 다시 실행해 주세요.");
  const uv = findUv();
  if (!uv) throw new Error('uv가 없어요. 터미널에서 curl -LsSf https://astral.sh/uv/install.sh | sh 를 먼저 실행해 주세요.');
  const logFile = path.join(app.getPath('logs'), 'server.log');
  fs.mkdirSync(path.dirname(logFile), { recursive: true });
  const out = fs.openSync(logFile, 'a');
  log('start server', repo);
  child = spawn(uv, ['run', '--directory', repo, 'python', 'scripts/home_server.py', '--port', String(PORT), '--no-open'], {
    cwd: repo,
    stdio: ['ignore', out, out],
    env: { ...process.env, PATH: [...EXTRA_PATH, process.env.PATH ?? '/usr/bin:/bin'].join(':') },
  });
  fs.closeSync(out);
  const deadline = Date.now() + READY_TIMEOUT_MS;
  while (Date.now() < deadline) {
    if (child.exitCode !== null) throw new Error(`홈 서버가 바로 꺼졌어요. 기록: ${logFile}`);
    if (await serverUp()) {
      watchChild(logFile);
      return;
    }
    await sleep(300);
  }
  throw new Error(`홈 서버가 제때 켜지지 않았어요. 기록: ${logFile}`);
}

// 끄지 않았는데 서버가 사라지면 알린다("다시 켜기"는 같은 프로세스에서 새 코드로 바뀌어 여기 오지 않는다)
function watchChild(logFile) {
  child.on('exit', async (code) => {
    child = null;
    if (quitting) return;
    log('server exit', code);
    const { response } = await dialog.showMessageBox({
      type: 'warning',
      message: '홈 서버가 꺼졌어요',
      detail: `기록: ${logFile}`,
      buttons: ['다시 켜기', '종료'],
      defaultId: 0,
    });
    if (response === 1) return app.quit();
    await boot();
  });
}

const isLocal = (url) => {
  try {
    const u = new URL(url);
    return u.protocol === 'http:' && (u.hostname === '127.0.0.1' || u.hostname === 'localhost');
  } catch {
    return false;
  }
};

const LOADING = `data:text/html;charset=utf-8,${encodeURIComponent(
  '<html><body style="margin:0;height:100vh;display:flex;align-items:center;justify-content:center;font:14px -apple-system,sans-serif;color:#666;background:#fafafa">홈 서버를 켜는 중…</body></html>',
)}`;

function openWindow() {
  if (win) {
    win.show();
    win.focus();
    return win;
  }
  win = new BrowserWindow({
    width: 1400,
    height: 900,
    minWidth: 900,
    minHeight: 600,
    title: 'Video Cut',
    webPreferences: { contextIsolation: true, nodeIntegration: false, sandbox: true },
  });
  // 홈 화면과 검토 · 분할 화면은 모두 이 맥의 서버(포트만 다름)라 창 안에서 연다. 바깥 주소는 브라우저로 넘긴다
  win.webContents.setWindowOpenHandler(({ url }) => {
    if (isLocal(url)) return { action: 'allow' };
    if (/^https?:\/\//.test(url)) void shell.openExternal(url);
    return { action: 'deny' };
  });
  win.webContents.on('will-navigate', (event, url) => {
    if (isLocal(url)) return;
    event.preventDefault();
    if (/^https?:\/\//.test(url)) void shell.openExternal(url);
  });
  win.on('closed', () => {
    win = null;
  });
  void win.loadURL(LOADING);
  return win;
}

async function boot() {
  const w = openWindow();
  try {
    await startServer();
  } catch (err) {
    log('boot', err);
    dialog.showErrorBox('홈 서버를 켜지 못했어요', String(err?.message ?? err));
    child?.kill();
    closed = true;
    app.quit();
    return;
  }
  if (!w.isDestroyed()) void w.loadURL(HOME);
}

// ⌘Q: 서버를 끄고 닫는다. 영상 처리 중이면 서버가 거절하므로 물어본다
async function shutdown() {
  const r = await request('POST', 'api/shutdown', 5000);
  if (!r) return true; // 서버가 이미 없다
  let res = null;
  try {
    res = JSON.parse(r.body);
  } catch {
    // 아래에서 "끄지 못했어요"로 묻는다
  }
  if (!res?.ok) {
    const { response } = await dialog.showMessageBox(win ?? undefined, {
      type: 'question',
      message: res?.error || '홈 서버를 끄지 못했어요',
      detail: '앱만 닫으면 처리는 뒤에서 계속돼요. 다시 열면 이어서 볼 수 있어요.',
      buttons: ['취소', '앱만 닫기'],
      defaultId: 0,
      cancelId: 0,
    });
    return response === 1;
  }
  for (let i = 0; i < 40 && (await serverUp()); i++) await sleep(250);
  return true;
}

app.on('before-quit', (event) => {
  if (closed) return;
  event.preventDefault();
  if (quitting) return;
  quitting = true;
  void shutdown().then((go) => {
    quitting = go;
    if (!go) return;
    log('quit');
    closed = true;
    app.quit();
  });
});

// 창을 닫아도 앱과 서버는 남는다(맥의 보통 앱처럼). Dock 아이콘을 누르면 홈 화면이 다시 열린다
app.on('window-all-closed', () => {});
app.on('activate', () => {
  if (!win) openWindow().loadURL(HOME);
});
app.on('second-instance', () => {
  if (win) openWindow();
  else openWindow().loadURL(HOME);
});

function buildMenu() {
  Menu.setApplicationMenu(
    Menu.buildFromTemplate([
      {
        label: app.name,
        submenu: [
          { role: 'about', label: `${app.name} 정보` },
          { label: '로그 폴더 열기', click: () => void shell.openPath(app.getPath('logs')) },
          { type: 'separator' },
          { role: 'hide', label: `${app.name} 가리기` },
          { role: 'hideOthers', label: '기타 가리기' },
          { role: 'unhide', label: '모두 보기' },
          { type: 'separator' },
          { role: 'quit', label: `${app.name} 종료` },
        ],
      },
      {
        label: '편집',
        submenu: [
          { role: 'undo', label: '실행 취소' },
          { role: 'redo', label: '실행 복귀' },
          { type: 'separator' },
          { role: 'cut', label: '오려두기' },
          { role: 'copy', label: '복사하기' },
          { role: 'paste', label: '붙여넣기' },
          { role: 'selectAll', label: '모두 선택' },
        ],
      },
      {
        label: '보기',
        submenu: [
          { label: '홈으로', accelerator: 'CmdOrCtrl+Shift+H', click: () => void openWindow().loadURL(HOME) },
          { role: 'reload', label: '새로 고침' },
          { type: 'separator' },
          { role: 'resetZoom', label: '실제 크기' },
          { role: 'zoomIn', label: '확대' },
          { role: 'zoomOut', label: '축소' },
          { type: 'separator' },
          { role: 'togglefullscreen', label: '전체 화면' },
        ],
      },
      { role: 'windowMenu', label: '윈도우' },
    ]),
  );
}

process.on('uncaughtException', (err) => log('uncaught', err));
process.on('unhandledRejection', (err) => log('unhandled', err));

app.whenReady().then(() => {
  log('start', app.getVersion());
  buildMenu();
  void boot();
});
