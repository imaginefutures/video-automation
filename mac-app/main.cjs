// Video Cut 맥 앱. 켜면 홈 서버(scripts/home_server.py)를 띄우고 그 화면을 창에 연다. ⌘Q로 끄면 서버도 끈다.
// Electron은 창 · 메뉴 · 서버 켜고 끄기, 그리고 브라우저가 해 주던 것(오른쪽 클릭 메뉴, 뒤로 가기, 새 창)만 맡는다.
// 화면과 일은 모두 저장소의 파이썬 코드가 한다.
const { app, BrowserWindow, Menu, clipboard, dialog, screen, shell } = require('electron');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const http = require('node:http');
const os = require('node:os');
const path = require('node:path');

const PORT = Number(process.env.VIDEO_CUT_APP_PORT) || 8764; // 검토 화면의 "홈으로"가 이 포트를 본다(home_server.py 기본값). 시험할 때만 바꾼다
const HOME = `http://127.0.0.1:${PORT}/`;
const READY_TIMEOUT_MS = 120_000; // 처음 켤 때는 uv가 파이썬 패키지를 받느라 오래 걸린다
const EXTRA_PATH = [path.join(os.homedir(), '.local/bin'), '/opt/homebrew/bin', '/usr/local/bin', path.join(os.homedir(), '.cargo/bin')];
// 서버가 없어서 화면을 못 연 경우(꺼졌거나 아직 안 떴다). 이때는 서버를 다시 띄우고 다시 연다
const NOT_REACHED = new Set([-102, -100, -101, -104, -105, -106, -118, -324]);

let child = null; // 이 앱이 띄운 서버. 이미 떠 있던 서버를 쓰면 null
let starting = null; // 서버를 띄우는 중이면 그 약속(여러 창이 동시에 불러도 한 번만 띄운다)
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

// 시험용 포트로 켜면 쓰는 앱과 겹치지 않게 저장 폴더를 따로 쓴다(한 번에 하나만 켜지는 잠금도 이 폴더에 걸린다)
if (process.env.VIDEO_CUT_APP_PORT) app.setPath('userData', path.join(app.getPath('userData'), `test-${PORT}`));
if (!app.requestSingleInstanceLock()) app.quit();

// ------------------------------------------------------------------ 서버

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

function ensureServer() {
  starting ??= startServer().finally(() => {
    starting = null;
  });
  return starting;
}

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
  const proc = spawn(uv, ['run', '--directory', repo, 'python', 'scripts/home_server.py', '--port', String(PORT), '--no-open'], {
    cwd: repo,
    stdio: ['ignore', out, out],
    env: { ...process.env, PATH: [...EXTRA_PATH, process.env.PATH ?? '/usr/bin:/bin'].join(':') },
  });
  fs.closeSync(out);
  child = proc;
  const deadline = Date.now() + READY_TIMEOUT_MS;
  while (Date.now() < deadline) {
    if (proc.exitCode !== null) throw new Error(`홈 서버가 바로 꺼졌어요. 기록: ${logFile}`);
    if (await serverUp()) {
      watchChild(proc, logFile);
      return;
    }
    await sleep(300);
  }
  proc.kill();
  throw new Error(`홈 서버가 제때 켜지지 않았어요. 기록: ${logFile}`);
}

// 끄지 않았는데 서버가 사라지면 뒤에서 한 번 다시 띄운다(열린 창은 그대로 둔다).
// 1분 안에 또 꺼지면 이유를 볼 수 있게 알린다. "다시 켜기"는 같은 프로세스에서 새 코드로 바뀌어 여기 오지 않는다
let lastRevive = 0;
function watchChild(proc, logFile) {
  proc.on('exit', async (code) => {
    if (child === proc) child = null;
    if (quitting || closed) return;
    log('server exit', code);
    if (Date.now() - lastRevive > 60_000) {
      lastRevive = Date.now();
      try {
        await ensureServer();
        log('server revived');
        return;
      } catch (err) {
        log('revive', err);
      }
    }
    const { response } = await dialog.showMessageBox({
      type: 'warning',
      message: '홈 서버가 자꾸 꺼져요',
      detail: `기록: ${logFile}`,
      buttons: ['다시 켜기', '종료'],
      defaultId: 0,
    });
    if (response === 1) return app.quit();
    lastRevive = 0;
    await boot();
  });
}

