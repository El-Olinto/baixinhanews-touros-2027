/**
 * 24 Arquétipos 8-Bit Dual-Curso (12 Informática + 12 Gastronomia)
 * + Exportador Editorial Baixinha News em PNG (1080x1350) e PDF para Instagram Stories.
 *
 * Expõe window.BAIXINHA_CHARS para o portal dual-curso.
 */
(function () {
  const INFO_KEYS = [
    'criativo_madrugada',
    'resolvedor_bo',
    'estrategista',
    'curioso_sem_freio',
    'mente_analitica',
    'comunicador',
    'cafe_e_foco',
    'guardiao_empatico',
    'espirito_livre',
    'perfeccionista',
    'visionario',
    'diplomata',
  ];

  const GASTRO_KEYS = [
    'gastro_alquimista',
    'gastro_salva_servico',
    'gastro_chef_brigada',
    'gastro_explorador_temperos',
    'gastro_paladar_analitico',
    'gastro_anfitriao',
    'gastro_fogo_alto',
    'gastro_guardiao_sabor',
    'gastro_nomade_gourmet',
    'gastro_patissier',
    'gastro_visionario_potiguar',
    'gastro_sommelier_ponte',
  ];

  const ARCHETYPE_LABELS = {
    criativo_madrugada: 'Criativo da Madrugada',
    resolvedor_bo: 'Resolvedor de B.O.',
    estrategista: 'Estrategista do Grupo',
    curioso_sem_freio: 'Curioso Sem Freio',
    mente_analitica: 'Mente Analítica',
    comunicador: 'Comunicador da Turma',
    cafe_e_foco: 'Competitivo do Café & Foco',
    guardiao_empatico: 'Guardião Empático',
    espirito_livre: 'Espírito Livre',
    perfeccionista: 'Perfeccionista Silencioso',
    visionario: 'Visionário Idealista',
    diplomata: 'Diplomata / Ponte',
    gastro_alquimista: 'Alquimista da Cozinha',
    gastro_salva_servico: 'Salva-Serviço da Pressão',
    gastro_chef_brigada: 'Chef de Brigada',
    gastro_explorador_temperos: 'Explorador de Temperos',
    gastro_paladar_analitico: 'Paladar Analítico',
    gastro_anfitriao: 'Anfitrião do Salão',
    gastro_fogo_alto: 'Fogo Alto & Foco',
    gastro_guardiao_sabor: 'Guardião do Sabor Afetivo',
    gastro_nomade_gourmet: 'Nômade Gourmet',
    gastro_patissier: 'Pâtissier de Precisão',
    gastro_visionario_potiguar: 'Visionário da Cozinha Potiguar',
    gastro_sommelier_ponte: 'Harmonizador / Ponte',
  };

  const CUSTOM_AVATAR_PNGS = {};
  const CUSTOM_AVATAR_GIFS = {};

  INFO_KEYS.forEach((key) => {
    CUSTOM_AVATAR_PNGS[key] = `/assets/avatars/info/${key}.png`;
    CUSTOM_AVATAR_GIFS[key] = `/assets/avatars/info/${key}_anim.gif`;
  });

  GASTRO_KEYS.forEach((key) => {
    CUSTOM_AVATAR_PNGS[key] = `/assets/avatars/gastro/${key}.png`;
    CUSTOM_AVATAR_GIFS[key] = `/assets/avatars/gastro/${key}_anim.gif`;
  });

  function isGastroKey(key) {
    return String(key || '').trim().toLowerCase().startsWith('gastro_');
  }

  function resolveArchetypeKey(key, courseHint) {
    const k = String(key || '').trim();
    if (CUSTOM_AVATAR_GIFS[k] || CUSTOM_AVATAR_PNGS[k]) return k;
    if (isGastroKey(k) || String(courseHint || '').toLowerCase() === 'gastronomia') {
      return 'gastro_alquimista';
    }
    return 'criativo_madrugada';
  }

  function escapeAttr(str) {
    return String(str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function getCharacterSvg(key, altText) {
    const resolved = resolveArchetypeKey(key);
    const animSrc = CUSTOM_AVATAR_GIFS[resolved];
    const pngSrc = CUSTOM_AVATAR_PNGS[resolved];
    const label = altText || ARCHETYPE_LABELS[resolved] || resolved;
    return `<img class="px-avatar-svg" src="${animSrc}" alt="${escapeAttr(label)}" loading="lazy" onerror="this.onerror=null;this.src='${pngSrc}';" />`;
  }

  function getCharacterDataUrl(key, courseHint) {
    const resolved = resolveArchetypeKey(key, courseHint);
    return CUSTOM_AVATAR_PNGS[resolved];
  }

  function loadImage(src) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      img.crossOrigin = 'anonymous';
      img.onload = () => resolve(img);
      img.onerror = () => reject(new Error(`Falha ao carregar imagem: ${src}`));
      img.src = src;
    });
  }

  async function loadImageOptional(src) {
    try {
      return await loadImage(src);
    } catch {
      return null;
    }
  }

  async function waitForFonts() {
    if (!document.fonts || !document.fonts.ready) return;
    try {
      await Promise.race([
        document.fonts.ready,
        new Promise((resolve) => setTimeout(resolve, 900)),
      ]);
    } catch {
      // Ignora erro de font loading e segue com fontes disponíveis
    }
  }

  function wrapText(ctx, text, maxWidth) {
    const words = String(text || '').trim().split(/\s+/).filter(Boolean);
    if (!words.length) return [];
    const lines = [];
    let cur = '';
    for (const w of words) {
      const test = cur ? `${cur} ${w}` : w;
      if (ctx.measureText(test).width > maxWidth && cur) {
        lines.push(cur);
        cur = w;
      } else {
        cur = test;
      }
    }
    if (cur) lines.push(cur);
    return lines;
  }

  function clampLines(ctx, lines, maxLines, maxWidth) {
    if (lines.length <= maxLines) return lines;
    const sliced = lines.slice(0, maxLines);
    let last = sliced[maxLines - 1];
    while (last.length > 3 && ctx.measureText(`${last}…`).width > maxWidth) {
      last = last.slice(0, -1).trimEnd();
    }
    sliced[maxLines - 1] = `${last}…`;
    return sliced;
  }

  function drawRoundedRect(ctx, x, y, w, h, r) {
    const radius = Math.min(r, w / 2, h / 2);
    ctx.beginPath();
    ctx.moveTo(x + radius, y);
    ctx.arcTo(x + w, y, x + w, y + h, radius);
    ctx.arcTo(x + w, y + h, x, y + h, radius);
    ctx.arcTo(x, y + h, x, y, radius);
    ctx.arcTo(x, y, x + w, y, radius);
    ctx.closePath();
  }

  function detectCourse(profile, personality) {
    const raw = String(profile?.curso || personality?.curso || '').trim().toLowerCase();
    if (raw === 'gastronomia') return 'gastronomia';
    if (raw === 'informatica') return 'informatica';
    if (isGastroKey(personality?.key || profile?.personalidade_key)) return 'gastronomia';
    return 'informatica';
  }

  async function renderPersonalityCardCanvas(profile, personality) {
    await waitForFonts();

    const W = 1080;
    const H = 1350;
    const canvas = document.createElement('canvas');
    canvas.width = W;
    canvas.height = H;
    const ctx = canvas.getContext('2d');

    const safeProfile = profile || {};
    const safePers = personality || {};
    const curso = detectCourse(safeProfile, safePers);
    const isGastro = curso === 'gastronomia';

    const MAGENTA = '#E00064';
    const MAGENTA_SOFT = '#FF4D94';
    const ACCENT = isGastro ? '#FF9F1C' : '#00D2FF';
    const ACCENT_RGBA_SOFT = isGastro ? 'rgba(255, 159, 28, 0.16)' : 'rgba(0, 210, 255, 0.16)';
    const ACCENT_RGBA_BORDER = isGastro ? 'rgba(255, 159, 28, 0.52)' : 'rgba(0, 210, 255, 0.52)';
    const COURSE_TAG = isGastro
      ? 'GASTRONOMIA • CHEF BRASA'
      : 'INFORMÁTICA PARA INTERNET • PYTHOS';
    const ORACLE_REVEAL_LABEL = isGastro
      ? 'ARQUÉTIPO REVELADO PELO CHEF BRASA'
      : 'ARQUÉTIPO REVELADO PELO PYTHOS';

    // 1. Fundo editorial escuro Baixinha News (#120914 -> #1E0F24)
    const bg = ctx.createLinearGradient(0, 0, W, H);
    bg.addColorStop(0, '#120914');
    bg.addColorStop(0.52, '#1E0F24');
    bg.addColorStop(1, '#120914');
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, W, H);

    // Glows editoriais sutis (Magenta + Acento do Curso)
    const topGlow = ctx.createRadialGradient(W * 0.5, 290, 40, W * 0.5, 290, 480);
    topGlow.addColorStop(0, isGastro ? 'rgba(255, 159, 28, 0.18)' : 'rgba(0, 210, 255, 0.18)');
    topGlow.addColorStop(0.55, 'rgba(224, 0, 100, 0.08)');
    topGlow.addColorStop(1, 'rgba(18, 9, 20, 0)');
    ctx.fillStyle = topGlow;
    ctx.fillRect(0, 110, W, 620);

    const bottomGlow = ctx.createRadialGradient(W * 0.85, H - 220, 20, W * 0.85, H - 220, 420);
    bottomGlow.addColorStop(0, 'rgba(224, 0, 100, 0.14)');
    bottomGlow.addColorStop(1, 'rgba(18, 9, 20, 0)');
    ctx.fillStyle = bottomGlow;
    ctx.fillRect(0, H - 620, W, 620);

    // Grid editorial discreto
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.045)';
    ctx.lineWidth = 1;
    const step = 45;
    for (let x = 0; x <= W; x += step) {
      ctx.beginPath();
      ctx.moveTo(x, 118);
      ctx.lineTo(x, H - 82);
      ctx.stroke();
    }
    for (let y = 118; y <= H - 82; y += step) {
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(W, y);
      ctx.stroke();
    }

    // 2. Faixa superior sólida #E00064 + Logo real Baixinha News + Selo Touros 2027.1
    const HEADER_H = 116;
    ctx.fillStyle = MAGENTA;
    ctx.fillRect(0, 0, W, HEADER_H);

    // Linha fina de acento do curso abaixo da barra magenta
    ctx.fillStyle = ACCENT;
    ctx.fillRect(0, HEADER_H, W, 5);

    const [logoImg, markXImg, avatarImg] = await Promise.all([
      loadImageOptional('/assets/logo-baixinha-news.png'),
      loadImageOptional('/assets/logo-baixinha-x.png'),
      loadImageOptional(getCharacterDataUrl(safePers.key || safeProfile.personalidade_key, curso)),
    ]);

    if (logoImg && logoImg.naturalWidth > 0) {
      const targetH = 56;
      const targetW = Math.round((logoImg.naturalWidth / logoImg.naturalHeight) * targetH);
      ctx.drawImage(logoImg, 48, Math.round((HEADER_H - targetH) / 2), targetW, targetH);
    } else {
      ctx.textAlign = 'left';
      ctx.fillStyle = '#FFFFFF';
      ctx.font = '800 38px "Montserrat", "Plus Jakarta Sans", sans-serif';
      ctx.fillText('baixinha news', 48, 72);
    }

    // Selo oficial à direita na barra magenta
    ctx.textAlign = 'right';
    ctx.fillStyle = 'rgba(255, 255, 255, 0.88)';
    ctx.font = '700 18px "Space Mono", monospace';
    ctx.fillText('EDIÇÃO HISTÓRICA • PORTAL DOS CALOUROS', W - 48, 48);
    ctx.fillStyle = '#FFFFFF';
    ctx.font = '700 22px "Space Mono", monospace';
    ctx.fillText('IFRN CAMPUS TOUROS • 1ª TURMA 2027.1', W - 48, 82);

    // 3. Tag do curso & Oráculo
    const pillY = 148;
    ctx.font = '700 21px "Space Mono", monospace';
    const courseTagText = `●  ${COURSE_TAG}`;
    const coursePillW = Math.min(W - 120, ctx.measureText(courseTagText).width + 54);
    drawRoundedRect(ctx, (W - coursePillW) / 2, pillY, coursePillW, 44, 22);
    ctx.fillStyle = ACCENT_RGBA_SOFT;
    ctx.fill();
    ctx.strokeStyle = ACCENT_RGBA_BORDER;
    ctx.lineWidth = 2;
    ctx.stroke();

    ctx.textAlign = 'center';
    ctx.fillStyle = ACCENT;
    ctx.fillText(courseTagText, W / 2, pillY + 29);

    // Detalhes editoriais discretos nas laterais
    ctx.font = '700 32px "Space Mono", monospace';
    ctx.fillStyle = 'rgba(255, 255, 255, 0.22)';
    ctx.textAlign = 'left';
    ctx.fillText(isGastro ? '✦ 2027.1' : '</>', 56, 365);
    ctx.textAlign = 'right';
    ctx.fillText(isGastro ? 'TOUROS' : '{ }', W - 56, 365);

    // 4. Moldura editorial nítida + Sprite 8-bit 300x300 (imageSmoothingEnabled = false)
    const avSize = 300;
    const framePad = 14;
    const frameSize = avSize + framePad * 2;
    const frameX = (W - frameSize) / 2;
    const frameY = 216;

    ctx.save();
    ctx.shadowColor = 'rgba(0, 0, 0, 0.55)';
    ctx.shadowBlur = 32;
    ctx.shadowOffsetY = 12;
    drawRoundedRect(ctx, frameX, frameY, frameSize, frameSize, 26);
    ctx.fillStyle = '#1B0F1F';
    ctx.fill();
    ctx.restore();

    drawRoundedRect(ctx, frameX, frameY, frameSize, frameSize, 26);
    ctx.strokeStyle = ACCENT;
    ctx.lineWidth = 4;
    ctx.stroke();

    // Filete interno sutil
    drawRoundedRect(ctx, frameX + 7, frameY + 7, frameSize - 14, frameSize - 14, 20);
    ctx.strokeStyle = 'rgba(224, 0, 100, 0.48)';
    ctx.lineWidth = 1.5;
    ctx.stroke();

    if (avatarImg && avatarImg.naturalWidth > 0) {
      ctx.save();
      drawRoundedRect(ctx, frameX + framePad, frameY + framePad, avSize, avSize, 16);
      ctx.clip();
      ctx.imageSmoothingEnabled = false;
      ctx.drawImage(avatarImg, frameX + framePad, frameY + framePad, avSize, avSize);
      ctx.restore();
    }

    // Badge de afinidade no canto superior direito da moldura (se presente)
    if (safePers.affinity) {
      const affText = `${safePers.affinity}% MATCH`;
      ctx.font = '700 18px "Space Mono", monospace';
      const affW = ctx.measureText(affText).width + 28;
      drawRoundedRect(ctx, frameX + frameSize - affW + 18, frameY - 14, affW, 36, 18);
      ctx.fillStyle = MAGENTA;
      ctx.fill();
      ctx.strokeStyle = '#FFFFFF';
      ctx.lineWidth = 2;
      ctx.stroke();
      ctx.textAlign = 'center';
      ctx.fillStyle = '#FFFFFF';
      ctx.fillText(affText, frameX + frameSize - affW / 2 + 18, frameY + 10);
    }

    // 5. Pílula do Código do Arquétipo (Fundo sólido acento + texto #120914 WCAG AAA)
    const codeY = frameY + frameSize + 24;
    const codeText = String(safePers.code || 'LAUDO OFICIAL • BAIXINHA NEWS').toUpperCase();
    ctx.font = '700 20px "Space Mono", monospace';
    const codeW = Math.min(W - 120, ctx.measureText(codeText).width + 48);
    drawRoundedRect(ctx, (W - codeW) / 2, codeY, codeW, 42, 10);
    ctx.fillStyle = ACCENT;
    ctx.fill();
    ctx.textAlign = 'center';
    ctx.fillStyle = '#120914';
    ctx.fillText(codeText, W / 2, codeY + 28);

    // 6. Nome do Calouro
    const rawDisplayName = safeProfile.apelido
      ? `${safeProfile.nome || 'Calouro(a)'} (${safeProfile.apelido})`
      : safeProfile.nome || 'Calouro(a) 2027.1';

    ctx.fillStyle = '#FFFFFF';
    ctx.font = '800 38px "Montserrat", "Plus Jakarta Sans", sans-serif';
    const nameLines = clampLines(ctx, wrapText(ctx, rawDisplayName.toUpperCase(), W - 120), 2, W - 120);
    let y = codeY + 86;
    for (const line of nameLines) {
      ctx.fillText(line, W / 2, y);
      y += 44;
    }

    // Subtítulo do Oráculo
    ctx.fillStyle = MAGENTA_SOFT;
    ctx.font = '700 19px "Space Mono", monospace';
    ctx.fillText(ORACLE_REVEAL_LABEL, W / 2, y + 6);
    y += 56;

    // 7. Título do Arquétipo
    ctx.fillStyle = ACCENT;
    ctx.font = '800 44px "Montserrat", "Plus Jakarta Sans", sans-serif';
    const titleText = safePers.title || safeProfile.personalidade || 'Pioneiro(a) de Touros';
    const titleLines = clampLines(ctx, wrapText(ctx, titleText, W - 110), 2, W - 110);
    for (const line of titleLines) {
      ctx.fillText(line, W / 2, y);
      y += 50;
    }

    // 8. Bloco editorial de ✦ LUZ e ⚑ SOMBRA
    const boxX = 64;
    const boxW = W - 128;
    const boxY = y + 4;
    const footerTop = H - 82;
    const traitsReserve = 104;
    const maxBoxH = Math.max(190, footerTop - traitsReserve - boxY);

    ctx.font = '500 22px "Plus Jakarta Sans", sans-serif';
    const textMaxW = boxW - 72;
    const luzBody = safePers.luz || safePers.study || 'Pronto(a) para inaugurar a 1ª turma histórica do IFRN Campus Touros!';
    const sombraBody = safePers.sombra || '';

    const maxLuzLines = maxBoxH < 245 ? 3 : 4;
    const maxSombraLines = maxBoxH < 245 ? 2 : 3;

    const luzLines = clampLines(ctx, wrapText(ctx, `✦ LUZ: ${luzBody}`, textMaxW), maxLuzLines, textMaxW);
    const sombraLines = sombraBody
      ? clampLines(ctx, wrapText(ctx, `⚑ SOMBRA: ${sombraBody}`, textMaxW), maxSombraLines, textMaxW)
      : [];

    const lineH = 30;
    const neededH = 44 + luzLines.length * lineH + (sombraLines.length ? 16 + sombraLines.length * lineH : 0) + 22;
    const boxH = Math.min(maxBoxH, Math.max(176, neededH));

    drawRoundedRect(ctx, boxX, boxY, boxW, boxH, 20);
    ctx.fillStyle = 'rgba(27, 15, 31, 0.92)';
    ctx.fill();
    ctx.strokeStyle = '#3D2446';
    ctx.lineWidth = 2.5;
    ctx.stroke();

    // Filete vertical editorial #E00064
    drawRoundedRect(ctx, boxX + 20, boxY + 22, 8, boxH - 44, 4);
    ctx.fillStyle = MAGENTA;
    ctx.fill();

    ctx.textAlign = 'left';
    let sy = boxY + 50;
    ctx.fillStyle = '#FFFFFF';
    ctx.font = '500 22px "Plus Jakarta Sans", sans-serif';
    for (const line of luzLines) {
      ctx.fillText(line, boxX + 46, sy);
      sy += lineH;
    }

    if (sombraLines.length) {
      sy += 14;
      ctx.fillStyle = '#FFB3CF';
      for (const line of sombraLines) {
        ctx.fillText(line, boxX + 46, sy);
        sy += lineH;
      }
    }

    // 9. Traits & Metadados (Área de interesse + Cidade)
    let ty = boxY + boxH + 38;
    const traits = Array.isArray(safePers.traits) ? safePers.traits.slice(0, 3) : [];
    if (traits.length) {
      ctx.textAlign = 'center';
      ctx.font = '700 19px "Space Mono", monospace';
      ctx.fillStyle = ACCENT;
      ctx.fillText(traits.map((t) => `✦ ${t}`).join('   '), W / 2, ty);
      ty += 34;
    }

    const metaParts = [safeProfile.area_interesse, safeProfile.cidade].filter(Boolean);
    if (metaParts.length && ty < footerTop - 16) {
      ctx.textAlign = 'center';
      ctx.font = '600 20px "Plus Jakarta Sans", sans-serif';
      ctx.fillStyle = '#DDD2E0';
      ctx.fillText(metaParts.join('  •  '), W / 2, ty);
    }

    // 10. Rodapé Institucional Baixinha News
    ctx.fillStyle = '#0B050D';
    ctx.fillRect(0, footerTop, W, H - footerTop);
    ctx.fillStyle = MAGENTA;
    ctx.fillRect(0, footerTop, W, 3);

    if (markXImg && markXImg.naturalWidth > 0) {
      ctx.drawImage(markXImg, 44, footerTop + 18, 46, 46);
    }

    ctx.textAlign = 'center';
    ctx.font = '700 21px "Space Mono", monospace';
    ctx.fillStyle = '#FFFFFF';
    ctx.fillText('BAIXINHA NEWS • CALOUROS IFRN TOUROS 2027.1', W / 2 + 12, footerTop + 49);

    return canvas;
  }

  function slugifyName(name) {
    return (
      String(name || 'calouro')
        .normalize('NFD')
        .replace(/[\u0300-\u036f]/g, '')
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, '-')
        .replace(/(^-|-$)/g, '') || 'calouro'
    );
  }

  function buildExportFilename(profile, personality, ext) {
    const curso = detectCourse(profile, personality);
    const slug = slugifyName(profile?.nome);
    return `baixinhanews-touros-${curso}-${slug}.${ext}`;
  }

  async function downloadCardPng(profile, personality) {
    const canvas = await renderPersonalityCardCanvas(profile, personality);
    const link = document.createElement('a');
    link.download = buildExportFilename(profile, personality, 'png');
    link.href = canvas.toDataURL('image/png');
    link.click();
  }

  function buildPdfFromJpeg(jpegBytes, imgW, imgH) {
    const pageW = 595.28;
    const pageH = (pageW * imgH) / imgW;

    const enc = new TextEncoder();
    const chunks = [];
    const offsets = [0];
    let length = 0;

    const pushStr = (s) => {
      const b = enc.encode(s);
      chunks.push(b);
      length += b.length;
    };
    const pushBytes = (b) => {
      chunks.push(b);
      length += b.length;
    };
    const startObj = (id) => {
      offsets[id] = length;
      pushStr(`${id} 0 obj\n`);
    };

    pushStr('%PDF-1.4\n%\xFF\xFF\xFF\xFF\n');

    startObj(1);
    pushStr('<< /Type /Catalog /Pages 2 0 R >>\nendobj\n');

    startObj(2);
    pushStr('<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n');

    startObj(3);
    pushStr(
      `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${pageW.toFixed(2)} ${pageH.toFixed(2)}] /Resources << /XObject << /Im0 4 0 R >> >> /Contents 5 0 R >>\nendobj\n`
    );

    startObj(4);
    pushStr(
      `<< /Type /XObject /Subtype /Image /Width ${imgW} /Height ${imgH} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${jpegBytes.length} >>\nstream\n`
    );
    pushBytes(jpegBytes);
    pushStr('\nendstream\nendobj\n');

    const contentStream = `q\n${pageW.toFixed(2)} 0 0 ${pageH.toFixed(2)} 0 0 cm\n/Im0 Do\nQ\n`;
    startObj(5);
    pushStr(`<< /Length ${contentStream.length} >>\nstream\n${contentStream}endstream\nendobj\n`);

    const xrefStart = length;
    pushStr('xref\n0 6\n0000000000 65535 f \n');
    for (let i = 1; i <= 5; i++) {
      pushStr(`${String(offsets[i]).padStart(10, '0')} 00000 n \n`);
    }
    pushStr(`trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n${xrefStart}\n%%EOF`);

    return new Blob(chunks, { type: 'application/pdf' });
  }

  async function downloadCardPdf(profile, personality) {
    const canvas = await renderPersonalityCardCanvas(profile, personality);
    const dataUrl = canvas.toDataURL('image/jpeg', 0.92);
    const b64 = dataUrl.split(',')[1];
    const bin = atob(b64);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);

    const blob = buildPdfFromJpeg(bytes, canvas.width, canvas.height);
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.download = buildExportFilename(profile, personality, 'pdf');
    link.href = url;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
  }

  const api = {
    INFO_KEYS,
    GASTRO_KEYS,
    CUSTOM_AVATAR_PNGS,
    CUSTOM_AVATAR_GIFS,
    isGastroKey,
    getCharacterSvg,
    getCharacterDataUrl,
    renderPersonalityCardCanvas,
    downloadCardPng,
    downloadCardPdf,
  };

  window.BAIXINHA_CHARS = api;
})();
