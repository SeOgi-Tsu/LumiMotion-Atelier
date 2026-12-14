/* Only render the two server-defined referral destinations. No network calls,
   automatic redirects, cookies or persistent account identifiers. */
'use strict';
((target) => {
  const selected = new WeakMap();
  function plan(state, engine) {
    const key = engine === 'workbench' ? 'rh' : engine;
    return ['rh', 'zzai'].includes(key) ? state.registration?.[key] || null : null;
  }
  function choice(state, engine, job) {
    if (job.status !== 'ready') return null;
    const p = plan(state, engine);
    return p ? selected.get(job)?.get(p.url)?.value || null : null;
  }
  function needed(state, engine, job) {
    return job.status === 'ready' && !!plan(state, engine);
  }
  function mount(container, state, engine, job) {
    if (!needed(state, engine, job)) return;
    const p = plan(state, engine);
    let paths = selected.get(job);
    if (!paths) selected.set(job, (paths = new Map()));
    let account = paths.get(p.url);
    if (!account) paths.set(p.url, (account = { visited: false, value: null }));
    const card = document.createElement('div');
    card.className = 'signup';
    card.innerHTML =
      '<div class="signup-head"><b>使用哪个账号？</b><button type="button" class="have-account" aria-pressed="false">已有账号</button></div>' +
      '<a target="_blank" rel="noopener noreferrer" class="signup-link"></a>' +
      '<p class="signup-note"></p>' +
      '<label class="signed-up" hidden><input type="checkbox">我已通过这个推广入口完成新注册</label>' +
      '<small role="status"></small>';
    const have = card.querySelector('button'),
      anchor = card.querySelector('a'),
      ack = card.querySelector('input');
    anchor.href = p.url;
    anchor.textContent = '用推广码 ' + p.code + ' 注册 ' + p.name + ' ↗';
    card.querySelector('p').textContent = '新账号须用以上链接注册。作者可能获得奖励，归属以平台记录为准。';
    function reflect() {
      have.setAttribute('aria-pressed', String(account.value === 'existing'));
      have.textContent = account.value === 'existing' ? '✓ 已有账号' : '已有账号';
      card.querySelector('label').hidden = !account.visited;
      ack.checked = account.value === p.code;
      card.querySelector('small').textContent = account.value === p.code ? '已确认使用推广入口' : '';
    }
    have.onclick = () => {
      account.value = account.value === 'existing' ? null : 'existing';
      account.visited = false;
      reflect();
    };
    anchor.onclick = (e) => {
      if (!e.isTrusted) return;
      account.visited = true;
      account.value = null;
      reflect();
    };
    ack.onchange = () => {
      account.value = account.visited && ack.checked ? p.code : null;
      reflect();
    };
    container.append(card);
    reflect();
  }
  Object.assign(target, { StudioSignup: { mount, choice, needed, plan } });
})(globalThis);
