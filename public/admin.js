/**
 * Central Administrativa Completa • Portal dos Calouros IFRN Campus Touros 2027.1 (Baixinha News)
 * Tudo que antes exigia mão de desenvolvedor é controlado aqui, sem deploy.
 */
(function () {
  const TEXT_SETTING_KEYS = [
    'site_title',
    'site_meta_description',
    'breaking_pill_label',
    'hero_badge',
    'hero_title',
    'hero_script',
    'hero_subtitle',
    'notice_banner',
    'edition_kicker',
    'edition_title',
    'edition_dates_label',
    'edition_dates_value',
    'edition_note',
    'edital_label',
    'hub_menu_badge',
    'hub_menu_title',
    'hub_menu_subtitle',
    'matricula_badge',
    'matricula_title',
    'matricula_subtitle',
    'checklist_badge',
    'checklist_title',
    'apoio_badge',
    'apoio_title',
    'apoio_desc',
    'mural_turma_badge',
    'mural_turma_title',
    'mural_turma_desc',
    'welcome_video_strip_title',
    'welcome_video_strip_sub',
    'welcome_video_badge',
    'welcome_video_title',
    'welcome_video_lead',
    'welcome_video_text',
    'welcome_video_url',
    'welcome_video_poster',
    'ifrn_portal_url',
    'funcern_url',
    'govbr_matricula_url',
    'instagram_url',
    'whatsapp_group_url',
    'whatsapp_group_label',
    'campus_email',
    'campus_address',
    'footer_brand',
    'footer_sub',
    'share_url',
    'share_template',
    'quiz_paused_message',
    'maintenance_title',
    'maintenance_message',
    'theme_magenta',
    'theme_info',
    'theme_gastro',
  ];

  const FLAG_SETTING_KEYS = [
    'show_breaking_bar',
    'show_telao',
    'show_video',
    'show_consulta',
    'show_cursos',
    'show_matricula',
    'show_apoio',
    'show_mural_turma',
    'quiz_enabled',
    'profiles_auto_approve',
    'maintenance_mode',
  ];

  const COLOR_DEFAULTS = {
    theme_magenta: '#E00064',
    theme_info: '#00D2FF',
    theme_gastro: '#FF9F1C',
  };

  const NOTICE_KIND_LABELS = {
    info: 'INFORMATIVO',
    alerta: 'ALERTA',
    edital: 'EDITAL',
    link: 'LINK',
    whatsapp: 'WHATSAPP',
  };

  const state = {
    username: '',
    settings: {},
    contentDocs: {},
    notices: [],
    students: [],
    profiles: [],
    commission: [],
    faq: [],
    courses: {},
    quotaLabels: {},
    auditLogs: [],
    system: {},
    activeTab: 'overview',
    timelineDraft: [],
    checklistDraft: [],
    studentsCourseFilter: 'all',
    studentsQuotaFilter: 'all',
    studentsSearch: '',
    profilesCourseFilter: 'all',
    profilesStatusFilter: 'all',
    profilesSearch: '',
    faqFilter: 'all',
    faqSearch: '',
    auditSearch: '',
    courseEditorKey: 'informatica',
    oracleCourseKey: 'informatica',
    oracleQuestionsDraft: [],
    oracleArchetypesDraft: {},
    oracleVectorsDraft: {},
    parsedImportRecords: [],
    confirmResolver: null,
  };

  const cropState = {
    memberId: null,
    nome: '',
    cargo: '',
    curso: 'geral',
    sortOrder: 99,
    img: null,
    zoom: 1,
    baseCoverScale: 1,
    baseContainScale: 1,
    offsetX: 0,
    offsetY: 0,
    dragging: false,
    lastX: 0,
    lastY: 0,
  };

  // --- Helpers ---
  const $ = (id) => document.getElementById(id);

  function esc(str) {
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function setText(id, val) {
    const el = $(id);
    if (el && val !== undefined && val !== null) el.textContent = String(val);
  }

  function isTrue(val) {
    return String(val ?? 'true').toLowerCase() === 'true' || val === true || val === '1';
  }

  function badgeCurso(curso) {
    const c = String(curso || 'geral').toLowerCase();
    if (c === 'gastronomia') return '<span class="course-mini-badge badge-gastro">GASTRO</span>';
    if (c === 'informatica') return '<span class="course-mini-badge badge-info">INFO</span>';
    return '<span class="course-mini-badge badge-geral">GERAL</span>';
  }

  function toast(message, type = 'ok') {
    const box = $('toast-container');
    if (!box) return;
    const el = document.createElement('div');
    el.className = `admin-toast toast-${type}`;
    el.textContent = message;
    box.appendChild(el);
    requestAnimationFrame(() => el.classList.add('show'));
    setTimeout(() => {
      el.classList.remove('show');
      setTimeout(() => el.remove(), 260);
    }, 3600);
  }

  function askConfirm(title, message, confirmLabel = 'Confirmar') {
    const modal = $('confirm-modal');
    if (!modal) return Promise.resolve(window.confirm(message));
    setText('confirm-title', title);
    setText('confirm-message', message);
    const okBtn = $('confirm-ok-btn');
    if (okBtn) okBtn.textContent = confirmLabel;
    modal.classList.remove('hidden');
    return new Promise((resolve) => {
      state.confirmResolver = resolve;
    });
  }

  function resolveConfirm(result) {
    $('confirm-modal')?.classList.add('hidden');
    if (state.confirmResolver) {
      const fn = state.confirmResolver;
      state.confirmResolver = null;
      fn(result);
    }
  }

  async function api(url, opts = {}) {
    const res = await fetch(url, {
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', ...(opts.headers || {}) },
      ...opts,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || `Erro na requisição (${res.status}).`);
    return data;
  }

  function downloadFile(filename, content, mime = 'text/plain;charset=utf-8') {
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 4000);
  }

  function csvCell(val) {
    const s = String(val ?? '').replace(/"/g, '""');
    return `"${s}"`;
  }

  function readFileAsDataUrl(file) {
    return new Promise((resolve, reject) => {
      const r = new FileReader();
      r.onload = () => resolve(r.result);
      r.onerror = reject;
      r.readAsDataURL(file);
    });
  }

  // --- Navigation Tabs ---
  function activateTab(key) {
    state.activeTab = key;
    document.querySelectorAll('[data-admin-tab]').forEach((btn) => {
      const active = btn.dataset.adminTab === key;
      btn.classList.toggle('active', active);
      btn.setAttribute('aria-selected', String(active));
    });
    document.querySelectorAll('[data-admin-panel]').forEach((panel) => {
      const active = panel.dataset.adminPanel === key;
      panel.classList.toggle('hidden', !active);
    });
    history.replaceState(null, '', `#${key}`);
  }

  function initAdminTabs() {
    document.querySelectorAll('[data-admin-tab]').forEach((btn) => {
      btn.addEventListener('click', () => activateTab(btn.dataset.adminTab));
    });
    document.querySelectorAll('[data-jump-tab]').forEach((btn) => {
      btn.addEventListener('click', () => activateTab(btn.dataset.jumpTab));
    });
    const hash = window.location.hash.replace('#', '').trim();
    if (hash && document.querySelector(`[data-admin-tab="${hash}"]`)) {
      activateTab(hash);
    }
  }

  // --- Load Dashboard ---
  async function loadDashboard() {
    const data = await api('/api/admin/dashboard');
    state.settings = data.settings || {};
    state.contentDocs = data.contentDocs || {};
    state.notices = data.notices || [];
    state.students = data.students || [];
    state.profiles = data.profiles || [];
    state.commission = data.commission || [];
    state.faq = data.faq || [];
    state.courses = data.courses || {};
    state.quotaLabels = data.quotaLabels || {};
    state.auditLogs = data.auditLogs || [];
    state.system = data.system || {};

    state.timelineDraft = JSON.parse(JSON.stringify(state.contentDocs.timeline_matricula || []));
    state.checklistDraft = JSON.parse(JSON.stringify(state.contentDocs.checklist_matricula || []));

    setText('admin-tab-notices-count', state.notices.length);
    setText('admin-tab-students-count', state.students.length);
    setText('admin-tab-profiles-count', state.profiles.length);
    setText('admin-tab-commission-count', state.commission.length);
    setText('admin-tab-faq-count', state.faq.length);
    setText('admin-db-pill', (state.system.dbBackend || 'sqlite').toUpperCase());

    renderGlobalAlerts();
    renderOverview();
    populateSettingsForm();
    renderNotices();
    renderTimelineEditor();
    renderChecklistEditor();
    renderStudents();
    renderProfiles();
    loadCourseEditor(state.courseEditorKey);
    loadOracleEditor(state.oracleCourseKey);
    renderCommission();
    renderFaq();
    renderSystemTab();
  }

  // --- Global Alerts ---
  function renderGlobalAlerts() {
    const box = $('admin-global-alerts');
    if (!box) return;
    const alerts = [];
    if (state.system.isDefaultPassword) {
      alerts.push(
        `<div class="alert-warn"><strong>⚠ Senha padrão em uso:</strong> Você ainda está usando a senha inicial do repositório. Recomendamos alterá-la em <button type="button" class="link-inline" data-alert-jump="system">Sistema &amp; Backup</button>.</div>`
      );
    }
    if (isTrue(state.settings.maintenance_mode)) {
      alerts.push(
        `<div class="alert-error"><strong>Modo Manutenção ATIVO:</strong> Visitantes públicos estão vendo a tela de atualização. Desative em <button type="button" class="link-inline" data-alert-jump="settings">Portal &amp; Visual</button> quando finalizar.</div>`
      );
    }
    const pending = state.profiles.filter((p) => !p.approved).length;
    if (pending > 0) {
      alerts.push(
        `<div class="alert-info"><strong>${pending} ${pending === 1 ? 'card aguardando' : 'cards aguardando'} moderação</strong> no <button type="button" class="link-inline" data-alert-jump="profiles">Mural de Calouros</button>.</div>`
      );
    }
    if (state.system.sessionSecretEphemeral) {
      alerts.push(
        `<div class="alert-warn"><strong>SESSION_SECRET temporário:</strong> defina <code>SESSION_SECRET</code> no ambiente de produção para manter sessões após reinícios.</div>`
      );
    }
    box.innerHTML = alerts.join('');
    box.querySelectorAll('[data-alert-jump]').forEach((b) =>
      b.addEventListener('click', () => activateTab(b.dataset.alertJump))
    );
  }

  // --- Tab 0: Overview ---
  function renderOverview() {
    const infoCount = state.students.filter((s) => s.curso === 'informatica').length;
    const gastroCount = state.students.filter((s) => s.curso === 'gastronomia').length;
    const pendingProfiles = state.profiles.filter((p) => !p.approved).length;
    const activeNotices = state.notices.filter((n) => n.active).length;

    const kpis = [
      { label: 'Total Aprovados', value: state.students.length, sub: `${infoCount} Info • ${gastroCount} Gastro`, cls: 'kpi-magenta' },
      { label: 'Informática', value: infoCount, sub: 'Turma pioneira Matutino', cls: 'kpi-info' },
      { label: 'Gastronomia', value: gastroCount, sub: 'Turma pioneira Matutino', cls: 'kpi-gastro' },
      { label: 'Mural de Calouros', value: state.profiles.length, sub: pendingProfiles ? `${pendingProfiles} ocultos/pendentes` : 'Todos publicados', cls: '' },
      { label: 'Avisos Ativos', value: activeNotices, sub: `${state.notices.length} cadastrados`, cls: '' },
      { label: 'FAQ / Rede de Apoio', value: `${state.faq.length} / ${state.commission.length}`, sub: 'Itens ativos no portal', cls: '' },
    ];

    const kpiBox = $('admin-kpi-grid');
    if (kpiBox) {
      kpiBox.innerHTML = kpis
        .map(
          (k) => `
          <div class="admin-kpi ${k.cls}">
            <span class="admin-kpi-label">${esc(k.label)}</span>
            <strong class="admin-kpi-val">${esc(k.value)}</strong>
            <span class="admin-kpi-sub">${esc(k.sub)}</span>
          </div>
        `
        )
        .join('');
    }

    // Quotas chart
    const qBox = $('admin-quotas-chart');
    if (qBox) {
      const qEntries = Object.entries(state.system.quotaCounts || {}).sort((a, b) => b[1] - a[1]);
      const maxQ = Math.max(1, ...qEntries.map((x) => x[1]));
      qBox.innerHTML = qEntries.length
        ? qEntries
            .map(
              ([code, count]) => `
              <div class="admin-bar-row">
                <div class="admin-bar-meta"><span>${esc(code)} — ${esc(state.quotaLabels[code] || code)}</span><strong>${count}</strong></div>
                <div class="admin-bar-track"><div class="admin-bar-fill" style="width:${Math.round((count / maxQ) * 100)}%"></div></div>
              </div>
            `
            )
            .join('')
        : '<p class="muted-small">Sem dados de cotas.</p>';
    }

    // Top Archetypes
    const aBox = $('admin-archetypes-chart');
    if (aBox) {
      const items = state.system.topArchetypes || [];
      const maxA = Math.max(1, ...items.map((x) => x.count));
      aBox.innerHTML = items.length
        ? items
            .map(
              (item) => `
              <div class="admin-bar-row">
                <div class="admin-bar-meta"><span>${esc(item.label)}</span><strong>${item.count}</strong></div>
                <div class="admin-bar-track"><div class="admin-bar-fill fill-info" style="width:${Math.round((item.count / maxA) * 100)}%"></div></div>
              </div>
            `
            )
            .join('')
        : '<p class="muted-small">Nenhum calouro respondeu ao quiz ainda.</p>';
    }

    // Recent audit
    const rBox = $('admin-recent-audit');
    if (rBox) {
      const latest = state.auditLogs.slice(0, 6);
      rBox.innerHTML = latest.length
        ? latest
            .map(
              (log) => `
              <div class="admin-audit-item">
                <span class="mono-mini">${esc(log.created_at)}</span>
                <strong>${esc(log.action)}</strong>
                <span class="muted-small">${esc(log.target)} ${log.details ? `• ${esc(log.details)}` : ''}</span>
              </div>
            `
            )
            .join('')
        : '<p class="muted-small">Nenhuma ação registrada ainda.</p>';
    }
  }

  // --- Tab 1: Settings ---
  function setSettingsDirty(dirty) {
    const el = $('settings-dirty-flag');
    if (!el) return;
    el.textContent = dirty ? 'Alterações não salvas' : 'Sincronizado';
    el.style.color = dirty ? '#FF9F1C' : '#10B981';
  }

  function populateSettingsForm() {
    TEXT_SETTING_KEYS.forEach((k) => {
      const el = $(`set-${k}`);
      if (el) el.value = state.settings[k] ?? '';
    });
    FLAG_SETTING_KEYS.forEach((k) => {
      const el = $(`flag-${k}`);
      if (el) el.checked = isTrue(state.settings[k]);
    });
    Object.keys(COLOR_DEFAULTS).forEach((k) => {
      const picker = $(`picker-${k}`);
      const val = state.settings[k] || COLOR_DEFAULTS[k];
      if (picker && /^#[0-9a-fA-F]{6}$/.test(val)) picker.value = val;
    });
    const vhEl = $('video-highlights-editor');
    if (vhEl) {
      const list = state.contentDocs.welcome_video_highlights || [];
      vhEl.value = Array.isArray(list) ? list.join('\n') : '';
    }
    setSettingsDirty(false);
  }

  function bindSettingsForm() {
    const form = $('settings-form');
    if (!form) return;

    form.addEventListener('input', () => setSettingsDirty(true));
    form.addEventListener('change', () => setSettingsDirty(true));

    Object.keys(COLOR_DEFAULTS).forEach((k) => {
      const picker = $(`picker-${k}`);
      const txt = $(`set-${k}`);
      picker?.addEventListener('input', () => {
        if (txt) txt.value = picker.value.toUpperCase();
        setSettingsDirty(true);
      });
      txt?.addEventListener('input', () => {
        if (picker && /^#[0-9a-fA-F]{6}$/.test(txt.value.trim())) picker.value = txt.value.trim();
      });
    });

    $('reset-theme-colors-btn')?.addEventListener('click', () => {
      Object.entries(COLOR_DEFAULTS).forEach(([k, v]) => {
        const txt = $(`set-${k}`);
        const picker = $(`picker-${k}`);
        if (txt) txt.value = v;
        if (picker) picker.value = v;
      });
      setSettingsDirty(true);
      toast('Paleta oficial restaurada no formulário. Clique em Salvar para publicar.');
    });

    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const msg = $('settings-msg');
      if (msg) msg.className = 'hidden';

      const settings = {};
      TEXT_SETTING_KEYS.forEach((k) => {
        const el = $(`set-${k}`);
        if (el) settings[k] = el.value;
      });
      FLAG_SETTING_KEYS.forEach((k) => {
        const el = $(`flag-${k}`);
        if (el) settings[k] = el.checked ? 'true' : 'false';
      });

      const vhLines = ($('video-highlights-editor')?.value || '')
        .split('\n')
        .map((l) => l.trim())
        .filter(Boolean);

      try {
        await api('/api/admin/settings', { method: 'PUT', body: JSON.stringify({ settings }) });
        await api('/api/admin/content/welcome_video_highlights', {
          method: 'PUT',
          body: JSON.stringify({ payload: vhLines }),
        });
        toast('Configurações do portal salvas e publicadas!');
        if (msg) {
          msg.textContent = 'Todas as configurações foram salvas com sucesso e já estão ativas no site.';
          msg.className = 'alert-ok';
        }
        await loadDashboard();
      } catch (err) {
        toast(err.message || 'Erro ao salvar configurações.', 'error');
        if (msg) {
          msg.textContent = err.message || 'Erro ao salvar.';
          msg.className = 'alert-error';
        }
      }
    });
  }

  // --- Tab 2: Notices / Avisos & Links ---
  function resetNoticeForm() {
    $('notice-form')?.reset();
    if ($('notice-id')) $('notice-id').value = '';
    if ($('notice-active')) $('notice-active').checked = true;
    if ($('notice-pinned')) $('notice-pinned').checked = false;
    if ($('notice-sort')) $('notice-sort').value = '10';
    setText('notice-submit-btn', 'PUBLICAR AVISO');
    $('notice-cancel-edit-btn')?.classList.add('hidden');
  }

  function renderNotices() {
    const box = $('admin-notices-list');
    setText('admin-notices-count', state.notices.length);
    if (!box) return;
    if (!state.notices.length) {
      box.innerHTML = '<p class="muted-small">Nenhum aviso publicado. Use o formulário acima para adicionar comunicados, editais ou links úteis.</p>';
      return;
    }

    box.innerHTML = state.notices
      .map(
        (n) => `
        <div class="admin-row">
          <div style="flex:1;min-width:240px;">
            <div class="admin-row-title">
              <span class="notice-chip kind-${esc(n.kind)}">${esc(NOTICE_KIND_LABELS[n.kind] || n.kind)}</span>
              ${badgeCurso(n.curso)}
              ${n.pinned ? '<span class="mono-mini" style="color:#FF9F1C;">📌 FIXADO</span>' : ''}
              ${!n.active ? '<span class="mono-mini" style="color:#FF4D94;">[INATIVO]</span>' : ''}
              <strong>${esc(n.title)}</strong>
            </div>
            ${n.body ? `<p class="muted-small" style="margin-top:4px;">${esc(n.body)}</p>` : ''}
            ${n.link_url ? `<p class="mono-mini" style="margin-top:4px;">Link: ${esc(n.link_label || n.link_url)} (${esc(n.link_url)})</p>` : ''}
          </div>
          <div class="admin-actions-inline">
            <button type="button" class="btn btn-sm btn-ghost-sm" data-edit-notice="${n.id}">Editar</button>
            <button type="button" class="btn btn-sm ${n.active ? 'btn-muted' : 'btn-gold'}" data-toggle-notice="${n.id}">
              ${n.active ? 'Desativar' : 'Ativar'}
            </button>
            <button type="button" class="btn btn-sm btn-danger" data-del-notice="${n.id}">Excluir</button>
          </div>
        </div>
      `
      )
      .join('');

    box.querySelectorAll('[data-edit-notice]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const n = state.notices.find((x) => String(x.id) === btn.dataset.editNotice);
        if (!n) return;
        $('notice-id').value = n.id;
        $('notice-title').value = n.title || '';
        $('notice-body').value = n.body || '';
        $('notice-link-url').value = n.link_url || '';
        $('notice-link-label').value = n.link_label || '';
        $('notice-curso').value = n.curso || 'geral';
        $('notice-kind').value = n.kind || 'info';
        $('notice-sort').value = n.sort_order ?? 0;
        $('notice-pinned').checked = !!n.pinned;
        $('notice-active').checked = !!n.active;
        setText('notice-submit-btn', 'SALVAR ALTERAÇÕES');
        $('notice-cancel-edit-btn')?.classList.remove('hidden');
        $('notice-form')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      });
    });

    box.querySelectorAll('[data-toggle-notice]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const n = state.notices.find((x) => String(x.id) === btn.dataset.toggleNotice);
        if (!n) return;
        try {
          await api(`/api/admin/notices/${n.id}`, {
            method: 'PUT',
            body: JSON.stringify({ ...n, active: !n.active }),
          });
          toast(!n.active ? 'Aviso ativado!' : 'Aviso desativado.');
          await loadDashboard();
        } catch (err) {
          toast(err.message, 'error');
        }
      });
    });

    box.querySelectorAll('[data-del-notice]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const ok = await askConfirm('Excluir aviso', 'Remover este aviso permanentemente do portal?', 'Excluir');
        if (!ok) return;
        try {
          await api(`/api/admin/notices/${btn.dataset.delNotice}`, { method: 'DELETE' });
          toast('Aviso excluído.');
          await loadDashboard();
        } catch (err) {
          toast(err.message, 'error');
        }
      });
    });
  }

  function bindNoticeForm() {
    $('notice-cancel-edit-btn')?.addEventListener('click', resetNoticeForm);
    $('notice-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const id = ($('notice-id')?.value || '').trim();
      const payload = {
        title: ($('notice-title')?.value || '').trim(),
        body: ($('notice-body')?.value || '').trim(),
        link_url: ($('notice-link-url')?.value || '').trim(),
        link_label: ($('notice-link-label')?.value || '').trim(),
        curso: $('notice-curso')?.value || 'geral',
        kind: $('notice-kind')?.value || 'info',
        sort_order: Number($('notice-sort')?.value) || 0,
        pinned: !!$('notice-pinned')?.checked,
        active: !!$('notice-active')?.checked,
      };
      try {
        if (id) {
          await api(`/api/admin/notices/${id}`, { method: 'PUT', body: JSON.stringify(payload) });
          toast('Aviso atualizado!');
        } else {
          await api('/api/admin/notices', { method: 'POST', body: JSON.stringify(payload) });
          toast('Aviso publicado!');
        }
        resetNoticeForm();
        await loadDashboard();
      } catch (err) {
        toast(err.message, 'error');
      }
    });
  }

  // --- Tab 3: Timeline & Checklist ---
  function renderTimelineEditor() {
    const box = $('admin-timeline-list');
    if (!box) return;
    if (!state.timelineDraft.length) {
      box.innerHTML = '<p class="muted-small">Nenhuma etapa cadastrada.</p>';
      return;
    }
    box.innerHTML = state.timelineDraft
      .map(
        (item, idx) => `
        <div class="admin-item-editor" data-tl-idx="${idx}">
          <div class="form-row-2">
            <div class="field-group">
              <label>Data / Janela</label>
              <input type="text" data-tl-field="date" value="${esc(item.date || '')}" />
            </div>
            <div class="field-group">
              <label>Título da etapa</label>
              <input type="text" data-tl-field="title" value="${esc(item.title || '')}" />
            </div>
          </div>
          <div class="field-group">
            <label>Descrição</label>
            <textarea rows="2" data-tl-field="desc">${esc(item.desc || '')}</textarea>
          </div>
          <div class="admin-actions-inline">
            <button type="button" class="btn btn-sm btn-ghost-sm" data-tl-up="${idx}" ${idx === 0 ? 'disabled' : ''}>↑</button>
            <button type="button" class="btn btn-sm btn-ghost-sm" data-tl-down="${idx}" ${idx === state.timelineDraft.length - 1 ? 'disabled' : ''}>↓</button>
            <button type="button" class="btn btn-sm btn-danger" data-tl-del="${idx}">Remover</button>
          </div>
        </div>
      `
      )
      .join('');

    box.querySelectorAll('[data-tl-field]').forEach((el) => {
      el.addEventListener('input', () => {
        const idx = Number(el.closest('[data-tl-idx]').dataset.tlIdx);
        state.timelineDraft[idx][el.dataset.tlField] = el.value;
      });
    });
    box.querySelectorAll('[data-tl-up]').forEach((b) =>
      b.addEventListener('click', () => {
        const i = Number(b.dataset.tlUp);
        if (i <= 0) return;
        [state.timelineDraft[i - 1], state.timelineDraft[i]] = [state.timelineDraft[i], state.timelineDraft[i - 1]];
        renderTimelineEditor();
      })
    );
    box.querySelectorAll('[data-tl-down]').forEach((b) =>
      b.addEventListener('click', () => {
        const i = Number(b.dataset.tlDown);
        if (i >= state.timelineDraft.length - 1) return;
        [state.timelineDraft[i], state.timelineDraft[i + 1]] = [state.timelineDraft[i + 1], state.timelineDraft[i]];
        renderTimelineEditor();
      })
    );
    box.querySelectorAll('[data-tl-del]').forEach((b) =>
      b.addEventListener('click', () => {
        state.timelineDraft.splice(Number(b.dataset.tlDel), 1);
        renderTimelineEditor();
      })
    );
  }

  function renderChecklistEditor() {
    const box = $('admin-checklist-list');
    if (!box) return;
    if (!state.checklistDraft.length) {
      box.innerHTML = '<p class="muted-small">Nenhum item no checklist.</p>';
      return;
    }
    box.innerHTML = state.checklistDraft
      .map(
        (text, idx) => `
        <div class="admin-item-editor" data-cl-idx="${idx}">
          <div class="field-group">
            <label>Item ${idx + 1}</label>
            <textarea rows="2" data-cl-text="${idx}">${esc(text)}</textarea>
          </div>
          <div class="admin-actions-inline">
            <button type="button" class="btn btn-sm btn-ghost-sm" data-cl-up="${idx}" ${idx === 0 ? 'disabled' : ''}>↑</button>
            <button type="button" class="btn btn-sm btn-ghost-sm" data-cl-down="${idx}" ${idx === state.checklistDraft.length - 1 ? 'disabled' : ''}>↓</button>
            <button type="button" class="btn btn-sm btn-danger" data-cl-del="${idx}">Remover</button>
          </div>
        </div>
      `
      )
      .join('');

    box.querySelectorAll('[data-cl-text]').forEach((el) => {
      el.addEventListener('input', () => {
        state.checklistDraft[Number(el.dataset.clText)] = el.value;
      });
    });
    box.querySelectorAll('[data-cl-up]').forEach((b) =>
      b.addEventListener('click', () => {
        const i = Number(b.dataset.clUp);
        if (i <= 0) return;
        [state.checklistDraft[i - 1], state.checklistDraft[i]] = [state.checklistDraft[i], state.checklistDraft[i - 1]];
        renderChecklistEditor();
      })
    );
    box.querySelectorAll('[data-cl-down]').forEach((b) =>
      b.addEventListener('click', () => {
        const i = Number(b.dataset.clDown);
        if (i >= state.checklistDraft.length - 1) return;
        [state.checklistDraft[i], state.checklistDraft[i + 1]] = [state.checklistDraft[i + 1], state.checklistDraft[i]];
        renderChecklistEditor();
      })
    );
    box.querySelectorAll('[data-cl-del]').forEach((b) =>
      b.addEventListener('click', () => {
        state.checklistDraft.splice(Number(b.dataset.clDel), 1);
        renderChecklistEditor();
      })
    );
  }

  function bindScheduleTab() {
    $('add-timeline-btn')?.addEventListener('click', () => {
      state.timelineDraft.push({ date: 'Nova data', title: 'Nova etapa', desc: '' });
      renderTimelineEditor();
    });
    $('save-timeline-btn')?.addEventListener('click', async () => {
      try {
        await api('/api/admin/content/timeline_matricula', {
          method: 'PUT',
          body: JSON.stringify({ payload: state.timelineDraft.filter((x) => (x.title || '').trim()) }),
        });
        toast('Cronograma salvo com sucesso!');
        await loadDashboard();
      } catch (err) {
        toast(err.message, 'error');
      }
    });
    $('reset-timeline-btn')?.addEventListener('click', async () => {
      const ok = await askConfirm('Restaurar cronograma', 'Restaurar o cronograma oficial padrão do repositório?', 'Restaurar');
      if (!ok) return;
      try {
        await api('/api/admin/content/timeline_matricula/reset', { method: 'POST' });
        toast('Cronograma restaurado!');
        await loadDashboard();
      } catch (err) {
        toast(err.message, 'error');
      }
    });

    $('add-checklist-btn')?.addEventListener('click', () => {
      state.checklistDraft.push('Novo documento ou etapa obrigatória');
      renderChecklistEditor();
    });
    $('save-checklist-btn')?.addEventListener('click', async () => {
      try {
        const clean = state.checklistDraft.map((s) => String(s || '').trim()).filter(Boolean);
        await api('/api/admin/content/checklist_matricula', {
          method: 'PUT',
          body: JSON.stringify({ payload: clean }),
        });
        toast('Checklist salvo com sucesso!');
        await loadDashboard();
      } catch (err) {
        toast(err.message, 'error');
      }
    });
    $('reset-checklist-btn')?.addEventListener('click', async () => {
      const ok = await askConfirm('Restaurar checklist', 'Restaurar os 7 itens padrão do checklist?', 'Restaurar');
      if (!ok) return;
      try {
        await api('/api/admin/content/checklist_matricula/reset', { method: 'POST' });
        toast('Checklist restaurado!');
        await loadDashboard();
      } catch (err) {
        toast(err.message, 'error');
      }
    });
  }

  // --- Tab 4: Approved Students ---
  function resetStudentForm() {
    $('student-form')?.reset();
    if ($('stu-id')) $('stu-id').value = '';
    setText('stu-submit-btn', 'ADICIONAR APROVADO');
    $('stu-cancel-edit-btn')?.classList.add('hidden');
  }

  function renderStudents() {
    const box = $('admin-students-list');
    if (!box) return;
    const q = state.studentsSearch.toLowerCase();
    const filtered = state.students.filter((s) => {
      if (state.studentsCourseFilter !== 'all' && s.curso !== state.studentsCourseFilter) return false;
      if (state.studentsQuotaFilter !== 'all' && s.cota !== state.studentsQuotaFilter) return false;
      if (q && !`${s.nome} ${s.cota} ${s.colocacao}`.toLowerCase().includes(q)) return false;
      return true;
    });
    setText('admin-students-count', filtered.length);
    if (!filtered.length) {
      box.innerHTML = '<p class="muted-small">Nenhum estudante aprovado encontrado para este filtro.</p>';
      return;
    }

    box.innerHTML = filtered
      .map(
        (s) => `
        <div class="admin-row">
          <div style="flex:1;min-width:220px;">
            <strong>${esc(s.colocacao || '★')}</strong> ${esc(s.nome)}
            <span class="admin-inline-badges">
              ${badgeCurso(s.curso)}
              <span class="quota-badge q-${esc(s.cota)}">${esc(s.cota)}</span>
              ${s.escore ? `<span class="mono-mini">Escore: ${esc(s.escore)}</span>` : ''}
            </span>
          </div>
          <div class="admin-actions-inline">
            <button type="button" class="btn btn-sm btn-ghost-sm" data-edit-stu="${s.id}">Editar</button>
            <button type="button" class="btn btn-sm btn-danger" data-del-stu="${s.id}">Remover</button>
          </div>
        </div>
      `
      )
      .join('');

    box.querySelectorAll('[data-edit-stu]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const s = state.students.find((x) => String(x.id) === btn.dataset.editStu);
        if (!s) return;
        $('stu-id').value = s.id;
        $('stu-curso').value = s.curso || 'informatica';
        $('stu-nome').value = s.nome || '';
        $('stu-insc').value = '';
        $('stu-cota').value = s.cota || 'AC';
        $('stu-pos').value = s.colocacao || '';
        $('stu-escore').value = s.escore ? String(s.escore) : '';
        setText('stu-submit-btn', 'SALVAR APROVADO');
        $('stu-cancel-edit-btn')?.classList.remove('hidden');
        $('student-form')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      });
    });

    box.querySelectorAll('[data-del-stu]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const s = state.students.find((x) => String(x.id) === btn.dataset.delStu);
        const ok = await askConfirm('Remover aprovado', `Remover "${s?.nome || 'estudante'}" da lista oficial?`, 'Remover');
        if (!ok) return;
        try {
          await api(`/api/admin/students/${btn.dataset.delStu}`, { method: 'DELETE' });
          toast('Estudante removido.');
          await loadDashboard();
        } catch (err) {
          toast(err.message, 'error');
        }
      });
    });
  }

  function parseBulkStudents(raw, defaultCourse) {
    const trimmed = String(raw || '').trim();
    if (!trimmed) return [];
    if (trimmed.startsWith('[') || trimmed.startsWith('{')) {
      const parsed = JSON.parse(trimmed);
      const arr = Array.isArray(parsed) ? parsed : parsed.students || [];
      return arr
        .filter((r) => r && String(r.nome || '').trim().length >= 3)
        .map((r) => ({
          nome: String(r.nome).trim(),
          cota: String(r.cota || 'AC').trim().toUpperCase(),
          colocacao: String(r.colocacao || '').trim(),
          escore: Number(String(r.escore || 0).replace(',', '.')) || 0,
          curso: r.curso || defaultCourse,
          inscricao: r.inscricao || '',
          hash_name: r.hash_name,
          hash_full: r.hash_full,
        }));
    }
    return trimmed
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter(Boolean)
      .map((line) => {
        const sep = line.includes(';') ? ';' : line.includes('\t') ? '\t' : ',';
        const cols = line.split(sep).map((c) => c.trim());
        return {
          nome: cols[0] || '',
          cota: (cols[1] || 'AC').toUpperCase(),
          colocacao: cols[2] || '',
          escore: Number(String(cols[3] || 0).replace(',', '.')) || 0,
          curso: cols[4] ? (cols[4].toLowerCase().includes('gastro') ? 'gastronomia' : 'informatica') : defaultCourse,
          inscricao: cols[5] || '',
        };
      })
      .filter((r) => r.nome.length >= 3 && r.nome.toLowerCase() !== 'nome');
  }

  function bindStudentsTab() {
    $('stu-cancel-edit-btn')?.addEventListener('click', resetStudentForm);
    $('admin-students-search')?.addEventListener('input', (e) => {
      state.studentsSearch = e.target.value;
      renderStudents();
    });
    $('admin-students-filter')?.addEventListener('change', (e) => {
      state.studentsCourseFilter = e.target.value;
      renderStudents();
    });
    $('admin-students-quota-filter')?.addEventListener('change', (e) => {
      state.studentsQuotaFilter = e.target.value;
      renderStudents();
    });

    $('student-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const id = ($('stu-id')?.value || '').trim();
      const escoreRaw = String($('stu-escore')?.value || '').trim().replace(',', '.');
      const payload = {
        nome: ($('stu-nome')?.value || '').trim(),
        inscricao: ($('stu-insc')?.value || '').trim(),
        curso: $('stu-curso')?.value || 'informatica',
        cota: $('stu-cota')?.value || 'AC',
        colocacao: ($('stu-pos')?.value || '').trim(),
        escore: escoreRaw ? Math.max(0, Number(escoreRaw) || 0) : 0,
      };
      try {
        if (id) {
          await api(`/api/admin/students/${id}`, { method: 'PUT', body: JSON.stringify(payload) });
          toast('Aprovado atualizado!');
        } else {
          await api('/api/admin/students', { method: 'POST', body: JSON.stringify(payload) });
          toast('Aprovado adicionado!');
        }
        resetStudentForm();
        await loadDashboard();
      } catch (err) {
        toast(err.message, 'error');
      }
    });

    $('recalc-rankings-btn')?.addEventListener('click', async () => {
      const scope = $('admin-students-filter')?.value || 'all';
      const ok = await askConfirm(
        'Recalcular colocações',
        `Recalcular 1º, 2º, 3º... pelo maior escore (${scope === 'all' ? 'todos os cursos' : scope})?`,
        'Recalcular'
      );
      if (!ok) return;
      try {
        const res = await api('/api/admin/students/recalculate', {
          method: 'POST',
          body: JSON.stringify({ curso: scope }),
        });
        toast(`${res.updated} colocações recalculadas!`);
        await loadDashboard();
      } catch (err) {
        toast(err.message, 'error');
      }
    });

    $('export-students-csv-btn')?.addEventListener('click', () => {
      const header = ['colocacao', 'nome', 'curso', 'cota', 'escore', 'turno'].join(';');
      const rows = state.students.map((s) =>
        [s.colocacao, s.nome, s.curso, s.cota, s.escore, s.turno].map(csvCell).join(';')
      );
      downloadFile('aprovados-touros-2027.csv', [header, ...rows].join('\n'), 'text/csv;charset=utf-8');
      toast('CSV exportado!');
    });

    // Bulk import modal
    const modal = $('import-students-modal');
    const closeImport = () => modal?.classList.add('hidden');
    $('open-import-students-btn')?.addEventListener('click', () => {
      state.parsedImportRecords = [];
      $('import-raw').value = '';
      $('import-preview-box').classList.add('hidden');
      $('import-apply-btn').disabled = true;
      modal?.classList.remove('hidden');
    });
    $('import-close-btn')?.addEventListener('click', closeImport);
    $('import-cancel-btn')?.addEventListener('click', closeImport);
    $('import-preview-btn')?.addEventListener('click', () => {
      const box = $('import-preview-box');
      try {
        const records = parseBulkStudents($('import-raw').value, $('import-default-course').value);
        state.parsedImportRecords = records;
        if (!records.length) {
          box.innerHTML = 'Nenhum registro válido encontrado.';
          $('import-apply-btn').disabled = true;
        } else {
          const sample = records
            .slice(0, 5)
            .map((r) => `• ${esc(r.nome)} (${esc(r.curso)} • ${esc(r.cota)} • ${esc(r.escore)})`)
            .join('<br>');
          box.innerHTML = `<strong>${records.length} aprovados prontos para importar:</strong><br>${sample}${records.length > 5 ? `<br>… e mais ${records.length - 5}` : ''}`;
          $('import-apply-btn').disabled = false;
        }
        box.classList.remove('hidden');
      } catch (err) {
        box.textContent = `Erro ao ler dados: ${err.message}`;
        box.classList.remove('hidden');
        $('import-apply-btn').disabled = true;
      }
    });
    $('import-apply-btn')?.addEventListener('click', async () => {
      const mode = $('import-mode').value;
      const curso_scope = $('import-default-course').value;
      if (mode === 'replace_all') {
        const ok = await askConfirm('Substituir toda a lista', 'Isso apagará todos os aprovados atuais e substituirá pelos novos. Continuar?', 'Substituir tudo');
        if (!ok) return;
      }
      try {
        const res = await api('/api/admin/students/import', {
          method: 'POST',
          body: JSON.stringify({ records: state.parsedImportRecords, mode, curso_scope }),
        });
        toast(`${res.imported} aprovados importados!`);
        closeImport();
        await loadDashboard();
      } catch (err) {
        toast(err.message, 'error');
      }
    });
  }

  // --- Tab 5: Profiles / Mural ---
  function renderProfiles() {
    const box = $('admin-profiles-list');
    if (!box) return;
    const q = state.profilesSearch.toLowerCase();
    const filtered = state.profiles.filter((p) => {
      if (state.profilesCourseFilter !== 'all' && p.curso !== state.profilesCourseFilter) return false;
      if (state.profilesStatusFilter === 'approved' && !p.approved) return false;
      if (state.profilesStatusFilter === 'hidden' && p.approved) return false;
      if (q && !`${p.nome} ${p.apelido} ${p.cidade} ${p.personalidade} ${p.recado}`.toLowerCase().includes(q)) return false;
      return true;
    });
    setText('admin-profiles-count', filtered.length);
    if (!filtered.length) {
      box.innerHTML = '<p class="muted-small">Nenhuma apresentação encontrada para este filtro.</p>';
      return;
    }

    box.innerHTML = filtered
      .map(
        (p) => `
        <div class="admin-row">
          <div style="flex:1;min-width:220px;">
            <div class="admin-row-title">
              <strong>${esc(p.nome)}</strong>
              ${badgeCurso(p.curso)}
              ${p.personalidade ? `<span class="mono-mini">(${esc(p.personalidade)})</span>` : ''}
              ${!p.approved ? '<span class="mono-mini" style="color:#FF4D94;">[OCULTO]</span>' : ''}
            </div>
            <p class="muted-small">${esc([p.apelido, p.cidade, p.area_interesse].filter(Boolean).join(' • '))}</p>
            ${p.expectativa ? `<p class="muted-small"><strong>Expectativa:</strong> ${esc(p.expectativa)}</p>` : ''}
            ${p.recado ? `<p class="muted-small" style="color:#fff;">“${esc(p.recado)}”</p>` : ''}
          </div>
          <div class="admin-actions-inline">
            <button type="button" class="btn btn-sm btn-ghost-sm" data-edit-prof="${p.id}">Editar</button>
            <button type="button" class="btn btn-sm ${p.approved ? 'btn-muted' : 'btn-gold'}" data-toggle-prof="${p.id}" data-next="${!p.approved}">
              ${p.approved ? 'Ocultar' : 'Aprovar'}
            </button>
            <button type="button" class="btn btn-sm btn-danger" data-del-prof="${p.id}">Excluir</button>
          </div>
        </div>
      `
      )
      .join('');

    box.querySelectorAll('[data-edit-prof]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const p = state.profiles.find((x) => String(x.id) === btn.dataset.editProf);
        if (!p) return;
        $('prof-edit-id').value = p.id;
        $('prof-edit-nome').value = p.nome || '';
        $('prof-edit-apelido').value = p.apelido || '';
        $('prof-edit-cidade').value = p.cidade || '';
        $('prof-edit-curso').value = p.curso || 'informatica';
        $('prof-edit-area').value = p.area_interesse || '';
        $('prof-edit-expectativa').value = p.expectativa || '';
        $('prof-edit-recado').value = p.recado || '';
        $('prof-edit-approved').checked = !!p.approved;
        $('profile-edit-form')?.classList.remove('hidden');
        $('profile-edit-form')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      });
    });

    box.querySelectorAll('[data-toggle-prof]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        try {
          await api(`/api/admin/profiles/${btn.dataset.toggleProf}`, {
            method: 'PATCH',
            body: JSON.stringify({ approved: btn.dataset.next === 'true' }),
          });
          toast(btn.dataset.next === 'true' ? 'Perfil publicado!' : 'Perfil ocultado.');
          await loadDashboard();
        } catch (err) {
          toast(err.message, 'error');
        }
      });
    });

    box.querySelectorAll('[data-del-prof]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const ok = await askConfirm('Excluir perfil', 'Excluir esta apresentação do mural permanentemente?', 'Excluir');
        if (!ok) return;
        try {
          await api(`/api/admin/profiles/${btn.dataset.delProf}`, { method: 'DELETE' });
          toast('Perfil excluído.');
          await loadDashboard();
        } catch (err) {
          toast(err.message, 'error');
        }
      });
    });
  }

  function bindProfilesTab() {
    $('admin-profiles-search')?.addEventListener('input', (e) => {
      state.profilesSearch = e.target.value;
      renderProfiles();
    });
    $('admin-profiles-filter')?.addEventListener('change', (e) => {
      state.profilesCourseFilter = e.target.value;
      renderProfiles();
    });
    $('admin-profiles-status-filter')?.addEventListener('change', (e) => {
      state.profilesStatusFilter = e.target.value;
      renderProfiles();
    });
    $('prof-edit-cancel-btn')?.addEventListener('click', () => {
      $('profile-edit-form')?.classList.add('hidden');
    });
    $('profile-edit-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const id = $('prof-edit-id').value;
      try {
        await api(`/api/admin/profiles/${id}`, {
          method: 'PUT',
          body: JSON.stringify({
            nome: $('prof-edit-nome').value,
            apelido: $('prof-edit-apelido').value,
            cidade: $('prof-edit-cidade').value,
            curso: $('prof-edit-curso').value,
            area_interesse: $('prof-edit-area').value,
            expectativa: $('prof-edit-expectativa').value,
            recado: $('prof-edit-recado').value,
            approved: $('prof-edit-approved').checked,
          }),
        });
        $('profile-edit-form')?.classList.add('hidden');
        toast('Perfil atualizado!');
        await loadDashboard();
      } catch (err) {
        toast(err.message, 'error');
      }
    });
    $('approve-all-profiles-btn')?.addEventListener('click', async () => {
      try {
        const res = await api('/api/admin/profiles/approve-all', { method: 'POST' });
        toast(`${res.approvedCount} perfis aprovados em lote!`);
        await loadDashboard();
      } catch (err) {
        toast(err.message, 'error');
      }
    });
    $('export-profiles-csv-btn')?.addEventListener('click', () => {
      const header = ['id', 'nome', 'apelido', 'cidade', 'curso', 'area_interesse', 'personalidade', 'expectativa', 'recado', 'approved'].join(';');
      const rows = state.profiles.map((p) =>
        [p.id, p.nome, p.apelido, p.cidade, p.curso, p.area_interesse, p.personalidade, p.expectativa, p.recado, p.approved].map(csvCell).join(';')
      );
      downloadFile('mural-calouros-touros-2027.csv', [header, ...rows].join('\n'), 'text/csv;charset=utf-8');
      toast('CSV do mural exportado!');
    });
  }

  // --- Tab 6: Courses & Curriculum ---
  function loadCourseEditor(cursoKey) {
    state.courseEditorKey = cursoKey;
    const doc = state.contentDocs[`course_${cursoKey}`] || {};
    $('ce-label').value = doc.label || '';
    $('ce-shortLabel').value = doc.shortLabel || '';
    $('ce-turno').value = doc.turno || 'Matutino';
    $('ce-hero_kicker').value = doc.hero_kicker || '';
    $('ce-hero_title').value = doc.hero_title || '';
    $('ce-hero_subtitle').value = doc.hero_subtitle || '';
    $('ce-card_desc').value = doc.card_desc || '';
    $('ce-banner_desc').value = doc.banner_desc || '';

    const areas = (doc.areas_interesse || []).map((a) =>
      typeof a === 'string' ? `${a} | ${a}` : `${a.value || ''} | ${a.label || a.value || ''}`
    );
    $('ce-areas-editor').value = areas.join('\n');

    const yBox = $('ce-years-editor');
    const years = doc.course_years || {};
    yBox.innerHTML = ['1', '2', '3', '4']
      .map((y) => {
        const yd = years[y] || { title: `${y}º Ano`, desc: '', subjects: [] };
        return `
          <div class="admin-item-editor" data-year-block="${y}">
            <strong>${y}º Ano</strong>
            <div class="field-group">
              <label>Título</label>
              <input type="text" data-y-title="${y}" value="${esc(yd.title || '')}" />
            </div>
            <div class="field-group">
              <label>Descrição</label>
              <textarea rows="2" data-y-desc="${y}">${esc(yd.desc || '')}</textarea>
            </div>
            <div class="field-group">
              <label>Disciplinas (1 por linha)</label>
              <textarea rows="3" data-y-subs="${y}">${esc((yd.subjects || []).join('\n'))}</textarea>
            </div>
          </div>
        `;
      })
      .join('');
  }

  function bindCourseEditorTab() {
    $('course-editor-select')?.addEventListener('change', (e) => loadCourseEditor(e.target.value));
    $('reset-course-doc-btn')?.addEventListener('click', async () => {
      const k = state.courseEditorKey;
      const ok = await askConfirm('Restaurar curso', `Restaurar textos, trilha, oráculo e quiz de ${k} para o padrão original?`, 'Restaurar');
      if (!ok) return;
      try {
        await api(`/api/admin/content/course_${k}/reset`, { method: 'POST' });
        toast('Curso restaurado ao padrão!');
        await loadDashboard();
      } catch (err) {
        toast(err.message, 'error');
      }
    });
    $('course-editor-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const k = state.courseEditorKey;
      const doc = JSON.parse(JSON.stringify(state.contentDocs[`course_${k}`] || {}));
      doc.label = $('ce-label').value.trim();
      doc.shortLabel = $('ce-shortLabel').value.trim();
      doc.turno = $('ce-turno').value.trim();
      doc.hero_kicker = $('ce-hero_kicker').value.trim();
      doc.hero_title = $('ce-hero_title').value.trim();
      doc.hero_subtitle = $('ce-hero_subtitle').value.trim();
      doc.card_desc = $('ce-card_desc').value.trim();
      doc.banner_desc = $('ce-banner_desc').value.trim();
      doc.areas_interesse = ($('ce-areas-editor').value || '')
        .split('\n')
        .map((l) => l.trim())
        .filter(Boolean)
        .map((line) => {
          const [v, lbl] = line.split('|').map((s) => s.trim());
          return { value: v, label: lbl || v };
        });

      const years = {};
      ['1', '2', '3', '4'].forEach((y) => {
        years[y] = {
          title: document.querySelector(`[data-y-title="${y}"]`)?.value.trim() || `${y}º Ano`,
          desc: document.querySelector(`[data-y-desc="${y}"]`)?.value.trim() || '',
          subjects: (document.querySelector(`[data-y-subs="${y}"]`)?.value || '')
            .split('\n')
            .map((s) => s.trim())
            .filter(Boolean),
        };
      });
      doc.course_years = years;

      try {
        await api(`/api/admin/content/course_${k}`, { method: 'PUT', body: JSON.stringify({ payload: doc }) });
        toast('Dados e trilha do curso salvos!');
        await loadDashboard();
      } catch (err) {
        toast(err.message, 'error');
      }
    });
  }

  // --- Tab 7: Oracles, Quiz Questions & Archetypes ---
  function loadOracleEditor(cursoKey) {
    state.oracleCourseKey = cursoKey;
    const doc = state.contentDocs[`course_${cursoKey}`] || {};
    const oracle = doc.oracle || {};
    $('or-name').value = oracle.name || '';
    $('or-badge').value = oracle.badge || '';
    $('or-intro').value = oracle.intro_default || oracle.intro || '';
    $('or-thinking').value = oracle.thinking_speech || oracle.moods?.thinking || '';
    $('or-reveal').value = oracle.reveal_speech || oracle.moods?.reveal || '';
    $('or-cta-badge').value = oracle.cta_badge || '';
    $('or-cta-title').value = oracle.cta_title || '';
    $('or-cta-desc').value = oracle.cta_desc || '';

    state.oracleQuestionsDraft = JSON.parse(JSON.stringify(doc.psych_questions || []));
    state.oracleArchetypesDraft = JSON.parse(JSON.stringify(doc.personalities || {}));
    state.oracleVectorsDraft = JSON.parse(JSON.stringify(doc.archetype_vectors || {}));

    renderOracleQuestions();
    renderOracleArchetypes();
  }

  function renderOracleQuestions() {
    setText('oracle-q-count', state.oracleQuestionsDraft.length);
    const box = $('oracle-questions-list');
    if (!box) return;
    box.innerHTML = state.oracleQuestionsDraft
      .map(
        (q, idx) => `
        <details class="admin-accordion" ${idx === 0 ? 'open' : ''}>
          <summary><strong>P${idx + 1}:</strong> ${esc(q.facet || 'Faceta')} — ${esc((q.prompt || '').slice(0, 72))}</summary>
          <div class="admin-accordion-body" data-qi="${idx}">
            <div class="form-row-2">
              <div class="field-group">
                <label>ID interno</label>
                <input type="text" data-qf="id" value="${esc(q.id || `q${idx + 1}`)}" />
              </div>
              <div class="field-group">
                <label>Faceta / Tema</label>
                <input type="text" data-qf="facet" value="${esc(q.facet || '')}" />
              </div>
            </div>
            <div class="field-group">
              <label>Fala introdutória do Oráculo</label>
              <input type="text" data-qf="oracle_intro" value="${esc(q.oracle_intro || '')}" />
            </div>
            <div class="field-group">
              <label>Pergunta</label>
              <textarea rows="2" data-qf="prompt">${esc(q.prompt || '')}</textarea>
            </div>
            <div class="admin-form-stack">
              <span class="mono-mini">OPÇÕES &amp; PESOS (JSON)</span>
              ${(q.options || [])
                .map(
                  (opt, oi) => `
                  <div class="form-row-2" data-oi="${oi}">
                    <input type="text" data-of="label" value="${esc(opt.label || '')}" placeholder="Texto da alternativa (${esc(opt.id)})" />
                    <input type="text" data-of="weights" value='${esc(JSON.stringify(opt.weights || {}))}' placeholder='{"abertura":15}' />
                  </div>
                `
                )
                .join('')}
            </div>
            <div class="admin-actions-inline" style="margin-top:8px;">
              <button type="button" class="btn btn-sm btn-ghost-sm" data-q-up="${idx}" ${idx === 0 ? 'disabled' : ''}>↑ Subir</button>
              <button type="button" class="btn btn-sm btn-ghost-sm" data-q-down="${idx}" ${idx === state.oracleQuestionsDraft.length - 1 ? 'disabled' : ''}>↓ Descer</button>
              <button type="button" class="btn btn-sm btn-danger" data-q-del="${idx}">Excluir pergunta</button>
            </div>
          </div>
        </details>
      `
      )
      .join('');

    box.querySelectorAll('[data-qf]').forEach((el) => {
      el.addEventListener('input', () => {
        const qi = Number(el.closest('[data-qi]').dataset.qi);
        state.oracleQuestionsDraft[qi][el.dataset.qf] = el.value;
      });
    });
    box.querySelectorAll('[data-of="label"]').forEach((el) => {
      el.addEventListener('input', () => {
        const qi = Number(el.closest('[data-qi]').dataset.qi);
        const oi = Number(el.closest('[data-oi]').dataset.oi);
        state.oracleQuestionsDraft[qi].options[oi].label = el.value;
      });
    });
    box.querySelectorAll('[data-of="weights"]').forEach((el) => {
      el.addEventListener('change', () => {
        const qi = Number(el.closest('[data-qi]').dataset.qi);
        const oi = Number(el.closest('[data-oi]').dataset.oi);
        try {
          state.oracleQuestionsDraft[qi].options[oi].weights = JSON.parse(el.value || '{}');
          el.style.borderColor = '';
        } catch {
          el.style.borderColor = '#FF3B5C';
          toast('JSON de pesos inválido nesta alternativa.', 'error');
        }
      });
    });
    box.querySelectorAll('[data-q-up]').forEach((b) =>
      b.addEventListener('click', () => {
        const i = Number(b.dataset.qUp);
        if (i <= 0) return;
        [state.oracleQuestionsDraft[i - 1], state.oracleQuestionsDraft[i]] = [state.oracleQuestionsDraft[i], state.oracleQuestionsDraft[i - 1]];
        renderOracleQuestions();
      })
    );
    box.querySelectorAll('[data-q-down]').forEach((b) =>
      b.addEventListener('click', () => {
        const i = Number(b.dataset.qDown);
        if (i >= state.oracleQuestionsDraft.length - 1) return;
        [state.oracleQuestionsDraft[i], state.oracleQuestionsDraft[i + 1]] = [state.oracleQuestionsDraft[i + 1], state.oracleQuestionsDraft[i]];
        renderOracleQuestions();
      })
    );
    box.querySelectorAll('[data-q-del]').forEach((b) =>
      b.addEventListener('click', () => {
        if (state.oracleQuestionsDraft.length <= 1) {
          toast('O quiz precisa ter pelo menos 1 pergunta.', 'error');
          return;
        }
        state.oracleQuestionsDraft.splice(Number(b.dataset.qDel), 1);
        renderOracleQuestions();
      })
    );
  }

  function renderOracleArchetypes() {
    const entries = Object.entries(state.oracleArchetypesDraft);
    setText('oracle-a-count', entries.length);
    const box = $('oracle-archetypes-list');
    if (!box) return;
    box.innerHTML = entries
      .map(
        ([key, a], idx) => `
        <details class="admin-accordion" ${idx === 0 ? 'open' : ''}>
          <summary><strong>${esc(a.title || key)}</strong> <span class="mono-mini">(${esc(key)})</span></summary>
          <div class="admin-accordion-body" data-ak="${esc(key)}">
            <div class="form-row-3">
              <div class="field-group"><label>Título</label><input type="text" data-af="title" value="${esc(a.title || '')}" /></div>
              <div class="field-group"><label>Nome curto</label><input type="text" data-af="short" value="${esc(a.short || '')}" /></div>
              <div class="field-group"><label>Código / Selo</label><input type="text" data-af="code" value="${esc(a.code || '')}" /></div>
            </div>
            <div class="field-group"><label>Tagline</label><input type="text" data-af="tagline" value="${esc(a.tagline || '')}" /></div>
            <div class="field-group"><label>✦ Luz</label><textarea rows="2" data-af="luz">${esc(a.luz || '')}</textarea></div>
            <div class="field-group"><label>⚑ Sombra</label><textarea rows="2" data-af="sombra">${esc(a.sombra || '')}</textarea></div>
            <div class="field-group"><label>◈ Conselho do Oráculo</label><textarea rows="2" data-af="conselho">${esc(a.conselho || '')}</textarea></div>
            <div class="form-row-2">
              <div class="field-group"><label>Traços (separados por vírgula)</label><input type="text" data-af="traits" value="${esc((a.traits || []).join(', '))}" /></div>
              <div class="field-group"><label>Vetor psicométrico (JSON 6D)</label><input type="text" data-af="vector" value='${esc(JSON.stringify(state.oracleVectorsDraft[key] || {}))}' /></div>
            </div>
          </div>
        </details>
      `
      )
      .join('');

    box.querySelectorAll('[data-af]').forEach((el) => {
      el.addEventListener('input', () => {
        const ak = el.closest('[data-ak]').dataset.ak;
        const field = el.dataset.af;
        if (field === 'traits') {
          state.oracleArchetypesDraft[ak].traits = el.value.split(',').map((s) => s.trim()).filter(Boolean);
        } else if (field === 'vector') {
          try {
            state.oracleVectorsDraft[ak] = JSON.parse(el.value || '{}');
            el.style.borderColor = '';
          } catch {
            el.style.borderColor = '#FF3B5C';
          }
        } else {
          state.oracleArchetypesDraft[ak][field] = el.value;
        }
      });
    });
  }

  function bindOracleTab() {
    $('oracle-course-select')?.addEventListener('change', (e) => loadOracleEditor(e.target.value));
    document.querySelectorAll('[data-oracle-subtab]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const key = btn.dataset.oracleSubtab;
        document.querySelectorAll('[data-oracle-subtab]').forEach((b) => b.classList.toggle('active', b === btn));
        document.querySelectorAll('[data-oracle-panel]').forEach((p) => p.classList.toggle('hidden', p.dataset.oraclePanel !== key));
      });
    });

    $('reset-oracle-doc-btn')?.addEventListener('click', async () => {
      const k = state.oracleCourseKey;
      const ok = await askConfirm('Restaurar Oráculo & Quiz', `Restaurar falas, perguntas e arquétipos de ${k}?`, 'Restaurar');
      if (!ok) return;
      try {
        await api(`/api/admin/content/course_${k}/reset`, { method: 'POST' });
        toast('Oráculo e Quiz restaurados!');
        await loadDashboard();
      } catch (err) {
        toast(err.message, 'error');
      }
    });

    $('oracle-meta-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const k = state.oracleCourseKey;
      const doc = JSON.parse(JSON.stringify(state.contentDocs[`course_${k}`] || {}));
      doc.oracle = {
        ...(doc.oracle || {}),
        name: $('or-name').value.trim(),
        badge: $('or-badge').value.trim(),
        intro: $('or-intro').value.trim(),
        intro_default: $('or-intro').value.trim(),
        thinking_speech: $('or-thinking').value.trim(),
        reveal_speech: $('or-reveal').value.trim(),
        cta_badge: $('or-cta-badge').value.trim(),
        cta_title: $('or-cta-title').value.trim(),
        cta_desc: $('or-cta-desc').value.trim(),
      };
      try {
        await api(`/api/admin/content/course_${k}`, { method: 'PUT', body: JSON.stringify({ payload: doc }) });
        toast('Falas do Oráculo salvas!');
        await loadDashboard();
      } catch (err) {
        toast(err.message, 'error');
      }
    });

    $('add-question-btn')?.addEventListener('click', () => {
      const nextNum = state.oracleQuestionsDraft.length + 1;
      state.oracleQuestionsDraft.push({
        id: `q${nextNum}`,
        facet: 'Nova Faceta',
        oracle_intro: 'Agora quero ouvir como você age aqui...',
        prompt: 'Escreva a nova pergunta aqui.',
        options: [
          { id: 'a', label: 'Opção A', weights: { abertura: 15 } },
          { id: 'b', label: 'Opção B', weights: { conscienciosidade: 15 } },
          { id: 'c', label: 'Opção C', weights: { extroversao: 15 } },
          { id: 'd', label: 'Opção D', weights: { amabilidade: 15 } },
          { id: 'e', label: 'Opção E', weights: { analise: 15 } },
        ],
      });
      renderOracleQuestions();
    });

    $('save-questions-btn')?.addEventListener('click', async () => {
      const k = state.oracleCourseKey;
      const doc = JSON.parse(JSON.stringify(state.contentDocs[`course_${k}`] || {}));
      doc.psych_questions = state.oracleQuestionsDraft;
      try {
        await api(`/api/admin/content/course_${k}`, { method: 'PUT', body: JSON.stringify({ payload: doc }) });
        toast('Perguntas e pesos salvos! O motor do quiz já está atualizado.');
        await loadDashboard();
      } catch (err) {
        toast(err.message, 'error');
      }
    });

    $('save-archetypes-btn')?.addEventListener('click', async () => {
      const k = state.oracleCourseKey;
      const doc = JSON.parse(JSON.stringify(state.contentDocs[`course_${k}`] || {}));
      doc.personalities = state.oracleArchetypesDraft;
      doc.archetype_vectors = state.oracleVectorsDraft;
      try {
        await api(`/api/admin/content/course_${k}`, { method: 'PUT', body: JSON.stringify({ payload: doc }) });
        toast('Arquétipos salvos!');
        await loadDashboard();
      } catch (err) {
        toast(err.message, 'error');
      }
    });
  }

  // --- Tab 8: Commission / Rede de Apoio + Photo Cropper ---
  function resetCommissionForm() {
    $('commission-form')?.reset();
    if ($('comm-id')) $('comm-id').value = '';
    if ($('comm-photo-url')) $('comm-photo-url').value = '';
    if ($('comm-order')) $('comm-order').value = '10';
    setText('comm-submit-btn', 'ADICIONAR À REDE DE APOIO');
    $('comm-cancel-edit-btn')?.classList.add('hidden');
  }

  function drawCropCanvas() {
    const cropCanvas = $('crop-canvas');
    if (!cropCanvas || !cropState.img) return;
    const ctx = cropCanvas.getContext('2d');
    const size = cropCanvas.width || 400;
    const grad = ctx.createLinearGradient(0, 0, size, size);
    grad.addColorStop(0, '#25152B');
    grad.addColorStop(1, '#120914');
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, size, size);

    const scale = cropState.baseCoverScale * cropState.zoom;
    const drawW = cropState.img.width * scale;
    const drawH = cropState.img.height * scale;
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(cropState.img, (size - drawW) / 2 + cropState.offsetX, (size - drawH) / 2 + cropState.offsetY, drawW, drawH);
    setText('crop-zoom-value', `${Math.round(cropState.zoom * 100)}%`);
    const range = $('crop-zoom-range');
    if (range) range.value = String(cropState.zoom);
  }

  function setCropZoom(z) {
    cropState.zoom = Math.max(0.4, Math.min(3.0, Number(z) || 1));
    drawCropCanvas();
  }

  function openPhotoCropper(m, src) {
    const modal = $('photo-crop-modal');
    const canvas = $('crop-canvas');
    if (!modal || !canvas) return;
    const img = new Image();
    img.crossOrigin = 'anonymous';
    img.onload = () => {
      const size = canvas.width || 400;
      cropState.memberId = m.id;
      cropState.nome = m.nome || '';
      cropState.cargo = m.cargo || '';
      cropState.curso = m.curso || 'geral';
      cropState.sortOrder = Number(m.sort_order) || 99;
      cropState.img = img;
      cropState.baseCoverScale = Math.max(size / img.width, size / img.height);
      cropState.baseContainScale = Math.min(size / img.width, size / img.height);
      cropState.zoom = 1;
      cropState.offsetX = 0;
      cropState.offsetY = 0;
      setText('crop-member-name', cropState.nome || 'Integrante');
      modal.classList.remove('hidden');
      drawCropCanvas();
    };
    img.onerror = () => toast('Não foi possível carregar a imagem.', 'error');
    img.src = src;
  }

  function closePhotoCropper() {
    $('photo-crop-modal')?.classList.add('hidden');
    cropState.img = null;
  }

  function bindPhotoCropModal() {
    const stage = $('crop-stage');
    const canvas = $('crop-canvas');
    stage?.addEventListener('pointerdown', (e) => {
      if (!cropState.img) return;
      cropState.dragging = true;
      cropState.lastX = e.clientX;
      cropState.lastY = e.clientY;
      stage.setPointerCapture?.(e.pointerId);
    });
    stage?.addEventListener('pointermove', (e) => {
      if (!cropState.dragging) return;
      const rect = stage.getBoundingClientRect();
      const ratio = (canvas.width || 400) / (rect.width || 280);
      cropState.offsetX += (e.clientX - cropState.lastX) * ratio;
      cropState.offsetY += (e.clientY - cropState.lastY) * ratio;
      cropState.lastX = e.clientX;
      cropState.lastY = e.clientY;
      drawCropCanvas();
    });
    const stop = () => (cropState.dragging = false);
    stage?.addEventListener('pointerup', stop);
    stage?.addEventListener('pointercancel', stop);
    stage?.addEventListener(
      'wheel',
      (e) => {
        if (!cropState.img) return;
        e.preventDefault();
        setCropZoom(cropState.zoom + (e.deltaY < 0 ? 0.08 : -0.08));
      },
      { passive: false }
    );
    $('crop-zoom-range')?.addEventListener('input', (e) => setCropZoom(parseFloat(e.target.value)));
    $('crop-zoom-in')?.addEventListener('click', () => setCropZoom(cropState.zoom + 0.1));
    $('crop-zoom-out')?.addEventListener('click', () => setCropZoom(cropState.zoom - 0.1));
    $('crop-fit-cover')?.addEventListener('click', () => {
      cropState.offsetX = 0;
      cropState.offsetY = 0;
      setCropZoom(1);
    });
    $('crop-fit-contain')?.addEventListener('click', () => {
      cropState.offsetX = 0;
      cropState.offsetY = 0;
      setCropZoom(cropState.baseContainScale / (cropState.baseCoverScale || 1));
    });
    $('crop-center-btn')?.addEventListener('click', () => {
      cropState.offsetX = 0;
      cropState.offsetY = 0;
      drawCropCanvas();
    });
    $('crop-close-btn')?.addEventListener('click', closePhotoCropper);
    $('crop-cancel-btn')?.addEventListener('click', closePhotoCropper);
    $('crop-save-btn')?.addEventListener('click', async () => {
      if (!cropState.memberId) return;
      try {
        await api(`/api/admin/commission/${cropState.memberId}`, {
          method: 'PUT',
          body: JSON.stringify({
            nome: cropState.nome,
            cargo: cropState.cargo,
            curso: cropState.curso,
            sort_order: cropState.sortOrder,
            photo_url: canvas.toDataURL('image/jpeg', 0.88),
          }),
        });
        closePhotoCropper();
        toast('Foto salva!');
        await loadDashboard();
      } catch (err) {
        toast(err.message, 'error');
      }
    });
  }

  function renderCommission() {
    const box = $('admin-commission-list');
    setText('admin-commission-count', state.commission.length);
    if (!box) return;
    if (!state.commission.length) {
      box.innerHTML = '<p class="muted-small">Nenhum integrante cadastrado na Rede de Apoio.</p>';
      return;
    }

    box.innerHTML = state.commission
      .map(
        (m) => `
        <div class="admin-row" style="align-items:center;">
          <div style="display:flex;align-items:center;gap:12px;flex:1;min-width:220px;">
            ${
              m.photo_url
                ? `<img src="${esc(m.photo_url)}" alt="${esc(m.nome)}" class="admin-thumb" />`
                : `<div class="admin-thumb-empty">FOTO</div>`
            }
            <div>
              <div class="admin-row-title">
                <strong>${esc(m.nome)}</strong>
                ${badgeCurso(m.curso)}
                <span class="mono-mini">#${esc(m.sort_order)}</span>
              </div>
              <div class="muted-small">${esc(m.cargo)}</div>
            </div>
          </div>
          <div class="admin-actions-inline">
            <button type="button" class="btn btn-sm btn-ghost-sm" data-edit-comm="${m.id}">Editar</button>
            ${m.photo_url ? `<button type="button" class="btn btn-sm btn-ghost-sm" data-adjust-comm="${m.id}">Ajustar</button>` : ''}
            ${m.photo_url ? `<button type="button" class="btn btn-sm btn-muted" data-clear-photo-comm="${m.id}">Sem foto</button>` : ''}
            <label class="btn btn-sm btn-gold" style="cursor:pointer;">
              ${m.photo_url ? 'Trocar Foto' : 'Enviar Foto'}
              <input type="file" accept="image/*" style="display:none;" data-upload-comm="${m.id}" />
            </label>
            <button type="button" class="btn btn-sm btn-danger" data-del-comm="${m.id}">Remover</button>
          </div>
        </div>
      `
      )
      .join('');

    box.querySelectorAll('[data-edit-comm]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const m = state.commission.find((x) => String(x.id) === btn.dataset.editComm);
        if (!m) return;
        $('comm-id').value = m.id;
        $('comm-nome').value = m.nome || '';
        $('comm-cargo').value = m.cargo || '';
        $('comm-curso').value = m.curso || 'geral';
        $('comm-order').value = m.sort_order ?? 10;
        $('comm-photo-url').value = m.photo_url || '';
        setText('comm-submit-btn', 'SALVAR INTEGRANTE');
        $('comm-cancel-edit-btn')?.classList.remove('hidden');
        $('commission-form')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      });
    });
    box.querySelectorAll('[data-adjust-comm]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const m = state.commission.find((x) => String(x.id) === btn.dataset.adjustComm);
        if (m?.photo_url) openPhotoCropper(m, m.photo_url);
      });
    });
    box.querySelectorAll('[data-clear-photo-comm]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const m = state.commission.find((x) => String(x.id) === btn.dataset.clearPhotoComm);
        if (!m) return;
        try {
          await api(`/api/admin/commission/${m.id}`, {
            method: 'PUT',
            body: JSON.stringify({ nome: m.nome, cargo: m.cargo, curso: m.curso, sort_order: m.sort_order, photo_url: '' }),
          });
          toast('Foto removida.');
          await loadDashboard();
        } catch (err) {
          toast(err.message, 'error');
        }
      });
    });
    box.querySelectorAll('[data-upload-comm]').forEach((input) => {
      input.addEventListener('change', async () => {
        const file = input.files?.[0];
        if (!file) return;
        const m = state.commission.find((x) => String(x.id) === input.dataset.uploadComm);
        if (!m) return;
        const src = await readFileAsDataUrl(file);
        input.value = '';
        openPhotoCropper(m, src);
      });
    });
    box.querySelectorAll('[data-del-comm]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const ok = await askConfirm('Remover integrante', 'Remover este integrante da Rede de Apoio?', 'Remover');
        if (!ok) return;
        try {
          await api(`/api/admin/commission/${btn.dataset.delComm}`, { method: 'DELETE' });
          toast('Integrante removido.');
          await loadDashboard();
        } catch (err) {
          toast(err.message, 'error');
        }
      });
    });
  }

  function bindCommissionForm() {
    $('comm-cancel-edit-btn')?.addEventListener('click', resetCommissionForm);
    $('commission-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const id = ($('comm-id')?.value || '').trim();
      const payload = {
        nome: ($('comm-nome')?.value || '').trim(),
        cargo: ($('comm-cargo')?.value || '').trim(),
        curso: $('comm-curso')?.value || 'geral',
        sort_order: Number($('comm-order')?.value) || 99,
        photo_url: ($('comm-photo-url')?.value || '').trim(),
      };
      try {
        if (id) {
          await api(`/api/admin/commission/${id}`, { method: 'PUT', body: JSON.stringify(payload) });
          toast('Integrante atualizado!');
        } else {
          await api('/api/admin/commission', { method: 'POST', body: JSON.stringify(payload) });
          toast('Integrante adicionado!');
        }
        resetCommissionForm();
        await loadDashboard();
      } catch (err) {
        toast(err.message, 'error');
      }
    });
  }

  // --- Tab 9: FAQ ---
  function resetFaqForm() {
    $('faq-form')?.reset();
    if ($('faq-id')) $('faq-id').value = '';
    if ($('faq-order')) $('faq-order').value = '10';
    setText('faq-submit-btn', 'ADICIONAR AO FAQ');
    $('faq-cancel-edit-btn')?.classList.add('hidden');
  }

  function renderFaq() {
    const box = $('admin-faq-list');
    if (!box) return;
    const q = state.faqSearch.toLowerCase();
    const filtered = state.faq.filter((item) => {
      if (state.faqFilter !== 'all' && item.curso !== state.faqFilter) return false;
      if (q && !`${item.question} ${item.answer}`.toLowerCase().includes(q)) return false;
      return true;
    });
    setText('admin-faq-count', filtered.length);
    if (!filtered.length) {
      box.innerHTML = '<p class="muted-small">Nenhuma dúvida cadastrada para este filtro.</p>';
      return;
    }

    box.innerHTML = filtered
      .map(
        (item) => `
        <div class="admin-row">
          <div style="flex:1;min-width:220px;">
            <div class="admin-row-title">
              <strong>${esc(item.question)}</strong>
              ${badgeCurso(item.curso)}
              <span class="mono-mini">#${esc(item.sort_order)}</span>
            </div>
            <p class="muted-small" style="margin-top:4px;">${esc(item.answer)}</p>
          </div>
          <div class="admin-actions-inline">
            <button type="button" class="btn btn-sm btn-ghost-sm" data-edit-faq="${item.id}">Editar</button>
            <button type="button" class="btn btn-sm btn-danger" data-del-faq="${item.id}">Excluir</button>
          </div>
        </div>
      `
      )
      .join('');

    box.querySelectorAll('[data-edit-faq]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const f = state.faq.find((x) => String(x.id) === btn.dataset.editFaq);
        if (!f) return;
        $('faq-id').value = f.id;
        $('faq-curso').value = f.curso || 'geral';
        $('faq-q').value = f.question || '';
        $('faq-a').value = f.answer || '';
        $('faq-order').value = f.sort_order ?? 0;
        setText('faq-submit-btn', 'SALVAR PERGUNTA');
        $('faq-cancel-edit-btn')?.classList.remove('hidden');
        $('faq-form')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      });
    });

    box.querySelectorAll('[data-del-faq]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const ok = await askConfirm('Excluir FAQ', 'Excluir esta pergunta do FAQ?', 'Excluir');
        if (!ok) return;
        try {
          await api(`/api/admin/faq/${btn.dataset.delFaq}`, { method: 'DELETE' });
          toast('Pergunta removida.');
          await loadDashboard();
        } catch (err) {
          toast(err.message, 'error');
        }
      });
    });
  }

  function bindFaqTab() {
    $('faq-cancel-edit-btn')?.addEventListener('click', resetFaqForm);
    $('admin-faq-search')?.addEventListener('input', (e) => {
      state.faqSearch = e.target.value;
      renderFaq();
    });
    $('admin-faq-filter')?.addEventListener('change', (e) => {
      state.faqFilter = e.target.value;
      renderFaq();
    });
    $('faq-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const id = ($('faq-id')?.value || '').trim();
      const payload = {
        curso: $('faq-curso')?.value || 'geral',
        question: ($('faq-q')?.value || '').trim(),
        answer: ($('faq-a')?.value || '').trim(),
        sort_order: Number($('faq-order')?.value) || 99,
      };
      try {
        if (id) {
          await api(`/api/admin/faq/${id}`, { method: 'PUT', body: JSON.stringify(payload) });
          toast('Pergunta atualizada!');
        } else {
          await api('/api/admin/faq', { method: 'POST', body: JSON.stringify(payload) });
          toast('Pergunta adicionada!');
        }
        resetFaqForm();
        await loadDashboard();
      } catch (err) {
        toast(err.message, 'error');
      }
    });
  }

  // --- Tab 10: System, Security, Backup & Audit ---
  function renderSystemTab() {
    const authInfo = $('admin-auth-info');
    if (authInfo) {
      authInfo.innerHTML =
        `Usuário ativo: <strong>${esc(state.system.authUsername || state.username)}</strong> • ` +
        `Origem: <strong>${state.system.authSource === 'database' ? 'Banco (hash scrypt)' : 'Variável de ambiente'}</strong>` +
        (state.system.authUpdatedAt ? ` • Atualizado em ${esc(state.system.authUpdatedAt)}` : '');
    }
    const diag = $('admin-system-diag');
    if (diag) {
      diag.innerHTML = `
        <div><strong>Banco de dados:</strong> ${esc((state.system.dbBackend || 'sqlite').toUpperCase())}</div>
        <div><strong>Senha padrão ativa:</strong> ${state.system.isDefaultPassword ? '⚠ Sim (troque acima)' : '✓ Não'}</div>
        <div><strong>SESSION_SECRET:</strong> ${state.system.sessionSecretEphemeral ? '⚠ Temporário (configure no servidor)' : '✓ Fixo via ambiente'}</div>
        <div><strong>Registros:</strong> ${state.students.length} aprovados • ${state.profiles.length} perfis • ${state.notices.length} avisos • ${state.faq.length} FAQ • ${state.commission.length} apoio</div>
      `;
    }
    renderAuditList();
  }

  function renderAuditList() {
    const box = $('admin-audit-list');
    if (!box) return;
    const q = state.auditSearch.toLowerCase();
    const list = state.auditLogs.filter(
      (l) => !q || `${l.action} ${l.target} ${l.details} ${l.username}`.toLowerCase().includes(q)
    );
    if (!list.length) {
      box.innerHTML = '<p class="muted-small">Nenhum registro encontrado.</p>';
      return;
    }
    box.innerHTML = list
      .map(
        (l) => `
        <div class="admin-audit-item">
          <span class="mono-mini">${esc(l.created_at)}</span>
          <strong>${esc(l.username)}</strong>
          <span class="course-mini-badge badge-geral">${esc(l.action)}</span>
          <span>${esc(l.target)}</span>
          <span class="muted-small">${esc(l.details)}</span>
        </div>
      `
      )
      .join('');
  }

  async function triggerBackupDownload() {
    try {
      const data = await api('/api/admin/backup');
      const stamp = new Date().toISOString().slice(0, 10);
      downloadFile(`baixinhanews-touros-backup-${stamp}.json`, JSON.stringify(data, null, 2), 'application/json');
      toast('Backup JSON baixado!');
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  function bindSystemTab() {
    $('audit-search')?.addEventListener('input', (e) => {
      state.auditSearch = e.target.value;
      renderAuditList();
    });
    $('quick-backup-btn')?.addEventListener('click', triggerBackupDownload);
    $('export-backup-btn')?.addEventListener('click', triggerBackupDownload);

    $('restore-backup-input')?.addEventListener('change', async (e) => {
      const file = e.target.files?.[0];
      e.target.value = '';
      if (!file) return;
      try {
        const text = await file.text();
        const backup = JSON.parse(text);
        const ok = await askConfirm(
          'Restaurar Backup JSON',
          'Isto substituirá configurações, textos, listas, avisos, mural, FAQ e rede de apoio pelos dados deste arquivo. Continuar?',
          'Restaurar Backup'
        );
        if (!ok) return;
        const res = await api('/api/admin/restore', { method: 'POST', body: JSON.stringify({ backup }) });
        toast(`Backup restaurado! (${JSON.stringify(res.restored)})`);
        await loadDashboard();
      } catch (err) {
        toast(`Erro ao restaurar backup: ${err.message}`, 'error');
      }
    });

    $('password-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      try {
        const res = await api('/api/admin/auth/password', {
          method: 'POST',
          body: JSON.stringify({
            current_password: $('pw-current').value,
            new_username: $('pw-new-user').value.trim(),
            new_password: $('pw-new').value,
          }),
        });
        $('password-form').reset();
        toast(`Credenciais atualizadas! Logado como ${res.username}.`);
        await loadDashboard();
      } catch (err) {
        toast(err.message, 'error');
      }
    });

    $('revoke-sessions-btn')?.addEventListener('click', async () => {
      const ok = await askConfirm('Desconectar sessões', 'Encerrar todas as outras sessões abertas em outros aparelhos?', 'Desconectar');
      if (!ok) return;
      try {
        await api('/api/admin/auth/revoke-sessions', { method: 'POST' });
        toast('Todas as outras sessões foram encerradas.');
      } catch (err) {
        toast(err.message, 'error');
      }
    });
  }

  // --- Auth & Session ---
  async function checkSession() {
    const loginSec = $('login-section');
    const dashSec = $('dash-section');
    const logoutBtn = $('logout-btn');
    const refreshBtn = $('refresh-dashboard-btn');
    const meta = $('admin-session-meta');
    try {
      const me = await api('/api/admin/me');
      state.username = me.username || 'baixinhanews';
      setText('admin-username', state.username);
      loginSec?.classList.add('hidden');
      dashSec?.classList.remove('hidden');
      logoutBtn?.classList.remove('hidden');
      refreshBtn?.classList.remove('hidden');
      meta?.classList.remove('hidden');
      await loadDashboard();
    } catch {
      loginSec?.classList.remove('hidden');
      dashSec?.classList.add('hidden');
      logoutBtn?.classList.add('hidden');
      refreshBtn?.classList.add('hidden');
      meta?.classList.add('hidden');
    }
  }

  function bindAuthAndShell() {
    $('confirm-ok-btn')?.addEventListener('click', () => resolveConfirm(true));
    $('confirm-cancel-btn')?.addEventListener('click', () => resolveConfirm(false));
    $('refresh-dashboard-btn')?.addEventListener('click', async () => {
      try {
        await loadDashboard();
        toast('Painel atualizado.');
      } catch (err) {
        toast(err.message, 'error');
      }
    });

    $('login-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const errEl = $('login-error');
      errEl?.classList.add('hidden');
      try {
        await api('/api/admin/login', {
          method: 'POST',
          body: JSON.stringify({
            username: ($('login-user')?.value || '').trim(),
            password: $('login-pass')?.value || '',
          }),
        });
        $('login-form').reset();
        await checkSession();
      } catch (err) {
        if (errEl) {
          errEl.textContent = err.message || 'Usuário ou senha inválidos.';
          errEl.classList.remove('hidden');
        }
      }
    });

    $('logout-btn')?.addEventListener('click', async () => {
      try {
        await api('/api/admin/logout', { method: 'POST' });
      } finally {
        await checkSession();
      }
    });

    const navToggle = $('nav-toggle');
    const navLinks = $('nav-links');
    navToggle?.addEventListener('click', () => {
      const open = navLinks?.classList.toggle('open');
      navToggle.setAttribute('aria-expanded', String(open));
    });
  }

  // --- Init ---
  initAdminTabs();
  bindAuthAndShell();
  bindSettingsForm();
  bindNoticeForm();
  bindScheduleTab();
  bindStudentsTab();
  bindProfilesTab();
  bindCourseEditorTab();
  bindOracleTab();
  bindPhotoCropModal();
  bindCommissionForm();
  bindFaqTab();
  bindSystemTab();
  checkSession();
})();
