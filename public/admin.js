/**
 * Painel Administrativo Multi-Curso • Portal dos Calouros IFRN Campus Touros 2027.1 (Baixinha News)
 * 100% sincronizado com public/admin.html e o contrato /api/admin/* multi-curso.
 */
(function () {
  const SETTING_KEYS = [
    'hero_badge',
    'hero_title',
    'hero_script',
    'hero_subtitle',
    'notice_banner',
    'ifrn_portal_url',
    'funcern_url',
    'govbr_matricula_url',
    'instagram_url',
    'campus_email',
    'campus_address',
  ];

  const adminState = {
    username: '',
    settings: {},
    students: [],
    profiles: [],
    commission: [],
    faq: [],
    courses: {},
    quotaLabels: {},
    studentsCourseFilter: 'all',
    profilesCourseFilter: 'all',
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

  function $(id, fallbackId) {
    return document.getElementById(id) || (fallbackId ? document.getElementById(fallbackId) : null);
  }

  function esc(str) {
    return String(str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function setText(id, val) {
    const el = document.getElementById(id);
    if (el && val !== undefined && val !== null) {
      el.textContent = String(val);
    }
  }

  function formatCourseBadge(curso) {
    const c = String(curso || 'geral').toLowerCase();
    if (c === 'gastronomia') return '<span class="course-mini-badge badge-gastro">GASTRO</span>';
    if (c === 'informatica') return '<span class="course-mini-badge badge-info">INFO</span>';
    return '<span class="course-mini-badge badge-geral">GERAL</span>';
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

  function showInlineMessage(el, text, isError = false) {
    if (!el) return;
    el.textContent = text;
    el.className = isError ? 'alert-error' : 'alert-ok';
    el.classList.remove('hidden');
  }

  function readFileAsDataUrl(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = reject;
      reader.readAsDataURL(file);
    });
  }

  // --- Navegação por Abas (data-admin-tab/data-admin-panel + fallback data-tab/data-panel) ---
  function initAdminTabs() {
    const tabs = document.querySelectorAll('[data-admin-tab], .admin-tab[data-tab]');
    const panels = document.querySelectorAll('[data-admin-panel], .admin-panel[data-panel]');
    if (!tabs.length || !panels.length) return;

    const getTabKey = (el) => el.dataset.adminTab || el.dataset.tab || '';
    const getPanelKey = (el) => el.dataset.adminPanel || el.dataset.panel || '';

    const activate = (key) => {
      tabs.forEach((btn) => {
        const isActive = getTabKey(btn) === key;
        btn.classList.toggle('active', isActive);
        btn.setAttribute('aria-selected', String(isActive));
      });
      panels.forEach((panel) => {
        const match = getPanelKey(panel) === key;
        panel.classList.toggle('hidden', !match);
        panel.classList.toggle('active', match);
      });
    };

    tabs.forEach((btn) => {
      btn.addEventListener('click', () => activate(getTabKey(btn)));
    });

    const initial =
      Array.from(tabs).find((t) => t.classList.contains('active')) || tabs[0];
    if (initial) activate(getTabKey(initial));
  }

  // --- Carregamento do Dashboard ---
  async function loadDashboard() {
    const data = await api('/api/admin/dashboard');
    adminState.settings = data.settings || {};
    adminState.students = data.students || [];
    adminState.profiles = data.profiles || [];
    adminState.commission = data.commission || [];
    adminState.faq = data.faq || [];
    adminState.courses = data.courses || {};
    adminState.quotaLabels = data.quotaLabels || {};

    setText('admin-tab-students-count', adminState.students.length);
    setText('admin-tab-profiles-count', adminState.profiles.length);
    setText('admin-tab-commission-count', adminState.commission.length);
    setText('admin-tab-faq-count', adminState.faq.length);

    populateSettingsForm(adminState.settings);
    renderAdminStudents();
    renderAdminProfiles();
    renderAdminCommission();
    renderAdminFaq();
  }

  // --- 1. Settings ---
  function populateSettingsForm(settings) {
    const keys = new Set([...SETTING_KEYS, ...Object.keys(settings || {})]);
    keys.forEach((k) => {
      const el = document.getElementById(`set-${k}`);
      if (el) el.value = settings?.[k] ?? '';
    });

    document.querySelectorAll('[data-setting]').forEach((el) => {
      const k = el.dataset.setting;
      if (k && settings?.[k] !== undefined) el.value = settings[k];
    });
  }

  function bindSettingsForm() {
    const form = $('settings-form');
    if (!form) return;

    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const msg = $('settings-msg');
      if (msg) msg.className = 'hidden';

      const settings = {};
      form.querySelectorAll('[data-setting]').forEach((el) => {
        if (el.dataset.setting) settings[el.dataset.setting] = el.value;
      });

      const keys = new Set([...SETTING_KEYS, ...Object.keys(adminState.settings || {})]);
      keys.forEach((k) => {
        const el = document.getElementById(`set-${k}`);
        if (el) settings[k] = el.value;
      });

      try {
        await api('/api/admin/settings', {
          method: 'PUT',
          body: JSON.stringify({ settings }),
        });
        adminState.settings = { ...adminState.settings, ...settings };
        showInlineMessage(msg, 'Textos e links oficiais salvos com sucesso!');
      } catch (err) {
        showInlineMessage(msg, err.message || 'Erro ao salvar configurações.', true);
      }
    });
  }

  // --- 2. Aprovados Multi-Curso ---
  function bindStudentsFilter() {
    const filterEl = $('admin-students-filter', 'students-filter-course');
    if (!filterEl) return;

    if (filterEl.tagName === 'SELECT') {
      filterEl.addEventListener('change', () => {
        adminState.studentsCourseFilter = (filterEl.value || 'all').toLowerCase();
        renderAdminStudents();
      });
    } else {
      filterEl.querySelectorAll('[data-course]').forEach((btn) => {
        btn.addEventListener('click', () => {
          adminState.studentsCourseFilter = (btn.dataset.course || 'all').toLowerCase();
          filterEl.querySelectorAll('[data-course]').forEach((b) =>
            b.classList.toggle('active', b === btn)
          );
          renderAdminStudents();
        });
      });
    }
  }

  function renderAdminStudents() {
    const box = $('admin-students-list', 'students-list');
    const countEl = $('admin-students-count', 'students-count');
    if (!box) return;

    const filter = String(adminState.studentsCourseFilter || 'all').toLowerCase();
    const filtered =
      filter === 'all'
        ? adminState.students
        : adminState.students.filter((s) => String(s.curso || '').toLowerCase() === filter);

    if (countEl) countEl.textContent = String(filtered.length);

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
            <span style="display:inline-flex;gap:6px;margin-left:8px;vertical-align:middle;flex-wrap:wrap;">
              ${formatCourseBadge(s.curso)}
              <span class="quota-badge q-${esc(s.cota)}">${esc(s.cota)}</span>
              ${s.escore ? `<span class="mono-mini">Escore: ${esc(s.escore)}</span>` : ''}
            </span>
          </div>
          <button type="button" class="btn btn-sm btn-danger" data-del-stu="${s.id}">Remover</button>
        </div>
      `
      )
      .join('');

    box.querySelectorAll('[data-del-stu]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        btn.disabled = true;
        try {
          await api(`/api/admin/students/${btn.dataset.delStu}`, { method: 'DELETE' });
          await loadDashboard();
        } catch (err) {
          alert(err.message || 'Erro ao remover estudante.');
          btn.disabled = false;
        }
      });
    });
  }

  function bindStudentForm() {
    const form = $('student-form');
    if (!form) return;

    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const nome = ($('stu-nome')?.value || '').trim();
      const inscricao = ($('stu-insc', 'stu-inscricao')?.value || '').trim();
      const curso = $('stu-curso')?.value || 'informatica';
      const cota = $('stu-cota')?.value || 'AC';
      const colocacao = ($('stu-pos', 'stu-colocacao')?.value || '').trim();
      const escoreRaw = String($('stu-escore')?.value || '').trim().replace(',', '.');
      const escore = escoreRaw ? Math.max(0, Number(escoreRaw) || 0) : 0;

      if (nome.length < 3) return;

      try {
        await api('/api/admin/students', {
          method: 'POST',
          body: JSON.stringify({ nome, inscricao, curso, cota, colocacao, escore }),
        });
        form.reset();
        await loadDashboard();
      } catch (err) {
        alert(err.message || 'Erro ao adicionar aprovado.');
      }
    });
  }

  // --- 3. Moderação de Perfis (Mural de Calouros) ---
  function bindProfilesFilter() {
    const filterEl = $('admin-profiles-filter', 'profiles-filter-course');
    if (!filterEl) return;

    if (filterEl.tagName === 'SELECT') {
      filterEl.addEventListener('change', () => {
        adminState.profilesCourseFilter = (filterEl.value || 'all').toLowerCase();
        renderAdminProfiles();
      });
    } else {
      filterEl.querySelectorAll('[data-course]').forEach((btn) => {
        btn.addEventListener('click', () => {
          adminState.profilesCourseFilter = (btn.dataset.course || 'all').toLowerCase();
          filterEl.querySelectorAll('[data-course]').forEach((b) =>
            b.classList.toggle('active', b === btn)
          );
          renderAdminProfiles();
        });
      });
    }
  }

  function renderAdminProfiles() {
    const box = $('admin-profiles-list');
    const countEl = $('admin-profiles-count');
    if (!box) return;

    const filter = String(adminState.profilesCourseFilter || 'all').toLowerCase();
    const filtered =
      filter === 'all'
        ? adminState.profiles
        : adminState.profiles.filter((p) => String(p.curso || '').toLowerCase() === filter);

    if (countEl) countEl.textContent = String(filtered.length);

    if (!filtered.length) {
      box.innerHTML = '<p class="muted-small">Nenhuma apresentação enviada pelos calouros para este filtro.</p>';
      return;
    }

    box.innerHTML = filtered
      .map(
        (p) => `
        <div class="admin-row">
          <div style="flex:1;min-width:220px;">
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
              <strong>${esc(p.nome)}</strong>
              ${formatCourseBadge(p.curso)}
              ${p.personalidade ? `<span class="mono-mini">(${esc(p.personalidade)})</span>` : ''}
              ${!p.approved ? '<span class="mono-mini" style="color:#FF4D94;">[OCULTO]</span>' : ''}
            </div>
            <p class="muted-small">${esc([p.apelido, p.cidade, p.area_interesse].filter(Boolean).join(' • '))}</p>
            ${p.recado ? `<p class="muted-small" style="color:#fff;">“${esc(p.recado)}”</p>` : ''}
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            <button type="button" class="btn btn-sm ${p.approved ? 'btn-muted' : 'btn-gold'}" data-toggle-prof="${p.id}" data-next="${!p.approved}">
              ${p.approved ? 'Ocultar' : 'Aprovar'}
            </button>
            <button type="button" class="btn btn-sm btn-danger" data-del-prof="${p.id}">Excluir</button>
          </div>
        </div>
      `
      )
      .join('');

    box.querySelectorAll('[data-toggle-prof]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        btn.disabled = true;
        try {
          await api(`/api/admin/profiles/${btn.dataset.toggleProf}`, {
            method: 'PATCH',
            body: JSON.stringify({ approved: btn.dataset.next === 'true' }),
          });
          await loadDashboard();
        } catch (err) {
          alert(err.message || 'Erro ao atualizar perfil.');
          btn.disabled = false;
        }
      });
    });

    box.querySelectorAll('[data-del-prof]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        btn.disabled = true;
        try {
          await api(`/api/admin/profiles/${btn.dataset.delProf}`, { method: 'DELETE' });
          await loadDashboard();
        } catch (err) {
          alert(err.message || 'Erro ao excluir perfil.');
          btn.disabled = false;
        }
      });
    });
  }

  // --- 4. Modal de Recorte de Foto + Rede de Apoio ---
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
    const x = (size - drawW) / 2 + cropState.offsetX;
    const y = (size - drawH) / 2 + cropState.offsetY;

    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(cropState.img, x, y, drawW, drawH);

    setText('crop-zoom-value', `${Math.round(cropState.zoom * 100)}%`);
    const zoomRange = $('crop-zoom-range');
    if (zoomRange) zoomRange.value = String(cropState.zoom);
  }

  function setCropZoom(newZoom) {
    cropState.zoom = Math.max(0.4, Math.min(3.0, Number(newZoom) || 1));
    drawCropCanvas();
  }

  function openPhotoCropper({ memberId, nome, cargo, curso, sortOrder, src }) {
    const cropModal = $('photo-crop-modal');
    const cropCanvas = $('crop-canvas');
    if (!cropModal || !cropCanvas) return;

    const img = new Image();
    img.crossOrigin = 'anonymous';
    img.onload = () => {
      const size = cropCanvas.width || 400;
      cropState.memberId = memberId;
      cropState.nome = nome || '';
      cropState.cargo = cargo || '';
      cropState.curso = curso || 'geral';
      cropState.sortOrder = Number(sortOrder) || 99;
      cropState.img = img;
      cropState.baseCoverScale = Math.max(size / img.width, size / img.height);
      cropState.baseContainScale = Math.min(size / img.width, size / img.height);
      cropState.zoom = 1;
      cropState.offsetX = 0;
      cropState.offsetY = 0;

      setText('crop-member-name', cropState.nome || 'Integrante');
      cropModal.classList.remove('hidden');
      drawCropCanvas();
    };
    img.onerror = () => alert('Não foi possível abrir a imagem para recorte.');
    img.src = src;
  }

  function closePhotoCropper() {
    $('photo-crop-modal')?.classList.add('hidden');
    cropState.img = null;
  }

  function bindPhotoCropModal() {
    const cropStage = $('crop-stage');
    const cropCanvas = $('crop-canvas');

    cropStage?.addEventListener('pointerdown', (e) => {
      if (!cropState.img) return;
      cropState.dragging = true;
      cropState.lastX = e.clientX;
      cropState.lastY = e.clientY;
      cropStage.setPointerCapture?.(e.pointerId);
    });

    cropStage?.addEventListener('pointermove', (e) => {
      if (!cropState.dragging || !cropCanvas || !cropStage) return;
      const rect = cropStage.getBoundingClientRect();
      const ratio = (cropCanvas.width || 400) / (rect.width || 280);
      cropState.offsetX += (e.clientX - cropState.lastX) * ratio;
      cropState.offsetY += (e.clientY - cropState.lastY) * ratio;
      cropState.lastX = e.clientX;
      cropState.lastY = e.clientY;
      drawCropCanvas();
    });

    const stopDrag = () => {
      cropState.dragging = false;
    };
    cropStage?.addEventListener('pointerup', stopDrag);
    cropStage?.addEventListener('pointercancel', stopDrag);

    cropStage?.addEventListener(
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
      if (!cropCanvas || !cropState.memberId) return;
      const btn = $('crop-save-btn');
      if (btn) btn.disabled = true;
      try {
        const photoUrl = cropCanvas.toDataURL('image/jpeg', 0.88);
        await api(`/api/admin/commission/${cropState.memberId}`, {
          method: 'PUT',
          body: JSON.stringify({
            nome: cropState.nome,
            cargo: cropState.cargo,
            curso: cropState.curso,
            sort_order: cropState.sortOrder,
            photo_url: photoUrl,
          }),
        });
        closePhotoCropper();
        await loadDashboard();
      } catch (err) {
        alert(err.message || 'Erro ao salvar foto.');
      } finally {
        if (btn) btn.disabled = false;
      }
    });
  }

  function renderAdminCommission() {
    const box = $('admin-commission-list', 'commission-list');
    const countEl = $('admin-commission-count');
    if (!box) return;
    if (countEl) countEl.textContent = String(adminState.commission.length);

    if (!adminState.commission.length) {
      box.innerHTML = '<p class="muted-small">Nenhum integrante cadastrado na Rede de Apoio.</p>';
      return;
    }

    box.innerHTML = adminState.commission
      .map(
        (m) => `
        <div class="admin-row" style="align-items:center;">
          <div style="display:flex;align-items:center;gap:12px;flex:1;min-width:220px;">
            ${
              m.photo_url
                ? `<img src="${esc(m.photo_url)}" alt="${esc(m.nome)}" style="width:44px;height:44px;border-radius:10px;object-fit:cover;border:1.5px solid #E00064;" />`
                : `<div style="width:44px;height:44px;border-radius:10px;background:#25152B;display:grid;place-items:center;font-weight:700;color:#FF4D94;border:1.5px solid #593566;">FOTO</div>`
            }
            <div>
              <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                <strong>${esc(m.nome)}</strong>
                ${formatCourseBadge(m.curso)}
              </div>
              <div class="muted-small">${esc(m.cargo)}</div>
            </div>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
            ${
              m.photo_url
                ? `<button type="button" class="btn btn-sm btn-ghost-sm" data-adjust-comm="${m.id}">Ajustar Foto</button>`
                : ''
            }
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

    box.querySelectorAll('[data-adjust-comm]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const member = adminState.commission.find((x) => String(x.id) === String(btn.dataset.adjustComm));
        if (!member || !member.photo_url) return;
        openPhotoCropper({
          memberId: member.id,
          nome: member.nome,
          cargo: member.cargo,
          curso: member.curso,
          sortOrder: member.sort_order,
          src: member.photo_url,
        });
      });
    });

    box.querySelectorAll('[data-upload-comm]').forEach((input) => {
      input.addEventListener('change', async () => {
        const file = input.files?.[0];
        if (!file) return;
        const member = adminState.commission.find((x) => String(x.id) === String(input.dataset.uploadComm));
        if (!member) return;
        const src = await readFileAsDataUrl(file);
        input.value = '';
        openPhotoCropper({
          memberId: member.id,
          nome: member.nome,
          cargo: member.cargo,
          curso: member.curso,
          sortOrder: member.sort_order,
          src,
        });
      });
    });

    box.querySelectorAll('[data-del-comm]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        btn.disabled = true;
        try {
          await api(`/api/admin/commission/${btn.dataset.delComm}`, { method: 'DELETE' });
          await loadDashboard();
        } catch (err) {
          alert(err.message || 'Erro ao remover integrante.');
          btn.disabled = false;
        }
      });
    });
  }

  function bindCommissionForm() {
    const form = $('commission-form');
    if (!form) return;

    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const id = ($('comm-id')?.value || '').trim();
      const nome = ($('comm-nome')?.value || '').trim();
      const cargo = ($('comm-cargo')?.value || '').trim();
      const curso = $('comm-curso')?.value || 'geral';
      const sortOrder = Number($('comm-order')?.value) || 99;
      const photoUrl = ($('comm-photo-url')?.value || '').trim();

      if (nome.length < 2 || cargo.length < 2) return;

      try {
        if (id) {
          await api(`/api/admin/commission/${id}`, {
            method: 'PUT',
            body: JSON.stringify({ nome, cargo, curso, photo_url: photoUrl, sort_order: sortOrder }),
          });
        } else {
          await api('/api/admin/commission', {
            method: 'POST',
            body: JSON.stringify({ nome, cargo, curso, photo_url: photoUrl, sort_order: sortOrder }),
          });
        }
        form.reset();
        const idEl = $('comm-id');
        if (idEl) idEl.value = '';
        await loadDashboard();
      } catch (err) {
        alert(err.message || 'Erro ao salvar integrante.');
      }
    });
  }

  // --- 5. FAQ Multi-Curso ---
  function renderAdminFaq() {
    const box = $('admin-faq-list', 'faq-list-admin');
    const countEl = $('admin-faq-count');
    if (!box) return;
    if (countEl) countEl.textContent = String(adminState.faq.length);

    if (!adminState.faq.length) {
      box.innerHTML = '<p class="muted-small">Nenhuma dúvida cadastrada no FAQ.</p>';
      return;
    }

    box.innerHTML = adminState.faq
      .map(
        (item) => `
        <div class="admin-row">
          <div style="flex:1;min-width:220px;">
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
              <strong>${esc(item.question)}</strong>
              ${formatCourseBadge(item.curso)}
            </div>
            <p class="muted-small" style="margin-top:4px;">${esc(item.answer)}</p>
          </div>
          <button type="button" class="btn btn-sm btn-danger" data-del-faq="${item.id}">Excluir</button>
        </div>
      `
      )
      .join('');

    box.querySelectorAll('[data-del-faq]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        btn.disabled = true;
        try {
          await api(`/api/admin/faq/${btn.dataset.delFaq}`, { method: 'DELETE' });
          await loadDashboard();
        } catch (err) {
          alert(err.message || 'Erro ao excluir dúvida.');
          btn.disabled = false;
        }
      });
    });
  }

  function bindFaqForm() {
    const form = $('faq-form');
    if (!form) return;

    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const id = ($('faq-id')?.value || '').trim();
      const curso = $('faq-curso')?.value || 'geral';
      const question = ($('faq-q', 'faq-question')?.value || '').trim();
      const answer = ($('faq-a', 'faq-answer')?.value || '').trim();
      const sortOrder = Number($('faq-order')?.value) || 99;

      if (question.length < 3 || answer.length < 3) return;

      try {
        if (id) {
          await api(`/api/admin/faq/${id}`, {
            method: 'PUT',
            body: JSON.stringify({ question, answer, curso, sort_order: sortOrder }),
          });
        } else {
          await api('/api/admin/faq', {
            method: 'POST',
            body: JSON.stringify({ question, answer, curso, sort_order: sortOrder }),
          });
        }
        form.reset();
        const idEl = $('faq-id');
        if (idEl) idEl.value = '';
        await loadDashboard();
      } catch (err) {
        alert(err.message || 'Erro ao salvar dúvida.');
      }
    });
  }

  // --- Sessão & Login ---
  async function checkSession() {
    const loginSection = $('login-section');
    const dashSection = $('dash-section', 'dashboard-section');
    const logoutBtn = $('logout-btn');

    try {
      const me = await api('/api/admin/me');
      adminState.username = me.username || 'baixinhanews';
      setText('admin-username', adminState.username);
      loginSection?.classList.add('hidden');
      dashSection?.classList.remove('hidden');
      logoutBtn?.classList.remove('hidden');
      await loadDashboard();
    } catch {
      loginSection?.classList.remove('hidden');
      dashSection?.classList.add('hidden');
      logoutBtn?.classList.add('hidden');
    }
  }

  function bindAuthAndNav() {
    const loginForm = $('login-form');
    const logoutBtn = $('logout-btn');

    loginForm?.addEventListener('submit', async (e) => {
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
        loginForm.reset();
        await checkSession();
      } catch (err) {
        if (errEl) {
          errEl.textContent = err.message || 'Usuário ou senha inválidos.';
          errEl.classList.remove('hidden');
        }
      }
    });

    logoutBtn?.addEventListener('click', async () => {
      try {
        await api('/api/admin/logout', { method: 'POST' });
      } finally {
        await checkSession();
      }
    });

    // Menu mobile na barra do admin
    const navToggle = $('nav-toggle');
    const navLinks = $('nav-links');
    navToggle?.addEventListener('click', () => {
      if (!navLinks) return;
      const isOpen = navLinks.classList.toggle('open');
      navToggle.setAttribute('aria-expanded', String(isOpen));
    });
  }

  // --- Init ---
  initAdminTabs();
  bindAuthAndNav();
  bindSettingsForm();
  bindStudentsFilter();
  bindStudentForm();
  bindProfilesFilter();
  bindPhotoCropModal();
  bindCommissionForm();
  bindFaqForm();
  checkSession();
})();
