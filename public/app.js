/**
 * App Principal Dual-Curso • Portal dos Calouros IFRN Campus Touros 2027.1 (Baixinha News)
 * Suporta:
 *  - Hub Principal (data-page="hub")
 *  - Páginas de Curso (data-page="course", data-course="informatica" | "gastronomia")
 *  - Quiz Dual-Curso (data-page="quiz", ?curso=informatica | gastronomia)
 */
(function () {
  const CHECKLIST_STORAGE_KEY = 'baixinha_touros_checklist_2027';

  const QUOTA_ORDER = [
    'AC',
    'AC_PCD',
    'LI_EP',
    'LI_PPI',
    'LI_PCD',
    'LB_EP',
    'LB_PPI',
    'LB_PCD',
  ];

  const DEFAULT_CHECKLIST = [
    'Criar ou conferir acesso à conta Gov.br em nome do próprio estudante aprovado',
    'Separar documentos obrigatórios: foto 3x4, RG, certidão, certificado do Fundamental e vacinação',
    'Para cotas de escola pública: separar histórico escolar completo e acompanhar convocações',
    'Menores de 18 anos: preencher Termo de Responsabilidade (Anexo XIV) + RG do responsável',
    'Digitalizar arquivos legíveis (PDF/JPG/PNG, até 5 MB cada)',
    'Enviar pré-matrícula online via Gov.br de 07 a 12/01/2027 (até 23h59)',
    'Acompanhar análise documental e corrigir pendências em 13/01/2027',
  ];

  const COURSE_DISPLAY = {
    informatica: {
      key: 'informatica',
      label: 'Informática para Internet',
      short: 'INFO',
      badge: 'INFORMÁTICA PARA INTERNET',
      oracleName: 'Pythos',
      oracleBadge: 'PYTHOS • O ORÁCULO DE INFORMÁTICA',
      quizBadge: 'EXAME DE ARQUÉTIPO • INFORMÁTICA PARA INTERNET 2027.1',
      quizHeading: 'Encare a Bola de Cristal do Pythos',
      quizSubheading:
        'Responda às 12 perguntas psicológicas para revelar sua Luz, sua Sombra e seu arquétipo 8-bit na 1ª turma histórica de Informática para Internet do IFRN Campus Touros.',
      conselhoTitle: 'Conselho do Pythos',
    },
    gastronomia: {
      key: 'gastronomia',
      label: 'Gastronomia',
      short: 'GASTRO',
      badge: 'GASTRONOMIA',
      oracleName: 'Chef Brasa',
      oracleBadge: 'CHEF BRASA • O ORÁCULO DA COZINHA',
      quizBadge: 'EXAME DE ARQUÉTIPO • GASTRONOMIA 2027.1',
      quizHeading: 'Encare o Caldeirão Cristalino do Chef Brasa',
      quizSubheading:
        'Responda às 12 perguntas psicológicas para revelar sua Luz, sua Sombra e seu arquétipo 8-bit na 1ª turma histórica de Gastronomia do IFRN Campus Touros.',
      conselhoTitle: 'Conselho do Chef Brasa',
    },
  };

  function detectPageType() {
    const attr = (document.body?.dataset?.page || '').trim().toLowerCase();
    if (attr) return attr;
    if (document.getElementById('psych-quiz-container')) return 'quiz';
    return 'hub';
  }

  function normalizeCourseParam(val, fallback = 'informatica') {
    const v = String(val || '').trim().toLowerCase();
    if (v === 'gastronomia') return 'gastronomia';
    if (v === 'informatica') return 'informatica';
    return fallback;
  }

  function detectInitialQuizCourse() {
    const params = new URLSearchParams(window.location.search);
    const fromUrl = params.get('curso');
    if (fromUrl) return normalizeCourseParam(fromUrl, 'informatica');
    const fromBody = document.body?.dataset?.course;
    if (fromBody === 'gastronomia' || fromBody === 'informatica') return fromBody;
    return 'informatica';
  }

  const state = {
    page: detectPageType(),
    pageCourse: (document.body?.dataset?.course || 'all').trim().toLowerCase(),
    quizCourse: detectInitialQuizCourse(),
    courses: {},
    settings: {},
    approvedStudents: [],
    quotaCounts: {},
    quotaLabels: {},
    activeCourseFilter: 'ALL',
    activeQuota: 'ALL',
    activeProfilesCourse: 'ALL',
    personalities: {},
    allPersonalities: {},
    psychQuestions: [],
    psychAnswers: {},
    psychStep: 0,
    psychMood: 'asking',
    commission: [],
    commissionGridMode: false,
    profiles: [],
    faq: [],
    timeline: [],
    checklist: [],
    lastResult: null,
  };

  function getOraclesApi() {
    return window.BAIXINHA_ORACLES || null;
  }

  function getCharsApi() {
    return window.BAIXINHA_CHARS || null;
  }

  function escapeHtml(str) {
    return String(str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function normalizeSearch(str) {
    return String(str || '')
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .toLowerCase()
      .trim();
  }

  function setText(id, val) {
    const el = document.getElementById(id);
    if (el && val !== undefined && val !== null) {
      el.textContent = String(val);
    }
  }

  function getCourseDisplay(curso) {
    return COURSE_DISPLAY[normalizeCourseParam(curso, 'informatica')];
  }

  function getActiveOracleMeta(curso) {
    const key = normalizeCourseParam(curso, 'informatica');
    const apiOracle = state.courses?.[key]?.oracle || {};
    const fallback = getCourseDisplay(key);
    const modMeta = getOraclesApi()?.getOracleMeta?.(key) || {};
    return {
      name: apiOracle.name || fallback.oracleName,
      badge: apiOracle.badge || fallback.oracleBadge,
      intro: apiOracle.intro_default || apiOracle.intro || modMeta.defaultIntro || '',
      thinking: apiOracle.thinking_speech || apiOracle.moods?.thinking || modMeta.thinkingText || 'Analisando sua resposta...',
      reveal: apiOracle.reveal_speech || apiOracle.moods?.reveal || modMeta.revealText || 'Enxerguei sua Luz e sua Sombra com clareza!',
      ctaTitle: apiOracle.cta_title || fallback.quizHeading,
      ctaDesc: apiOracle.cta_desc || fallback.quizSubheading,
    };
  }

  function isSettingTrue(val, fallback = true) {
    if (val === undefined || val === null || val === '') return fallback;
    return String(val).toLowerCase() === 'true' || val === true || val === '1';
  }

  function applyThemeColors(s) {
    if (!s) return;
    const root = document.documentElement.style;
    const isHex = (v) => /^#[0-9a-fA-F]{6}$/.test(String(v || '').trim());
    if (isHex(s.theme_magenta)) {
      root.setProperty('--magenta', s.theme_magenta);
      if (state.page === 'hub') root.setProperty('--course-accent', s.theme_magenta);
    }
    if (isHex(s.theme_info)) {
      root.setProperty('--accent-info', s.theme_info);
      if (state.pageCourse === 'informatica') root.setProperty('--course-accent', s.theme_info);
    }
    if (isHex(s.theme_gastro)) {
      root.setProperty('--accent-gastro', s.theme_gastro);
      if (state.pageCourse === 'gastronomia') root.setProperty('--course-accent', s.theme_gastro);
    }
  }

  function applyMaintenanceMode(s) {
    const existing = document.getElementById('maintenance-overlay');
    if (!isSettingTrue(s?.maintenance_mode, false)) {
      existing?.remove();
      return;
    }
    if (existing) return;
    const overlay = document.createElement('div');
    overlay.id = 'maintenance-overlay';
    overlay.className = 'maintenance-overlay';
    overlay.innerHTML = `
      <div class="maintenance-card">
        <span class="pixel-tag tag-magenta">REDAÇÃO BAIXINHA NEWS</span>
        <h1>${escapeHtml(s.maintenance_title || 'Portal em Atualização')}</h1>
        <p class="muted-small">${escapeHtml(s.maintenance_message || 'Voltamos em instantes!')}</p>
        <a href="/admin" class="btn btn-ghost-sm">Acesso da Redação →</a>
      </div>
    `;
    document.body.appendChild(overlay);
  }

  function applyFeatureFlags(s) {
    if (!s) return;
    const bar = document.querySelector('.bn-breaking-bar');
    if (bar) bar.classList.toggle('hidden', !isSettingTrue(s.show_breaking_bar, true));

    const telao = document.querySelector('.telao-panel');
    if (telao && state.page === 'hub') telao.classList.toggle('hidden', !isSettingTrue(s.show_telao, true));

    const videoStrip = document.querySelector('[data-hub-open="boas-vindas"]');
    if (videoStrip) videoStrip.classList.toggle('hidden', !isSettingTrue(s.show_video, true));

    const hubCardMap = {
      consulta: 'show_consulta',
      cursos: 'show_cursos',
      matricula: 'show_matricula',
      apoio: 'show_apoio',
      'mural-turma': 'show_mural_turma',
    };
    Object.entries(hubCardMap).forEach(([key, flag]) => {
      const btn = document.querySelector(`[data-hub-open="${key}"]`);
      if (btn) btn.classList.toggle('hidden', !isSettingTrue(s[flag], true));
    });

    if (state.page === 'quiz' && !isSettingTrue(s.quiz_enabled, true)) {
      const form = document.getElementById('profile-form');
      if (form && !document.getElementById('quiz-paused-notice')) {
        const paused = document.createElement('div');
        paused.id = 'quiz-paused-notice';
        paused.className = 'quiz-paused-card';
        paused.innerHTML = `<p>${escapeHtml(s.quiz_paused_message || 'O Quiz dos Oráculos está pausado temporariamente.')}</p><a href="/" class="btn btn-ghost-sm" style="margin-top:12px;">← Voltar ao Hub</a>`;
        form.classList.add('hidden');
        form.parentNode?.insertBefore(paused, form);
      }
    }
  }

  function renderNotices(notices) {
    const mount = document.getElementById('site-notices-mount');
    if (!mount) return;
    const list = Array.isArray(notices) ? notices : [];
    if (!list.length) {
      mount.classList.add('hidden');
      mount.innerHTML = '';
      return;
    }
    const kindLabels = {
      info: 'AVISO',
      alerta: 'URGENTE',
      edital: 'EDITAL',
      link: 'LINK',
      whatsapp: 'WHATSAPP',
    };
    mount.classList.remove('hidden');
    mount.innerHTML = list
      .map(
        (n) => `
        <article class="site-notice-card kind-${escapeHtml(n.kind || 'info')}">
          <div class="site-notice-copy">
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
              <span class="notice-chip kind-${escapeHtml(n.kind || 'info')}">${escapeHtml(kindLabels[n.kind] || 'AVISO')}</span>
              ${n.pinned ? '<span class="mono-mini" style="color:#FF9F1C;">📌 FIXADO</span>' : ''}
              <strong>${escapeHtml(n.title)}</strong>
            </div>
            ${n.body ? `<p>${escapeHtml(n.body)}</p>` : ''}
          </div>
          ${
            n.link_url
              ? `<a href="${escapeHtml(n.link_url)}" target="${n.link_url.startsWith('/') ? '_self' : '_blank'}" rel="noopener noreferrer" class="btn btn-sm ${n.kind === 'whatsapp' ? 'whatsapp-group-btn' : 'btn-primary'}">${escapeHtml(n.link_label || 'Acessar →')}</a>`
              : ''
          }
        </article>
      `
      )
      .join('');
  }

  function renderVideoHighlights(items) {
    const ul = document.getElementById('video-highlights-list');
    if (!ul || !Array.isArray(items) || !items.length) return;
    ul.innerHTML = items.map((line) => `<li>${escapeHtml(line)}</li>`).join('');
  }

  function renderCourseDynamicCopy(courses) {
    if (!courses) return;
    const info = courses.informatica || {};
    const gastro = courses.gastronomia || {};

    if (state.page === 'hub') {
      if (info.label) setText('hub-info-title', info.label);
      if (info.cardDesc) setText('hub-info-desc', info.cardDesc);
      setText('hub-info-pill', `${info.approvedCount ?? 0} APROVADOS • ${(info.turno || 'Matutino').toUpperCase()}`);
      if (gastro.label) setText('hub-gastro-title', gastro.label);
      if (gastro.cardDesc) setText('hub-gastro-desc', gastro.cardDesc);
      setText('hub-gastro-pill', `${gastro.approvedCount ?? 0} APROVADOS • ${(gastro.turno || 'Matutino').toUpperCase()}`);

      const select = document.getElementById('verify-course');
      if (select) {
        const total = (info.approvedCount ?? 0) + (gastro.approvedCount ?? 0);
        const optAll = select.querySelector('option[value="all"]');
        const optInfo = select.querySelector('option[value="informatica"]');
        const optGastro = select.querySelector('option[value="gastronomia"]');
        if (optAll) optAll.textContent = `Todos os cursos (${total} aprovados)`;
        if (optInfo) optInfo.textContent = `${info.label || 'Informática para Internet'} — ${info.turno || 'Matutino'} (${info.approvedCount ?? 0})`;
        if (optGastro) optGastro.textContent = `${gastro.label || 'Gastronomia'} — ${gastro.turno || 'Matutino'} (${gastro.approvedCount ?? 0})`;
      }
    } else if (state.page === 'course') {
      const active = courses[state.pageCourse] || {};
      const otherKey = state.pageCourse === 'gastronomia' ? 'informatica' : 'gastronomia';
      const other = courses[otherKey] || {};
      if (active.heroKicker) setText('course-hero-kicker', active.heroKicker);
      if (active.heroTitle) setText('course-title', active.heroTitle);
      if (active.heroSubtitle) setText('course-hero-subtitle', active.heroSubtitle);
      setText('other-course-title', `${other.label || otherKey} • ${other.approvedCount ?? 0} Aprovados & ${other.oracle?.name || 'Oráculo'}`);
      if (other.bannerDesc) setText('other-course-desc', other.bannerDesc);
    }
  }

  // --- Settings & Stats ---
  function renderSettings(s) {
    if (!s) return;
    applyThemeColors(s);
    applyMaintenanceMode(s);
    applyFeatureFlags(s);

    if (state.page === 'hub' && s.site_title) document.title = s.site_title;
    if (state.page === 'hub' && s.site_meta_description) {
      const meta = document.querySelector('meta[name="description"]');
      if (meta) meta.setAttribute('content', s.site_meta_description);
    }

    if (s.breaking_pill_label) {
      const pill = document.getElementById('breaking-pill-label');
      if (pill) pill.innerHTML = `<span class="breaking-dot" aria-hidden="true"></span>${escapeHtml(s.breaking_pill_label)}`;
    }

    setText('hero-badge', s.hero_badge);
    setText('hero-title', s.hero_title);
    setText('hero-script', s.hero_script || 'pioneiros 2027.1!');
    setText('hero-subtitle', s.hero_subtitle);
    setText('notice-banner', s.notice_banner);
    setText('edition-kicker', s.edition_kicker);
    setText('edition-title', s.edition_title);
    setText('edition-dates-label', s.edition_dates_label);
    setText('edition-dates-value', s.edition_dates_value);
    setText('edition-note', s.edition_note);
    setText('hub-menu-badge', s.hub_menu_badge);
    setText('hub-menu-title', s.hub_menu_title);
    setText('hub-menu-subtitle', s.hub_menu_subtitle);
    setText('matricula-badge', s.matricula_badge);
    setText('matricula-title', s.matricula_title);
    setText('matricula-heading', s.matricula_title);
    setText('matricula-subtitle', s.matricula_subtitle);
    setText('checklist-badge', s.checklist_badge);
    setText('checklist-title', s.checklist_title);
    setText('apoio-badge', s.apoio_badge);
    setText('apoio-heading', s.apoio_title);
    setText('apoio-desc', s.apoio_desc);
    setText('mural-turma-badge', s.mural_turma_badge);
    setText('mural-turma-heading', s.mural_turma_title);
    setText('mural-turma-desc', s.mural_turma_desc);

    setText('video-strip-title', s.welcome_video_strip_title);
    setText('video-strip-sub', s.welcome_video_strip_sub);
    setText('video-badge', s.welcome_video_badge);
    setText('boas-vindas-title', s.welcome_video_title);
    setText('video-title', s.welcome_video_title);
    setText('video-lead', s.welcome_video_lead);
    setText('video-text', s.welcome_video_text);
    setText('video-caption', s.welcome_video_caption);
    const vPlayer = document.getElementById('welcome-video-player');
    if (vPlayer) {
      if (s.welcome_video_url && vPlayer.getAttribute('src') !== s.welcome_video_url) {
        vPlayer.setAttribute('src', s.welcome_video_url);
      }
      if (s.welcome_video_poster) vPlayer.setAttribute('poster', s.welcome_video_poster);
    }
    const vDl = document.getElementById('video-download-link');
    if (vDl && s.welcome_video_url) vDl.setAttribute('href', s.welcome_video_url);

    setText('campus-email', s.campus_email);
    setText('campus-address', s.campus_address);
    setText('campus-address-note', s.campus_address);
    setText('footer-brand', s.footer_brand);
    setText('footer-sub', s.footer_sub);

    const setHref = (id, url) => {
      const el = document.getElementById(id);
      if (el && url) el.href = url;
    };
    setHref('link-ifrn', s.ifrn_portal_url);
    setHref('link-funcern', s.funcern_url);
    setHref('link-insta', s.instagram_url);
    setHref('link-govbr', s.govbr_matricula_url);
    const waEl = document.getElementById('link-whatsapp');
    if (waEl) {
      if (s.whatsapp_group_url) {
        waEl.href = s.whatsapp_group_url;
        waEl.textContent = s.whatsapp_group_label || 'WhatsApp Calouros';
        waEl.classList.remove('hidden');
      } else {
        waEl.classList.add('hidden');
      }
    }
    if (s.campus_email) {
      const mailEl = document.getElementById('link-campus-email');
      if (mailEl) {
        mailEl.href = `mailto:${s.campus_email}`;
        mailEl.textContent = s.campus_email;
      }
    }
  }

  function renderStats(data) {
    const infoCount = data.courses?.informatica?.approvedCount ?? 0;
    const gastroCount = data.courses?.gastronomia?.approvedCount ?? 0;
    const totalCount =
      state.page === 'hub'
        ? data.approvedCount ?? infoCount + gastroCount
        : state.approvedStudents.length;

    setText('stat-total', totalCount);
    setText('stat-info', infoCount);
    setText('stat-gastro', gastroCount);
    setText('stat-course-total', state.approvedStudents.length);

    const badge = document.getElementById('approved-badge');
    if (badge) {
      badge.textContent = `${state.approvedStudents.length} APROVADOS`;
    }
  }

  // --- Telão Breaking News ---
  function renderTelao(students, showCourseChip = false) {
    const track = document.getElementById('telao-track');
    const status = document.getElementById('telao-status');
    if (!track) return;

    const list = Array.isArray(students) ? students : [];
    const fallbackLabel =
      state.page === 'course'
        ? `BEM-VINDOS À 1ª TURMA DE ${getCourseDisplay(state.pageCourse).badge} • IFRN CAMPUS TOUROS 2027.1`
        : 'BEM-VINDOS AO IFRN CAMPUS TOUROS • 1ª TURMA PIONEIRA 2027.1 (INFORMÁTICA & GASTRONOMIA)';

    if (status) {
      if (showCourseChip) {
        const infoN = state.courses?.informatica?.approvedCount ?? list.filter((s) => s.curso === 'informatica').length;
        const gastroN = state.courses?.gastronomia?.approvedCount ?? list.filter((s) => s.curso === 'gastronomia').length;
        status.textContent = `${list.length} PIONEIROS APROVADOS • ${infoN} INFO + ${gastroN} GASTRO • TOUROS 2027.1`;
      } else {
        const cLabel = getCourseDisplay(state.pageCourse).badge;
        const quotaTotal = Object.keys(state.quotaCounts || {}).length;
        status.textContent = `${list.length} APROVADOS • ${cLabel} • MATUTINO${quotaTotal ? ` • ${quotaTotal} MODALIDADES` : ''}`;
      }
    }

    const items = list.length
      ? list.map((s) => ({
          curso: s.curso || 'informatica',
          text: `PARABÉNS, ${String(s.nome || '').toUpperCase()} (${s.cota})!`,
        }))
      : [{ curso: state.pageCourse === 'gastronomia' ? 'gastronomia' : 'informatica', text: fallbackLabel, isFallback: true }];

    const loop = [...items, ...items];
    track.replaceChildren(
      ...loop.map((item) => {
        const span = document.createElement('span');
        span.className = 'telao-item';
        const courseChip =
          showCourseChip && !item.isFallback
            ? `<span class="telao-course-chip telao-chip-${escapeHtml(item.curso)}">${item.curso === 'gastronomia' ? 'GASTRO' : 'INFO'}</span>`
            : '';
        span.innerHTML = `<span class="telao-star" aria-hidden="true">★</span>${courseChip}<span>${escapeHtml(item.text)}</span>`;
        return span;
      })
    );

    track.style.setProperty('--telao-duration', `${Math.max(26, items.length * 3.8)}s`);
  }

  // --- Filtros & Mural de Aprovados ---
  function getStudentsForActiveCourse() {
    if (state.page !== 'hub' || state.activeCourseFilter === 'ALL') {
      return state.approvedStudents;
    }
    return state.approvedStudents.filter((s) => s.curso === state.activeCourseFilter);
  }

  function renderCourseFilters() {
    const box = document.getElementById('course-filters');
    if (!box) return;

    const total = state.approvedStudents.length;
    const infoN = state.approvedStudents.filter((s) => s.curso === 'informatica').length;
    const gastroN = state.approvedStudents.filter((s) => s.curso === 'gastronomia').length;

    const buttons = [
      { key: 'ALL', label: `TODOS (${total})`, cls: '' },
      { key: 'informatica', label: `INFORMÁTICA (${infoN})`, cls: 'course-tab-info' },
      { key: 'gastronomia', label: `GASTRONOMIA (${gastroN})`, cls: 'course-tab-gastro' },
    ];

    box.innerHTML = buttons
      .map(
        (b) => `
        <button
          type="button"
          class="course-filter-btn quota-tab ${b.cls} ${state.activeCourseFilter === b.key ? 'active' : ''}"
          data-course="${b.key}"
          aria-pressed="${state.activeCourseFilter === b.key ? 'true' : 'false'}"
        >${b.label}</button>
      `
      )
      .join('');

    box.querySelectorAll('[data-course]').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.activeCourseFilter = btn.dataset.course || 'ALL';
        state.activeQuota = 'ALL';
        renderCourseFilters();
        renderQuotaFilters();
        renderApprovedMural(document.getElementById('search-approved')?.value || '');
      });
    });
  }

  function renderQuotaFilters() {
    const box = document.getElementById('quota-filters');
    if (!box) return;

    const baseStudents = getStudentsForActiveCourse();
    const counts = {};
    baseStudents.forEach((s) => {
      const c = s.cota || 'AC';
      counts[c] = (counts[c] || 0) + 1;
    });

    const extraQuotas = Object.keys(counts).filter((q) => !QUOTA_ORDER.includes(q));
    const orderedQuotas = [...QUOTA_ORDER, ...extraQuotas];

    const pills = [
      `<button type="button" class="quota-tab ${state.activeQuota === 'ALL' ? 'active' : ''}" data-quota="ALL">TODOS (${baseStudents.length})</button>`,
    ];

    for (const q of orderedQuotas) {
      if (counts[q]) {
        const title = state.quotaLabels[q] || q;
        pills.push(
          `<button type="button" class="quota-tab ${state.activeQuota === q ? 'active' : ''}" data-quota="${escapeHtml(q)}" title="${escapeHtml(title)}">${escapeHtml(q)} (${counts[q]})</button>`
        );
      }
    }

    box.innerHTML = pills.join('');

    box.querySelectorAll('.quota-tab').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.activeQuota = btn.dataset.quota || 'ALL';
        renderQuotaFilters();
        renderApprovedMural(document.getElementById('search-approved')?.value || '');
      });
    });
  }

  function renderApprovedMural(filter = '') {
    const grid = document.getElementById('approved-grid');
    const countEl = document.getElementById('mural-count');
    if (!grid) return;

    const q = normalizeSearch(filter);
    const baseStudents = getStudentsForActiveCourse();
    const filtered = baseStudents.filter((s) => {
      const matchQuota = state.activeQuota === 'ALL' || s.cota === state.activeQuota;
      const matchText =
        !q ||
        normalizeSearch(s.nome).includes(q) ||
        normalizeSearch(s.cota).includes(q) ||
        normalizeSearch(s.curso_label || s.curso).includes(q);
      return matchQuota && matchText;
    });

    if (countEl) countEl.textContent = String(filtered.length);

    if (!filtered.length) {
      grid.innerHTML = '<p class="muted-small">Nenhum aprovado encontrado para esse filtro.</p>';
      return;
    }

    const showCourseBadge = state.page === 'hub';
    grid.innerHTML = filtered
      .map((s) => {
        const isGastro = s.curso === 'gastronomia';
        const courseBadgeHtml = showCourseBadge
          ? `<span class="course-mini-badge ${isGastro ? 'badge-gastro' : 'badge-info'}">${isGastro ? 'GASTRO' : 'INFO'}</span>`
          : '';
        return `
          <div class="approved-chip approved-chip-${escapeHtml(s.curso || 'informatica')}">
            <div class="chip-top">
              <span class="chip-num">${escapeHtml(s.colocacao || '★')}</span>
              <div class="chip-badges">
                ${courseBadgeHtml}
                <span class="quota-badge q-${escapeHtml(s.cota)}" title="${escapeHtml(s.cota_label || s.cota)}">${escapeHtml(s.cota)}</span>
              </div>
            </div>
            <span class="chip-name">${escapeHtml(s.nome)}</span>
          </div>
        `;
      })
      .join('');
  }

  // --- Cronograma Oficial ---
  function renderTimeline(items) {
    const grid = document.getElementById('timeline-grid');
    if (!grid) return;
    const list = Array.isArray(items) ? items : [];
    if (!list.length) {
      grid.innerHTML = '<p class="muted-small">Cronograma oficial em atualização.</p>';
      return;
    }
    grid.innerHTML = list
      .map(
        (item, idx) => `
        <article class="timeline-card">
          <div class="timeline-card-top">
            <span class="timeline-step">${String(idx + 1).padStart(2, '0')}</span>
            <span class="timeline-date">${escapeHtml(item.date)}</span>
          </div>
          <h3 class="timeline-title">${escapeHtml(item.title)}</h3>
          <p class="timeline-desc muted-small">${escapeHtml(item.desc)}</p>
        </article>
      `
      )
      .join('');
  }

  // --- Checklist Pré-Matrícula ---
  function renderChecklist(items) {
    const ul = document.getElementById('matricula-checklist');
    const prog = document.getElementById('checklist-progress');
    if (!ul) return;

    const list = Array.isArray(items) && items.length ? items : DEFAULT_CHECKLIST;

    let saved = [];
    try {
      saved = JSON.parse(localStorage.getItem(CHECKLIST_STORAGE_KEY) || '[]');
      if (!Array.isArray(saved)) saved = [];
    } catch {
      saved = [];
    }

    const updateProg = () => {
      const doneCount = list.reduce((acc, _item, i) => acc + (saved[i] ? 1 : 0), 0);
      if (prog) prog.textContent = `${doneCount}/${list.length}`;
    };

    ul.innerHTML = list
      .map(
        (label, idx) => `
        <li>
          <label>
            <input type="checkbox" data-idx="${idx}" ${saved[idx] ? 'checked' : ''} />
            <span>${escapeHtml(label)}</span>
          </label>
        </li>
      `
      )
      .join('');

    updateProg();

    ul.querySelectorAll('input[type="checkbox"]').forEach((cb) => {
      cb.addEventListener('change', () => {
        const idx = Number(cb.getAttribute('data-idx'));
        saved[idx] = cb.checked;
        try {
          localStorage.setItem(CHECKLIST_STORAGE_KEY, JSON.stringify(saved));
        } catch {
          // Ignora indisponibilidade de localStorage
        }
        updateProg();
      });
    });
  }

  // --- Grade Curricular (1º ao 4º Ano) ---
  function renderCourseYear(year) {
    const box = document.getElementById('course-tab-content');
    if (!box) return;
    const courseKey = normalizeCourseParam(state.pageCourse, 'informatica');
    const yearsMap = state.courses?.[courseKey]?.courseYears || {};
    const data = yearsMap[String(year)] || yearsMap[year];
    if (!data) return;

    box.innerHTML = `
      <h3>${escapeHtml(data.title)}</h3>
      <p class="muted-small">${escapeHtml(data.desc)}</p>
      <div class="subject-pills">
        ${(data.subjects || []).map((sub) => `<span class="subject-pill">${escapeHtml(sub)}</span>`).join('')}
      </div>
    `;
  }

  // --- Rede de Apoio / Comissão ---
  function getInitials(name) {
    const parts = String(name || '')
      .replace(/\(.*?\)/g, '')
      .trim()
      .split(/\s+/)
      .filter(Boolean);
    if (!parts.length) return 'BN';
    if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
    return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
  }

  function renderCommission(members) {
    const track = document.getElementById('commission-track');
    const viewport = document.getElementById('commission-viewport');
    if (!track || !viewport) return;

    const safeMembers = Array.isArray(members) ? members : [];
    if (!safeMembers.length) {
      track.innerHTML = '<p class="muted-small">Rede de apoio em atualização.</p>';
      return;
    }

    const list = state.commissionGridMode ? safeMembers : [...safeMembers, ...safeMembers];
    viewport.classList.toggle('grid-mode', state.commissionGridMode);

    track.innerHTML = list
      .map((m) => {
        const photoHtml = m.photo_url
          ? `<img src="${escapeHtml(m.photo_url)}" alt="${escapeHtml(m.nome)}" loading="lazy" />`
          : `<span class="commission-initials">${escapeHtml(getInitials(m.nome))}</span>`;
        const scopeTag =
          m.curso && m.curso !== 'geral'
            ? `<span class="course-mini-badge ${m.curso === 'gastronomia' ? 'badge-gastro' : 'badge-info'}">${m.curso === 'gastronomia' ? 'GASTRO' : 'INFO'}</span>`
            : '';
        return `
          <article class="commission-card">
            <div class="commission-photo">${photoHtml}</div>
            <div class="commission-info">
              <div class="commission-name">${escapeHtml(m.nome)} ${scopeTag}</div>
              <div class="commission-role">${escapeHtml(m.cargo)}</div>
            </div>
          </article>
        `;
      })
      .join('');

    track.style.setProperty('--commission-duration', `${Math.max(28, safeMembers.length * 4)}s`);
  }

  // --- FAQ ---
  function renderFaq(items) {
    const list = document.getElementById('faq-list');
    if (!list) return;
    const safeItems = Array.isArray(items) ? items : [];
    if (!safeItems.length) {
      list.innerHTML = '<p class="muted-small">Nenhuma dúvida cadastrada no momento.</p>';
      return;
    }
    list.innerHTML = safeItems
      .map(
        (item, idx) => `
        <details class="faq-item" ${idx === 0 ? 'open' : ''}>
          <summary>${escapeHtml(item.question)}</summary>
          <div class="faq-answer">${escapeHtml(item.answer)}</div>
        </details>
      `
      )
      .join('');
  }

  // --- Faixa de 12 Arquétipos ---
  function renderCharactersStrip(personalitiesMap) {
    const strip = document.getElementById('chars-strip');
    const charsApi = getCharsApi();
    if (!strip || !charsApi) return;

    const map = personalitiesMap || state.personalities || {};
    const entries = Object.entries(map);
    if (!entries.length) return;

    strip.innerHTML = entries
      .map(
        ([key, info]) => `
        <div class="char-mini" title="${escapeHtml(info.tagline || info.title)}">
          <div class="char-mini-svg">${charsApi.getCharacterSvg(key, info.title)}</div>
          <div class="char-mini-title">${escapeHtml(info.short || info.title)}</div>
        </div>
      `
      )
      .join('');
  }

  // --- Mural de Personalidades / Perfis ---
  function setupProfilesCourseFilter() {
    const filterEl = document.getElementById('profiles-course-filter');
    if (!filterEl) return;

    if (filterEl.tagName === 'SELECT') {
      filterEl.value = state.activeProfilesCourse;
      if (!filterEl.dataset.bound) {
        filterEl.dataset.bound = '1';
        filterEl.addEventListener('change', () => {
          state.activeProfilesCourse = filterEl.value || 'ALL';
          renderProfiles(state.profiles);
        });
      }
      return;
    }

    const total = state.profiles.length;
    const infoN = state.profiles.filter((p) => p.curso === 'informatica').length;
    const gastroN = state.profiles.filter((p) => p.curso === 'gastronomia').length;

    const buttons = [
      { key: 'ALL', label: `TODOS (${total})`, cls: '' },
      { key: 'informatica', label: `INFORMÁTICA (${infoN})`, cls: 'course-tab-info' },
      { key: 'gastronomia', label: `GASTRONOMIA (${gastroN})`, cls: 'course-tab-gastro' },
    ];

    filterEl.innerHTML = buttons
      .map(
        (b) => `
        <button
          type="button"
          class="quota-tab ${b.cls} ${state.activeProfilesCourse === b.key ? 'active' : ''}"
          data-profiles-course="${b.key}"
          aria-pressed="${state.activeProfilesCourse === b.key ? 'true' : 'false'}"
        >${b.label}</button>
      `
      )
      .join('');

    filterEl.querySelectorAll('[data-profiles-course]').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.activeProfilesCourse = btn.dataset.profilesCourse || 'ALL';
        setupProfilesCourseFilter();
        renderProfiles(state.profiles);
      });
    });
  }

  function renderProfiles(profiles) {
    const list = document.getElementById('profiles-list');
    const count = document.getElementById('profiles-count');
    const charsApi = getCharsApi();
    if (!list) return;

    const all = Array.isArray(profiles) ? profiles : [];
    const visible =
      state.page === 'hub' && state.activeProfilesCourse !== 'ALL'
        ? all.filter((p) => p.curso === state.activeProfilesCourse)
        : all;

    if (count) {
      count.textContent = `${visible.length} ${visible.length === 1 ? 'calouro' : 'calouros'}`;
    }

    if (!visible.length) {
      list.innerHTML =
        '<div class="profile-card"><div class="profile-body"><p class="profile-msg">Nenhum calouro se apresentou ainda por aqui. Seja o(a) primeiro(a) a encarar o Oráculo e publicar seu card!</p></div></div>';
      return;
    }

    list.innerHTML = visible
      .map((p, idx) => {
        const curso = normalizeCourseParam(p.curso, charsApi?.isGastroKey?.(p.personalidade_key) ? 'gastronomia' : 'informatica');
        const pKey = p.personalidade_key || (curso === 'gastronomia' ? 'gastro_alquimista' : 'criativo_madrugada');
        const isGastro = curso === 'gastronomia';
        const meta = [p.apelido, p.cidade, p.area_interesse].filter(Boolean).join(' • ');
        const courseBadge =
          state.page === 'hub'
            ? `<span class="course-mini-badge ${isGastro ? 'badge-gastro' : 'badge-info'}">${isGastro ? 'GASTRO' : 'INFO'}</span>`
            : '';

        return `
          <article class="profile-card profile-card-${curso}">
            <div class="profile-avatar">${charsApi ? charsApi.getCharacterSvg(pKey, p.personalidade || p.nome) : ''}</div>
            <div class="profile-body">
              <div class="profile-top">
                <span class="profile-name">${escapeHtml(p.nome)}</span>
                ${courseBadge}
                ${p.personalidade ? `<span class="pixel-tag tag-gold" style="font-size:0.64rem;">${escapeHtml(p.personalidade)}</span>` : ''}
              </div>
              ${meta ? `<div class="profile-meta">${escapeHtml(meta)}</div>` : ''}
              ${p.expectativa ? `<div class="profile-msg"><strong>Expectativa:</strong> ${escapeHtml(p.expectativa)}</div>` : ''}
              ${p.recado ? `<div class="profile-msg">“${escapeHtml(p.recado)}”</div>` : ''}
              <div class="profile-card-actions">
                <button type="button" class="mini-dl-btn" data-dl-png="${idx}">⬇ PNG</button>
                <button type="button" class="mini-dl-btn" data-dl-pdf="${idx}">⬇ PDF</button>
              </div>
            </div>
          </article>
        `;
      })
      .join('');

    list.querySelectorAll('[data-dl-png]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const p = visible[Number(btn.dataset.dlPng)];
        if (!p || !charsApi) return;
        const curso = normalizeCourseParam(p.curso, charsApi.isGastroKey?.(p.personalidade_key) ? 'gastronomia' : 'informatica');
        const pKey = p.personalidade_key || (curso === 'gastronomia' ? 'gastro_alquimista' : 'criativo_madrugada');
        const pers = { key: pKey, curso, ...(state.allPersonalities[pKey] || state.personalities[pKey] || {}) };
        charsApi.downloadCardPng(p, pers);
      });
    });

    list.querySelectorAll('[data-dl-pdf]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const p = visible[Number(btn.dataset.dlPdf)];
        if (!p || !charsApi) return;
        const curso = normalizeCourseParam(p.curso, charsApi.isGastroKey?.(p.personalidade_key) ? 'gastronomia' : 'informatica');
        const pKey = p.personalidade_key || (curso === 'gastronomia' ? 'gastro_alquimista' : 'criativo_madrugada');
        const pers = { key: pKey, curso, ...(state.allPersonalities[pKey] || state.personalities[pKey] || {}) };
        charsApi.downloadCardPdf(p, pers);
      });
    });
  }

  // --- Oráculo & Quiz Dual-Curso ---
  function setOracleMood(mood, introText) {
    state.psychMood = mood;
    const curso = state.page === 'quiz' ? state.quizCourse : normalizeCourseParam(state.pageCourse, 'informatica');
    const oraclesApi = getOraclesApi();
    const html = oraclesApi ? oraclesApi.getOracleHtml(curso, mood) : '';

    const wrap = document.getElementById('pythos-mascot-wrap') || document.getElementById('oracle-mascot-wrap');
    if (wrap && html) {
      wrap.innerHTML = html;
    }

    const introEl = document.getElementById('pythos-intro') || document.getElementById('oracle-intro');
    if (introEl && introText) {
      introEl.textContent = introText;
    }
  }

  function renderCourseOraclePreviews() {
    const oraclesApi = getOraclesApi();
    if (!oraclesApi) return;

    if (state.page === 'course') {
      const courseKey = normalizeCourseParam(state.pageCourse, 'informatica');
      const html = oraclesApi.getOracleHtml(courseKey, 'asking');
      const previewA = document.getElementById('course-oracle-preview');
      const previewB = document.getElementById('index-pythos-preview');
      if (previewA) previewA.innerHTML = html;
      if (previewB) previewB.innerHTML = html;
      return;
    }

    const hubInfo = document.getElementById('hub-pythos-preview') || document.getElementById('index-pythos-preview');
    if (hubInfo) hubInfo.innerHTML = oraclesApi.getOracleHtml('informatica', 'asking');
    const hubGastro = document.getElementById('hub-chef-preview');
    if (hubGastro) hubGastro.innerHTML = oraclesApi.getOracleHtml('gastronomia', 'asking');
  }

  function updatePsychProgress() {
    const total = state.psychQuestions.length || 12;
    const answered = Object.keys(state.psychAnswers).length;
    const pct = total ? Math.round((answered / total) * 100) : 0;

    const txt = document.getElementById('psych-progress-text');
    const fill = document.getElementById('psych-progress-fill');
    if (txt) txt.textContent = `${answered}/${total} respondidas`;
    if (fill) fill.style.width = `${pct}%`;

    const stepEl = document.getElementById('psych-step-indicator');
    if (stepEl && state.psychQuestions.length) {
      if (answered >= total && state.psychStep >= total) {
        stepEl.textContent = 'Exame completo!';
      } else {
        stepEl.textContent = `Pergunta ${Math.min(state.psychStep + 1, total)} de ${total}`;
      }
    }

    const prevBtn = document.getElementById('psych-prev-btn');
    const nextBtn = document.getElementById('psych-next-btn');
    if (prevBtn) prevBtn.disabled = state.psychStep <= 0;
    if (nextBtn) {
      const curQ = state.psychQuestions[state.psychStep];
      nextBtn.disabled = !curQ || !state.psychAnswers[curQ.id] || state.psychStep >= total - 1;
    }
  }

  function renderPsychQuiz(questions) {
    const container = document.getElementById('psych-quiz-container');
    if (!container) return;

    const list = Array.isArray(questions) ? questions : [];
    const oracleMeta = getActiveOracleMeta(state.quizCourse);

    if (!list.length) {
      container.innerHTML = `<p class="muted-small">Invocando ${escapeHtml(oracleMeta.name)}...</p>`;
      return;
    }

    const total = list.length;
    const answeredCount = Object.keys(state.psychAnswers).length;

    if (answeredCount === total && state.psychStep >= total) {
      setOracleMood('reveal', oracleMeta.reveal);
      container.innerHTML = `
        <div class="psych-done-banner">
          <strong>✦ Todas as ${total} perguntas foram respondidas!</strong>
          <span>Quer revisar alguma resposta? Clique em "← Anterior" abaixo ou gere seu resultado agora.</span>
        </div>
      `;
      updatePsychProgress();
      return;
    }

    const idx = Math.max(0, Math.min(state.psychStep, total - 1));
    state.psychStep = idx;
    const q = list[idx];

    setOracleMood('asking', q.oracle_intro || oracleMeta.intro);

    container.innerHTML = `
      <fieldset class="psych-q-card psych-q-active" data-qid="${escapeHtml(q.id)}">
        <legend class="psych-q-legend">
          <span class="psych-q-num">${idx + 1}/${total}</span>
          <span class="psych-q-facet">${escapeHtml(q.facet)}</span>
        </legend>
        <p class="psych-q-prompt">${escapeHtml(q.prompt)}</p>
        <div class="psych-options">
          ${(q.options || [])
            .map(
              (opt) => `
              <label class="psych-option ${state.psychAnswers[q.id] === opt.id ? 'selected' : ''}">
                <input type="radio" name="psych-${escapeHtml(q.id)}" value="${escapeHtml(opt.id)}" ${state.psychAnswers[q.id] === opt.id ? 'checked' : ''} />
                <span>${escapeHtml(opt.label)}</span>
              </label>
            `
            )
            .join('')}
        </div>
      </fieldset>
    `;

    container.querySelectorAll('input[type="radio"]').forEach((radio) => {
      radio.addEventListener('change', (e) => {
        const qid = q.id;
        state.psychAnswers[qid] = e.target.value;
        container.querySelectorAll('.psych-option').forEach((lbl) => lbl.classList.remove('selected'));
        e.target.closest('.psych-option')?.classList.add('selected');
        updatePsychProgress();

        setOracleMood('thinking', oracleMeta.thinking);
        setTimeout(() => {
          state.psychStep = idx < total - 1 ? idx + 1 : total;
          renderPsychQuiz(state.psychQuestions);
        }, 260);
      });
    });

    updatePsychProgress();
  }

  function populateAreaInteresseSelect(curso) {
    const select = document.getElementById('prof-area');
    if (!select) return;
    const areas = state.courses?.[curso]?.areasInteresse || [];
    if (!areas.length) return;

    select.innerHTML = areas
      .map((item) => {
        const val = typeof item === 'string' ? item : item.value;
        const lbl = typeof item === 'string' ? item : item.label || item.value;
        return `<option value="${escapeHtml(val)}">${escapeHtml(lbl)}</option>`;
      })
      .join('');
  }

  function applyQuizCourse(curso, { updateUrl = true, hidePreviousResult = false } = {}) {
    const safeCourse = normalizeCourseParam(curso, 'informatica');
    state.quizCourse = safeCourse;

    document.body.dataset.course = safeCourse;
    document.body.classList.toggle('theme-gastro', safeCourse === 'gastronomia');
    document.body.classList.toggle('theme-info', safeCourse === 'informatica');

    const btnInfo = document.getElementById('switch-course-info');
    const btnGastro = document.getElementById('switch-course-gastro');
    if (btnInfo) {
      btnInfo.classList.toggle('active', safeCourse === 'informatica');
      btnInfo.setAttribute('aria-pressed', String(safeCourse === 'informatica'));
    }
    if (btnGastro) {
      btnGastro.classList.toggle('active', safeCourse === 'gastronomia');
      btnGastro.setAttribute('aria-pressed', String(safeCourse === 'gastronomia'));
    }

    if (updateUrl) {
      const nextUrl = `/quiz?curso=${safeCourse}`;
      if (`${window.location.pathname}${window.location.search}` !== nextUrl) {
        history.replaceState(null, '', nextUrl);
      }
    }

    const courseObj = state.courses?.[safeCourse] || {};
    const display = getCourseDisplay(safeCourse);
    const oracleMeta = getActiveOracleMeta(safeCourse);

    state.personalities = courseObj.personalities || state.personalities;
    state.psychQuestions = courseObj.psychQuestions || state.psychQuestions;
    state.psychAnswers = {};
    state.psychStep = 0;

    setText('oracle-badge-name', oracleMeta.badge);
    setText('quiz-badge', display.quizBadge);
    setText('quiz-heading', oracleMeta.ctaTitle || display.quizHeading);
    setText('quiz-subheading', oracleMeta.ctaDesc || display.quizSubheading);
    setText('pers-conselho-label', display.conselhoTitle);
    setText('pers-conselho-badge', display.conselhoTitle.toUpperCase());

    const muralLink = document.getElementById('result-mural-link');
    if (muralLink) {
      muralLink.href = `/${safeCourse}#personalidades`;
    }

    populateAreaInteresseSelect(safeCourse);
    renderCharactersStrip(state.personalities);
    setOracleMood('asking', oracleMeta.intro);
    renderPsychQuiz(state.psychQuestions);

    if (hidePreviousResult) {
      const box = document.getElementById('personality-result');
      box?.classList.add('hidden');
      const fb = document.getElementById('profile-feedback');
      if (fb) fb.className = 'hidden';
    }
  }

  // --- Carregamento de dados da API ---
  async function loadSiteData() {
    const queryCurso =
      state.page === 'course' && (state.pageCourse === 'informatica' || state.pageCourse === 'gastronomia')
        ? state.pageCourse
        : 'all';

    const res = await fetch(`/api/site?curso=${encodeURIComponent(queryCurso)}`, { cache: 'no-store' });
    if (!res.ok) throw new Error('Falha ao carregar dados do portal.');
    const data = await res.json();

    state.courses = data.courses || {};
    state.settings = data.settings || {};
    state.approvedStudents = data.approvedStudents || [];
    state.quotaCounts = data.quotaCounts || {};
    state.quotaLabels = data.quotaLabels || {};
    state.commission = data.commission || [];
    state.profiles = data.profiles || [];
    state.faq = data.faq || [];
    state.timeline = data.timeline || [];
    state.checklist = data.checklist || [];

    // Mapa unificado com os 24 arquétipos (para exportação PNG/PDF em qualquer página!)
    state.allPersonalities = {
      ...(data.courses?.informatica?.personalities || {}),
      ...(data.courses?.gastronomia?.personalities || {}),
    };
    state.personalities = data.personalities || state.allPersonalities;
    state.psychQuestions = data.psychQuestions || [];

    renderSettings(state.settings);
    renderCourseDynamicCopy(state.courses);
    renderNotices(data.notices || []);
    renderVideoHighlights(data.videoHighlights || []);
    renderStats(data);
    renderCourseOraclePreviews();
    renderTelao(state.approvedStudents, state.page === 'hub');
    renderCourseFilters();
    renderQuotaFilters();
    renderApprovedMural(document.getElementById('search-approved')?.value || '');
    renderTimeline(state.timeline);
    renderChecklist(state.checklist);
    renderCommission(state.commission);
    setupProfilesCourseFilter();
    renderProfiles(state.profiles);
    renderFaq(state.faq);

    if (state.page === 'course') {
      const cKey = normalizeCourseParam(state.pageCourse, 'informatica');
      const cPersonalities = state.courses?.[cKey]?.personalities || state.personalities;
      state.personalities = cPersonalities;
      renderCharactersStrip(cPersonalities);
      renderCourseYear(1);
    } else if (state.page === 'quiz') {
      applyQuizCourse(state.quizCourse, { updateUrl: false, hidePreviousResult: false });
    } else {
      renderCharactersStrip(state.personalities);
    }
  }

  // --- Eventos de Quiz (Switch de Curso + Navegação) ---
  document.getElementById('switch-course-info')?.addEventListener('click', () => {
    if (state.quizCourse !== 'informatica') {
      applyQuizCourse('informatica', { updateUrl: true, hidePreviousResult: true });
    }
  });

  document.getElementById('switch-course-gastro')?.addEventListener('click', () => {
    if (state.quizCourse !== 'gastronomia') {
      applyQuizCourse('gastronomia', { updateUrl: true, hidePreviousResult: true });
    }
  });

  document.getElementById('psych-prev-btn')?.addEventListener('click', () => {
    if (state.psychStep > 0) {
      state.psychStep -= 1;
      renderPsychQuiz(state.psychQuestions);
    }
  });

  document.getElementById('psych-next-btn')?.addEventListener('click', () => {
    const total = state.psychQuestions.length;
    if (state.psychStep < total - 1) {
      state.psychStep += 1;
      renderPsychQuiz(state.psychQuestions);
    }
  });

  // --- Busca no Mural de Aprovados ---
  document.getElementById('search-approved')?.addEventListener('input', (e) => {
    renderApprovedMural(e.target.value);
  });

  // --- Abas de Anos do Curso (1..4) ---
  document.querySelectorAll('.tab-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('.tab-btn').forEach((b) => b.classList.remove('active'));
      btn.classList.add('active');
      renderCourseYear(Number(btn.getAttribute('data-year')));
    });
  });

  // --- Consulta de Aprovação (#verify-form) ---
  const verifyForm = document.getElementById('verify-form');
  const errorBox = document.getElementById('error-box');
  const submitBtn = document.getElementById('submit-btn');
  const successCard = document.getElementById('success-card');

  verifyForm?.addEventListener('submit', async (e) => {
    e.preventDefault();
    errorBox?.classList.add('hidden');

    const nomeInput = document.getElementById('nome');
    const inscInput = document.getElementById('inscricao');
    const cursoSelect = document.getElementById('verify-course') || document.getElementById('verify-curso');

    const nome = (nomeInput?.value || '').trim();
    const inscricao = (inscInput?.value || '').trim();
    const curso = cursoSelect
      ? cursoSelect.value || 'all'
      : state.page === 'course' && (state.pageCourse === 'informatica' || state.pageCourse === 'gastronomia')
        ? state.pageCourse
        : 'all';

    if (nome.length < 3) {
      if (errorBox) {
        errorBox.textContent = 'Informe seu nome completo igual à lista oficial do IFRN Campus Touros.';
        errorBox.classList.remove('hidden');
      }
      return;
    }

    if (submitBtn) submitBtn.disabled = true;
    submitBtn?.querySelector('.btn-spinner')?.classList.remove('hidden');

    try {
      const res = await fetch('/api/verify', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ nome, inscricao, curso }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Não encontrado na lista oficial de aprovados.');

      const stu = data.student || {};
      const stuCourse = normalizeCourseParam(stu.curso, 'informatica');
      const courseDisp = getCourseDisplay(stuCourse);

      setText('approved-name', stu.nome);

      const qb = document.getElementById('approved-quota-badge');
      if (qb) {
        qb.textContent = `${stu.colocacao ? `${stu.colocacao} • ` : ''}${stu.cota || ''}`;
      }

      const cb = document.getElementById('approved-course-badge');
      if (cb) {
        cb.textContent = courseDisp.badge;
        cb.dataset.course = stuCourse;
        cb.classList.toggle('badge-gastro', stuCourse === 'gastronomia');
        cb.classList.toggle('badge-info', stuCourse === 'informatica');
      }

      const detailsEl = document.getElementById('approved-details');
      if (detailsEl) {
        const coloc = stu.colocacao ? ` • <strong>${escapeHtml(stu.colocacao)} lugar</strong>` : '';
        const escore = stu.escore ? ` • Escore: <strong>${escapeHtml(stu.escore)}</strong>` : '';
        detailsEl.innerHTML =
          `Aprovação confirmada em <strong>${escapeHtml(stu.curso_label || courseDisp.label)} — ${escapeHtml(stu.turno || 'Matutino')} (IFRN Campus Touros • 1ª Turma 2027.1)</strong> na modalidade <strong>${escapeHtml(stu.cota_label || stu.cota)}</strong>${coloc}${escore}.`;
      }

      const quizLink = document.getElementById('success-quiz-link');
      if (quizLink) {
        quizLink.href = `/quiz?curso=${stuCourse}`;
      }

      verifyForm.classList.add('hidden');
      successCard?.classList.remove('hidden');
    } catch (err) {
      if (errorBox) {
        errorBox.textContent = err.message || 'Erro ao consultar aprovação.';
        errorBox.classList.remove('hidden');
      }
    } finally {
      if (submitBtn) submitBtn.disabled = false;
      submitBtn?.querySelector('.btn-spinner')?.classList.add('hidden');
    }
  });

  document.getElementById('reset-verify-btn')?.addEventListener('click', () => {
    successCard?.classList.add('hidden');
    verifyForm?.classList.remove('hidden');
    verifyForm?.reset();
  });

  // --- Formulário de Personalidade + Export PNG/PDF + WhatsApp ---
  const profileForm = document.getElementById('profile-form');
  const profileFeedback = document.getElementById('profile-feedback');
  const personalityBox = document.getElementById('personality-result');

  profileForm?.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (profileFeedback) profileFeedback.className = 'hidden';

    const curso = state.page === 'quiz' ? state.quizCourse : normalizeCourseParam(state.pageCourse, 'informatica');
    const oracleMeta = getActiveOracleMeta(curso);
    const display = getCourseDisplay(curso);

    const payload = {
      nome: (document.getElementById('prof-nome')?.value || '').trim(),
      apelido: (document.getElementById('prof-apelido')?.value || '').trim(),
      cidade: (document.getElementById('prof-cidade')?.value || '').trim(),
      curso,
      area_interesse: document.getElementById('prof-area')?.value || '',
      respostas: { ...state.psychAnswers },
      expectativa: (document.getElementById('prof-expectativa')?.value || '').trim(),
      recado: (document.getElementById('prof-recado')?.value || '').trim(),
    };

    if (payload.nome.length < 2) {
      if (profileFeedback) {
        profileFeedback.textContent = 'Informe seu nome para gerar seu card e publicar no mural.';
        profileFeedback.className = 'alert-error';
      }
      return;
    }

    const missingIdx = state.psychQuestions.findIndex((q) => !state.psychAnswers[q.id]);
    if (missingIdx !== -1) {
      state.psychStep = missingIdx;
      renderPsychQuiz(state.psychQuestions);
      const missingCard = document.querySelector(
        `.psych-q-card[data-qid="${state.psychQuestions[missingIdx].id}"]`
      );
      missingCard?.classList.add('unanswered-highlight');
      missingCard?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      if (profileFeedback) {
        profileFeedback.textContent = `Responda a pergunta ${missingIdx + 1} de ${state.psychQuestions.length} para ${oracleMeta.name} revelar seu arquétipo completo.`;
        profileFeedback.className = 'alert-error';
      }
      return;
    }

    const btn = document.getElementById('profile-submit-btn');
    if (btn) btn.disabled = true;

    try {
      const res = await fetch('/api/profiles', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Erro ao publicar seu perfil.');

      const isAutoApproved = data.autoApproved !== false;
      if (isAutoApproved) {
        state.profiles.unshift(data.profile);
        renderProfiles(state.profiles);
      }

      const charsApi = getCharsApi();
      if (data.personality && personalityBox) {
        const resultCourse = normalizeCourseParam(data.profile?.curso || data.personality?.curso, curso);
        state.lastResult = { profile: data.profile, personality: data.personality };
        personalityBox.dataset.course = resultCourse;

        const avatarEl = document.getElementById('pers-avatar');
        if (avatarEl && charsApi) {
          avatarEl.innerHTML = charsApi.getCharacterSvg(data.personality.key, data.personality.title);
        }

        setText('pers-code', data.personality.code);
        setText(
          'pers-student-name',
          data.profile.apelido ? `${data.profile.nome} (${data.profile.apelido})` : data.profile.nome
        );
        setText('pers-title', data.personality.title);
        setText('pers-tagline', data.personality.tagline || '');
        setText('pers-conselho-label', display.conselhoTitle);
        setText('pers-conselho-badge', display.conselhoTitle.toUpperCase());

        const affEl = document.getElementById('pers-affinity');
        if (affEl) {
          if (data.personality.affinity) {
            affEl.textContent = `${data.personality.affinity}% DE AFINIDADE`;
            affEl.classList.remove('hidden');
          } else {
            affEl.classList.add('hidden');
          }
        }

        const secEl = document.getElementById('pers-secondary');
        if (secEl) {
          if (data.personality.secondary) {
            secEl.textContent = `Traço secundário: ${data.personality.secondary.short} (${data.personality.secondary.affinity}%)`;
            secEl.classList.remove('hidden');
          } else {
            secEl.classList.add('hidden');
          }
        }

        const dimsEl = document.getElementById('pers-dimensions');
        if (dimsEl) {
          const dims = data.personality.dimensions || [];
          if (dims.length) {
            dimsEl.innerHTML = `
              <div class="pers-dims-title">RAIO-X PSICOLÓGICO (6 DIMENSÕES)</div>
              <div class="pers-dims-grid">
                ${dims
                  .map(
                    (d) => `
                    <div class="pers-dim-item">
                      <div class="pers-dim-top">
                        <span>${escapeHtml(d.label)}</span>
                        <span>${Number(d.score)}%</span>
                      </div>
                      <div class="pers-dim-bar"><div class="pers-dim-fill" style="width:${Math.min(100, Math.max(0, Number(d.score)))}%"></div></div>
                    </div>
                  `
                  )
                  .join('')}
              </div>
            `;
            dimsEl.classList.remove('hidden');
          } else {
            dimsEl.classList.add('hidden');
          }
        }

        setText('pers-luz', data.personality.luz || data.personality.study || '');
        setText('pers-sombra', data.personality.sombra || '');
        setText('pers-conselho', data.personality.conselho || '');
        setText('pers-study', data.personality.study ? `“${data.personality.study}”` : '');

        const traitsEl = document.getElementById('pers-traits');
        if (traitsEl) {
          traitsEl.innerHTML = (data.personality.traits || [])
            .map((t) => `<span class="pixel-tag tag-gold-small">✦ ${escapeHtml(t)}</span>`)
            .join('');
        }

        const muralLink = document.getElementById('result-mural-link');
        if (muralLink) {
          muralLink.href = `/${resultCourse}#personalidades`;
        }

        personalityBox.classList.remove('hidden');
        personalityBox.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      }

      profileForm.reset();
      populateAreaInteresseSelect(curso);
      state.psychAnswers = {};
      state.psychStep = 0;
      renderPsychQuiz(state.psychQuestions);

      if (profileFeedback) {
        profileFeedback.textContent =
          data.autoApproved === false
            ? 'Seu card foi gerado! Baixe em PNG ou PDF. Ele entrará no mural assim que a redação aprovar.'
            : 'Card gerado e publicado! Baixe em PNG (Stories) ou PDF para compartilhar com a turma.';
        profileFeedback.className = 'alert-ok';
      }
    } catch (err) {
      if (profileFeedback) {
        profileFeedback.textContent = err.message || 'Erro ao enviar resultado.';
        profileFeedback.className = 'alert-error';
      }
    } finally {
      if (btn) btn.disabled = false;
    }
  });

  document.getElementById('download-png-btn')?.addEventListener('click', () => {
    const charsApi = getCharsApi();
    if (!state.lastResult || !charsApi) return;
    charsApi.downloadCardPng(state.lastResult.profile, state.lastResult.personality);
  });

  document.getElementById('download-pdf-btn')?.addEventListener('click', () => {
    const charsApi = getCharsApi();
    if (!state.lastResult || !charsApi) return;
    charsApi.downloadCardPdf(state.lastResult.profile, state.lastResult.personality);
  });

  document.getElementById('copy-pers-btn')?.addEventListener('click', async () => {
    if (!state.lastResult) return;
    const { profile, personality } = state.lastResult;
    const curso = normalizeCourseParam(profile.curso || personality.curso, state.quizCourse);
    const display = getCourseDisplay(curso);
    const who = profile.apelido ? `${profile.nome} (${profile.apelido})` : profile.nome;
    const emoji = curso === 'gastronomia' ? '🔥🍽️' : '💻⚡';
    const shareUrl = state.settings?.share_url || window.location.origin;
    const sombraBloco = personality.sombra ? `⚑ *Sombra:* ${personality.sombra}\n\n` : '\n';
    const tpl = state.settings?.share_template;
    const text = tpl
      ? tpl
          .replace(/\{emoji\}/g, emoji)
          .replace(/\{curso\}/g, display.label)
          .replace(/\{nome\}/g, who)
          .replace(/\{oraculo\}/g, display.oracleName)
          .replace(/\{arquetipo\}/g, personality.title)
          .replace(/\{afinidade\}/g, String(personality.affinity || 95))
          .replace(/\{luz\}/g, personality.luz || personality.study || '')
          .replace(/\{sombra_bloco\}/g, sombraBloco)
          .replace(/\{url\}/g, shareUrl)
      : `${emoji} *BAIXINHA NEWS • CALOUROS IFRN CAMPUS TOUROS 2027.1*\n` +
        `Curso: *${display.label} (1ª Turma Pioneira)*\n` +
        `Sou *${who}* e ${display.oracleName} revelou meu arquétipo: *${personality.title}* (${personality.affinity || 95}% de afinidade)!\n\n` +
        `✦ *Luz:* ${personality.luz || personality.study}\n` +
        sombraBloco +
        `E o seu, qual deu? Faz o teste no portal dos Calouros de Touros! ${shareUrl}`;

    try {
      await navigator.clipboard.writeText(text);
      const btn = document.getElementById('copy-pers-btn');
      if (btn) {
        const original = btn.dataset.originalLabel || btn.textContent;
        btn.dataset.originalLabel = original;
        btn.textContent = 'COPIADO PRO WHATSAPP!';
        setTimeout(() => {
          btn.textContent = original;
        }, 2400);
      }
    } catch {
      if (profileFeedback) {
        profileFeedback.textContent = 'Não foi possível copiar automaticamente. Tente baixar o card PNG!';
        profileFeedback.className = 'alert-error';
      }
    }
  });

  // --- Menu Mobile ---
  const navToggle = document.getElementById('nav-toggle');
  const navLinks = document.getElementById('nav-links');
  navToggle?.addEventListener('click', () => {
    if (!navLinks) return;
    const isOpen = navLinks.classList.toggle('open');
    navToggle.setAttribute('aria-expanded', String(isOpen));
  });
  navLinks?.querySelectorAll('a').forEach((link) => {
    link.addEventListener('click', () => {
      navLinks.classList.remove('open');
      navToggle?.setAttribute('aria-expanded', 'false');
    });
  });

  // --- Toggle Carrossel / Grade da Rede de Apoio ---
  const toggleCommBtn = document.getElementById('toggle-commission-view');
  toggleCommBtn?.addEventListener('click', () => {
    state.commissionGridMode = !state.commissionGridMode;
    toggleCommBtn.textContent = state.commissionGridMode ? 'VOLTAR AO CARROSSEL' : 'VER TODOS EM GRADE';
    renderCommission(state.commission);
  });

  // --- Navegação Centralizada (Hub na Tela Inicial — padrão INFOJC) ---
  function resolveHubSectionId(rawId) {
    if (!rawId) return 'home';
    const clean = String(rawId).replace(/^#/, '').trim();
    if (clean === 'courses-heading') return 'cursos';
    return clean;
  }

  function openHubSection(sectionId) {
    const hubHome = document.getElementById('hub-home');
    const backBar = document.getElementById('hub-back-bar');
    const backLabel = document.getElementById('hub-active-label');
    const sections = document.querySelectorAll('[data-hub-section]');
    if (!hubHome || !sections.length) return;

    const id = resolveHubSectionId(sectionId);

    if (!id || id === 'home') {
      hubHome.classList.remove('hidden');
      backBar?.classList.add('hidden');
      sections.forEach((sec) => sec.classList.add('hidden'));
      // Pausa o vídeo de boas-vindas ao voltar para o hub
      document.querySelectorAll('#boas-vindas video').forEach((v) => {
        try { v.pause(); } catch {}
      });
      window.scrollTo({ top: 0, behavior: 'smooth' });
      return;
    }

    const target = Array.from(sections).find((sec) => sec.dataset.hubSection === id);
    if (!target) return;

    hubHome.classList.add('hidden');
    sections.forEach((sec) => sec.classList.toggle('hidden', sec !== target));
    if (backBar) backBar.classList.remove('hidden');
    if (backLabel) backLabel.textContent = (target.dataset.hubTitle || id).toUpperCase();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  document.querySelectorAll('[data-hub-open]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const id = btn.dataset.hubOpen;
      history.replaceState(null, '', `#${id}`);
      openHubSection(id);
    });
  });

  document.querySelectorAll('[data-hub-link]').forEach((link) => {
    link.addEventListener('click', (e) => {
      const id = link.dataset.hubLink;
      if (document.getElementById('hub-home')) {
        e.preventDefault();
        const targetUrl = id === 'home' ? window.location.pathname : `#${id}`;
        history.replaceState(null, '', targetUrl);
        openHubSection(id);
      }
    });
  });

  document.getElementById('hub-back-btn')?.addEventListener('click', () => {
    history.replaceState(null, '', window.location.pathname);
    openHubSection('home');
  });

  window.addEventListener('hashchange', () => {
    if (!document.getElementById('hub-home')) return;
    const h = window.location.hash.replace('#', '');
    openHubSection(h || 'home');
  });

  // --- Init ---
  renderChecklist(DEFAULT_CHECKLIST);
  if (document.getElementById('hub-home') && window.location.hash) {
    openHubSection(window.location.hash);
  }
  loadSiteData().catch((err) => console.error('[BaixinhaNews]', err));
})();
