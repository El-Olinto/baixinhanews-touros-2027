/**
 * Oráculos Dual-Curso • Portal dos Calouros IFRN Campus Touros 2027.1 (Baixinha News)
 * - Informática para Internet: Pythos, o Oráculo de Informática
 * - Gastronomia: Chef Brasa, o Oráculo da Cozinha
 *
 * Expõe window.BAIXINHA_ORACLES para o portal dual-curso.
 */
(function () {
  const ORACLES = {
    informatica: {
      id: 'pythos',
      course: 'informatica',
      name: 'Pythos, o Oráculo',
      badge: 'PYTHOS • O ORÁCULO DE INFORMÁTICA',
      alt: 'Pythos, o Oráculo de Informática',
      animSrc: '/assets/avatars/info/pythos_anim.gif',
      staticSrc: '/assets/avatars/info/pythos.png',
      accent: '#00D2FF',
      defaultIntro:
        'Saudações, pioneiro(a) de Informática para Internet do IFRN Campus Touros! Responda às 12 perguntas diante da minha bola de cristal para revelar sua Luz, sua Sombra e seu arquétipo 8-bit.',
      thinkingText: 'Conectando aos servidores da bola de cristal e cruzando seus sinais...',
      revealText:
        'Veredito compilado! Enxerguei sua Luz e sua Sombra com clareza. Preencha seus dados acima e clique no botão abaixo para revelar seu arquétipo 8-bit!',
    },
    gastronomia: {
      id: 'chef_brasa',
      course: 'gastronomia',
      name: 'Chef Brasa',
      badge: 'CHEF BRASA • O ORÁCULO DA COZINHA',
      alt: 'Chef Brasa, o Oráculo da Cozinha',
      animSrc: '/assets/avatars/gastro/chef_brasa_anim.gif',
      staticSrc: '/assets/avatars/gastro/chef_brasa.png',
      accent: '#FF9F1C',
      defaultIntro:
        'Chegue mais perto do caldeirão cristalino, calouro(a) de Gastronomia! Vou fazer 12 perguntas sinceras para ler o tempero da sua alma, sua Luz e sua Sombra.',
      thinkingText: 'Hmm... mexendo as brasas e sentindo as notas do seu tempero no vapor...',
      revealText:
        'O caldo reduziu até a essência! Enxerguei sua Luz e sua Sombra com nitidez. Preencha seus dados acima e clique abaixo para revelar seu arquétipo gastronômico 8-bit!',
    },
  };

  function normalizeCourse(course) {
    return String(course || 'informatica').trim().toLowerCase() === 'gastronomia'
      ? 'gastronomia'
      : 'informatica';
  }

  function normalizeMood(mood) {
    return ['asking', 'thinking', 'reveal'].includes(mood) ? mood : 'asking';
  }

  function getOracleMeta(course = 'informatica') {
    return ORACLES[normalizeCourse(course)];
  }

  function getOracleHtml(course = 'informatica', mood = 'asking') {
    const safeCourse = normalizeCourse(course);
    const safeMood = normalizeMood(mood);
    const oracle = ORACLES[safeCourse];

    return `
      <div class="pythos-pixel-frame oracle-pixel-frame oracle-${safeCourse} pythos-mood-${safeMood}" data-oracle="${oracle.id}" data-course="${safeCourse}">
        <img
          src="${oracle.animSrc}"
          alt="${oracle.alt}"
          class="pythos-pixel-img oracle-pixel-img"
          onerror="this.onerror=null;this.src='${oracle.staticSrc}';"
        />
      </div>
    `;
  }

  function getPythosSvg(mood = 'asking') {
    return getOracleHtml('informatica', mood);
  }

  const api = {
    ORACLES,
    getOracleMeta,
    getOracleHtml,
    getPythosSvg,
  };

  window.BAIXINHA_ORACLES = api;
})();
