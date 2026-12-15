// 네 화면(home·index·insert·split)이 같이 쓰는 스크립트. 각 화면의 본 스크립트보다 먼저 읽힌다.
// 여기 둔 이름(esc, copyText)은 화면에서 다시 선언하지 않는다 - 같은 전역 이름을 const로 또 선언하면 그 화면 스크립트 전체가 멈춘다.

// 화면 오류를 서버 로그에 남긴다 - 홈 화면 "로그 공유"로 받았을 때 화면 버그 원인을 찾을 수 있게.
// 본 스크립트와 따로 먼저 읽히므로 본 스크립트에 문법 오류가 있어도 잡힌다.
(() => {
  let sent = 0;
  const report = (kind, message, stack, src) => {
    if (sent++ >= 20) return;  // 같은 오류가 반복돼도 로그를 덮지 않게
    fetch('/api/client_error', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ kind, message: String(message), stack: String(stack || ''), src: src || '', page: location.pathname }) }).catch(() => {});
  };
  window.addEventListener('error', (e) => report('error', e.message, e.error && e.error.stack, e.filename ? `${e.filename}:${e.lineno}:${e.colno}` : ''));
  window.addEventListener('unhandledrejection', (e) => { const r = e.reason; report('promise', (r && r.message) || r, r && r.stack); });
})();

// HTML에 끼워 넣을 글자 - 속성 값(작은·큰따옴표 모두) 안에서도 안전하게.
function esc(s) {
  return String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

// 클립보드 복사. 권한이 없으면 숨긴 textarea로 한 번 더 해 본다. btn을 주면 잠깐 결과를 보여 준다.
async function copyText(text, btn) {
  let ok = false;
  try { await navigator.clipboard.writeText(text); ok = true; } catch (e) {
    const ta = document.createElement('textarea');
    ta.value = text; ta.style.cssText = 'position:fixed;top:-1000px;opacity:0';
    document.body.appendChild(ta); ta.select();
    try { ok = document.execCommand('copy'); } catch (e2) { ok = false; }
    ta.remove();
  }
  if (btn) {
    const label = btn.dataset.label || btn.textContent;
    btn.dataset.label = label;
    btn.textContent = ok ? '복사됨 ✓' : '복사 실패 - 직접 선택하세요';
    setTimeout(() => { btn.textContent = label; }, 1800);
  }
}

// 예/아니오 확인 - 브라우저 confirm() 대신. confirm()은 "이 페이지가 추가 대화상자를 표시하지 않도록 함"을 한 번
// 누르면 그 뒤로 묻지도 않고 '아니오'가 돼 지우기·덮어쓰기 경고가 조용히 사라진다. 화면의 모달을 재사용하지 않고
// 그 위에 따로 띄워서, 모달 안(설정·인서트 상세 등)에서 물어도 그 모달 내용이 그대로 남는다.
function askConfirm(message, yesLabel = '확인') {
  return new Promise((resolve) => {
    const wrap = document.createElement('div');
    wrap.className = 'ask-overlay';
    wrap.innerHTML = '<div class="ask-box" role="alertdialog" aria-modal="true"><p></p>'
      + '<div class="ask-actions"><button type="button" data-ans="no">취소</button><button type="button" class="ask-yes" data-ans="yes"></button></div></div>';
    wrap.querySelector('p').textContent = message;
    wrap.querySelector('.ask-yes').textContent = yesLabel;
    wrap.querySelector('.ask-box').setAttribute('aria-label', String(message).slice(0, 80));
    const prevFocus = document.activeElement;
    const done = (ok) => {
      window.removeEventListener('keydown', onKey, true);
      wrap.remove();
      prevFocus?.focus?.();
      resolve(ok);
    };
    // 떠 있는 동안 화면 단축키(스페이스 재생 등)가 뒤에서 돌지 않게 window 캡처에서 먼저 막는다. Esc는 취소,
    // 나머지(Tab·Enter·Space)는 기본 동작 그대로 두어 포커스된 버튼이 눌린다
    const onKey = (e) => {
      e.stopImmediatePropagation();
      if (e.key === 'Escape') { e.preventDefault(); done(false); }
    };
    window.addEventListener('keydown', onKey, true);
    wrap.addEventListener('click', (e) => {
      if (e.target === wrap) return done(false);
      const ans = e.target.closest('[data-ans]')?.dataset.ans;
      if (ans) done(ans === 'yes');
    });
    document.body.appendChild(wrap);
    wrap.querySelector('.ask-yes').focus();
  });
}