// ------------------------------------------------------------------ 창

const isLocal = (url) => {
  try {
    const u = new URL(url);
    return u.protocol === 'http:' && (u.hostname === '127.0.0.1' || u.hostname === 'localhost');
  } catch {
    return false;
  }
};

const LOADING = `data:text/html;charset=utf-8,${encodeURIComponent(
  '<html><head><title>Video Cut</title></head><body style="margin:0;height:100vh;display:flex;align-items:center;justify-content:center;font:14px -apple-system,sans-serif;color:#666;background:#fafafa">홈 서버를 켜는 중…</body></html>',
)}`;

// 첫 창의 크기와 위치를 기억한다. 화면 구성이 바뀌어 보이지 않는 자리면 버린다
const stateFile = () => path.join(app.getPath('userData'), 'window.json');
function savedBounds() {
  try {
    const b = JSON.parse(fs.readFileSync(stateFile(), 'utf8'));
    const area = screen.getDisplayMatching(b).workArea;
    const visible = b.x < area.x + area.width - 100 && b.x + b.width > area.x + 100 && b.y >= area.y - 10 && b.y < area.y + area.height - 100;
    return visible ? b : null;
  } catch {
    return null;
  }
}
function saveBounds(w) {
  try {
    fs.writeFileSync(stateFile(), JSON.stringify({ ...w.getNormalBounds(), maximized: w.isMaximized() }));
  } catch {
    // 못 남겨도 다음에 기본 크기로 연다
  }
}

const mainWindows = () => BrowserWindow.getAllWindows().filter((w) => !w.isDestroyed());

function createWindow(url) {
  const first = mainWindows().length === 0;
  const saved = first ? savedBounds() : null;
  const w = new BrowserWindow({
    width: 1400,
    height: 900,
    ...(saved ? { x: saved.x, y: saved.y, width: saved.width, height: saved.height } : {}),
    minWidth: 900,
    minHeight: 600,
    title: 'Video Cut',
    show: false,
    webPreferences: { contextIsolation: true, nodeIntegration: false, sandbox: true },
  });
  if (saved?.maximized) w.maximize();
  w.once('ready-to-show', () => w.show());
  w.on('close', () => saveBounds(w));
  void w.loadURL(url);
  return w;
}

function focusOrOpen() {
  const w = BrowserWindow.getFocusedWindow() ?? mainWindows()[0];
  if (w) {
    if (w.isMinimized()) w.restore();
    w.show();
    w.focus();
    return;
  }
  void boot();
}

// 모든 창(새 창 포함)에 같은 규칙을 건다
app.on('web-contents-created', (_e, wc) => {
  // 홈 화면과 검토 · 분할 화면은 모두 이 맥의 서버(포트만 다름)라 앱 안에서 연다. 바깥 주소는 브라우저로 넘긴다
  wc.setWindowOpenHandler(({ url }) => {
    if (isLocal(url)) return { action: 'allow', overrideBrowserWindowOptions: { width: 1400, height: 900, minWidth: 900, minHeight: 600 } };
    if (/^https?:\/\//.test(url)) void shell.openExternal(url);
    return { action: 'deny' };
  });
  // 파일을 창에 잘못 떨어뜨리면 그 파일로 넘어가 버린다. 이 맥의 서버 주소가 아니면 창 안에서는 열지 않는다
  wc.on('will-navigate', (event, url) => {
    if (isLocal(url)) return;
    event.preventDefault();
    if (/^https?:\/\//.test(url)) void shell.openExternal(url);
  });
  // 서버가 없어 화면을 못 열었으면 서버를 다시 띄우고 연다. 검토 · 분할 서버가 사라졌으면 홈으로 간다
  let lastRecover = 0;
  wc.on('did-fail-load', async (_ev, code, _desc, url, isMainFrame) => {
    if (!isMainFrame || !NOT_REACHED.has(code) || !isLocal(url) || quitting || closed) return;
    if (Date.now() - lastRecover < 5000) return; // 다시 띄워도 안 되면 되풀이하지 않는다
    lastRecover = Date.now();
    log('load failed', code, url);
    try {
      await ensureServer();
    } catch (err) {
      log('recover', err);
      return;
    }
    if (wc.isDestroyed()) return;
    void wc.loadURL(new URL(url).port === String(PORT) ? url : HOME);
  });
  wc.on('render-process-gone', (_ev, details) => {
    log('render gone', details.reason);
    if (details.reason !== 'clean-exit' && !wc.isDestroyed()) wc.reload();
  });
  // 오른쪽 클릭 메뉴(Electron에는 기본으로 없다)
  wc.on('context-menu', (_ev, p) => {
    const items = [];
    if (p.isEditable) {
      items.push(
        { role: 'cut', label: '오려두기', enabled: p.editFlags.canCut },
        { role: 'copy', label: '복사하기', enabled: p.editFlags.canCopy },
        { role: 'paste', label: '붙여넣기', enabled: p.editFlags.canPaste },
        { type: 'separator' },
        { role: 'selectAll', label: '모두 선택' },
      );
    } else if (p.selectionText.trim()) {
      items.push({ role: 'copy', label: '복사하기' });
    }
    if (p.linkURL && /^https?:\/\//.test(p.linkURL)) {
      if (items.length) items.push({ type: 'separator' });
      items.push({ label: '링크 주소 복사', click: () => clipboard.writeText(p.linkURL) });
      if (!isLocal(p.linkURL)) items.push({ label: '브라우저에서 열기', click: () => void shell.openExternal(p.linkURL) });
    }
    if (!items.length) return;
    Menu.buildFromTemplate(items).popup({ window: BrowserWindow.fromWebContents(wc) ?? undefined });
  });
});

async function boot() {
  let w = mainWindows()[0];
  if (w) void w.loadURL(LOADING);
  else w = createWindow(LOADING);
  try {
    await ensureServer();
  } catch (err) {
    log('boot', err);
    dialog.showErrorBox('홈 서버를 켜지 못했어요', String(err?.message ?? err));
    closed = true;
    app.quit();
    return;
  }
  if (!w.isDestroyed()) void w.loadURL(HOME);
}

// ------------------------------------------------------------------ 끄기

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
    const { response } = await dialog.showMessageBox(BrowserWindow.getFocusedWindow() ?? undefined, {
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

// 창을 다 닫아도 앱과 서버는 남는다(맥의 보통 앱처럼). Dock 아이콘을 누르면 홈 화면이 다시 열린다
app.on('window-all-closed', () => {});
app.on('activate', () => focusOrOpen());
app.on('second-instance', () => focusOrOpen());

// ------------------------------------------------------------------ 메뉴

// 메뉴를 누른 창(없으면 맨 앞 창)
const targetWc = (w) => (w ?? BrowserWindow.getFocusedWindow() ?? mainWindows()[0])?.webContents;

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
        label: '파일',
        submenu: [
          { label: '새로운 윈도우', accelerator: 'CmdOrCtrl+N', click: () => (mainWindows().length ? createWindow(HOME) : boot()) },
          { type: 'separator' },
          { role: 'close', label: '윈도우 닫기' },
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
          { label: '홈으로', accelerator: 'CmdOrCtrl+Shift+H', click: (_i, w) => (targetWc(w) ? void targetWc(w).loadURL(HOME) : focusOrOpen()) },
          { label: '뒤로', accelerator: 'CmdOrCtrl+[', click: (_i, w) => targetWc(w)?.navigationHistory.canGoBack() && targetWc(w).navigationHistory.goBack() },
          { label: '앞으로', accelerator: 'CmdOrCtrl+]', click: (_i, w) => targetWc(w)?.navigationHistory.canGoForward() && targetWc(w).navigationHistory.goForward() },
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
