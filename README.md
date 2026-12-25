# Baixinha News • Portal dos Calouros IFRN Campus Touros 2027.1

Portal editorial e interativo criado para celebrar e acolher a **1ª turma pioneira (2027.1 • Turno Matutino)** do **IFRN Campus Touros** (Portaria MEC nº 267/2026 • Edital nº 42/2026-PROEN/IFRN), contemplando simultaneamente os dois cursos técnicos integrados inaugurais:

- **Informática para Internet (Matutino)** — **30 aprovados** • Oráculo **Pythos** (12 arquétipos 8-bit)
- **Gastronomia (Matutino)** — **23 aprovados** • Oráculo **Chef Brasa** (12 arquétipos gastronômicos 8-bit)

Total oficial publicado: **53 calouros pioneiros** diferenciados por modalidade/cota (`AC`, `AC_PCD`, `LI_EP`, `LI_PPI`, `LI_PCD`, `LB_EP`, `LB_PPI`, `LB_PCD`).

---

## Principais Funcionalidades

- **Hub Editorial Baixinha News (`/`)**: edição histórica com números oficiais, telão animado dos 53 aprovados, vitrine dos 2 cursos, consulta unificada por nome/inscrição, mural filtrável por curso e cota, cronograma e checklist interativo de pré-matrícula Gov.br (`07 a 12/01/2027`), Rede de Apoio & Apadrinhamento e mural unificado da 1ª geração.
- **Páginas Exclusivas de Curso (`/informatica` e `/gastronomia`)**: identidade visual própria (Ciano Tech `#00D2FF` vs. Âmbar Fogo `#FF9F1C` sobre a base editorial Obsidian/Magenta `#E00064` do Baixinha News), lista de aprovados por cota, trilha curricular do 1º ao 4º ano, 12 arquétipos em pixel art e FAQ dedicado.
- **Quiz Dual-Curso dos Oráculos (`/quiz`)**: seletor instantâneo entre **Pythos** (`/quiz?curso=informatica`) e **Chef Brasa** (`/quiz?curso=gastronomia`), exame psicológico com 12 perguntas, motor psicométrico em 6 dimensões (similaridade do cosseno + distância euclidiana inversa), laudo de Luz, Sombra e Conselho do Oráculo, publicação no mural e **exportação de card editorial em PNG (1080×1350 para Instagram Stories) e PDF**.
- **Painel Administrativo Multi-Curso (`/admin`)**: autenticação por cookie `HttpOnly` assinado (HMAC-SHA256), gestão de textos/links do portal, CRUD de aprovados por curso, moderação do mural de calouros, gestão da Rede de Apoio com editor/recorte de foto 1:1 e gerenciamento de FAQ por curso.
- **Privacidade por Design**: nenhum número de inscrição em texto puro é armazenado no JSON público (`aprovados-touros-2027.json`) nem exposto na API `/api/site` — a verificação usa hashes `SHA-256` (`hash_name` e `hash_full`).

---

## Arquitetura do Projeto

```text
baixinhanews-touros-2027/
├── server.py                      # Backend FastAPI (API pública, Quiz, Auth/CRUD Admin, rotas HTML)
├── db.py                          # Camada de banco PostgreSQL (Render) + fallback automático SQLite local
├── extrair_ifrn_pdf.py            # Extrator oficial do PDF FUNCERN/IFRN -> aprovados-touros-2027.json
├── aprovados-touros-2027.json     # Seed oficial dos 53 aprovados (30 Info + 23 Gastro, sem inscrições puras)
├── render.yaml                    # Blueprint Render (Web Service Python + PostgreSQL gerenciado)
├── requirements.txt               # Dependências Python
├── docs/
│   ├── brand-system.json          # Design tokens oficiais Baixinha News + cursos
│   ├── informatica-content.json   # Oráculo Pythos, 12 arquétipos, 12 perguntas, trilha 1º-4º ano e FAQ
│   └── gastronomia-content.json   # Oráculo Chef Brasa, 12 arquétipos, 12 perguntas, trilha 1º-4º ano e FAQ
├── scripts/
│   └── gerar_avatares_gastro.py   # Gerador dos 13 sprites pixel-art 8-bit de Gastronomia (PNG + GIF)
└── public/
    ├── index.html                 # Hub Touros 2027.1
    ├── informatica.html           # Página Informática para Internet
    ├── gastronomia.html           # Página Gastronomia
    ├── quiz.html                  # Quiz Dual-Curso (Pythos & Chef Brasa)
    ├── admin.html                 # Painel Administrativo Multi-Curso
    ├── styles.css                 # Design System Baixinha News + temas dual-curso + modal crop 1:1
    ├── app.js                     # Lógica do Hub, páginas de curso e Quiz
    ├── admin.js                   # Lógica do Painel Admin e recorte de foto 1:1
    ├── pythos.js                  # Módulo visual dos Oráculos (Pythos & Chef Brasa)
    ├── characters.js              # Módulo dos 24 arquétipos + gerador de Cards PNG/PDF
    ├── favicon.svg
    └── assets/
        ├── logo-baixinha-news.png
        ├── logo-baixinha-x.png
        ├── emblema-informatica.svg
        ├── emblema-gastronomia.svg
        └── avatars/
            ├── info/              # Pythos + 12 arquétipos Informática (PNG + GIF animado)
            └── gastro/            # Chef Brasa + 12 arquétipos Gastronomia (PNG + GIF animado)
```

---

## Execução Local

### Pré-requisitos
- Python **3.11+** (recomendado 3.12)

### Passo a passo

```bash
# 1. Crie e ative o ambiente virtual
python3 -m venv .venv
source .venv/bin/activate

# 2. Instale as dependências
pip install -r requirements.txt

# 3. (Opcional) Defina credenciais de admin em um arquivo .env na raiz
cat <<'EOF' > .env
ADMIN_USER=baixinhanews
ADMIN_PASS=sua_senha_forte_aqui
SESSION_SECRET=gere_uma_chave_aleatoria_longa
EOF

# 4. Inicie o servidor FastAPI
uvicorn server:app --reload --host 0.0.0.0 --port 8000
```

Acesse localmente:
- Hub Touros: `http://localhost:8000/`
- Informática para Internet: `http://localhost:8000/informatica`
- Gastronomia: `http://localhost:8000/gastronomia`
- Quiz dos Oráculos: `http://localhost:8000/quiz`
- Painel Admin: `http://localhost:8000/admin`
- Healthcheck: `http://localhost:8000/api/health`

> Sem `DATABASE_URL` configurada, o backend cria automaticamente o banco SQLite em `data/local.db` e realiza o seed inicial dos 53 aprovados, configurações, FAQ e Rede de Apoio.

---

## Atualização da Lista Oficial via PDF (`extrair_ifrn_pdf.py`)

Sempre que o IFRN/FUNCERN publicar uma nova chamada ou retificação do **Edital nº 42/2026-PROEN/IFRN**, basta rodar o extrator oficial sobre o PDF baixado:

```bash
python extrair_ifrn_pdf.py /caminho/para/resultado_oficial_ifrn_2027.pdf
```

O script:
1. Localiza automaticamente as ofertas do **IFRN Campus Touros**:
   - `nº 100 Informática para Internet, forma INTEGRADA - Touros - Matutino`
   - `nº 101 Gastronomia, forma INTEGRADA - Touros - Matutino`
2. Ordena os aprovados por escore final decrescente (desempate alfabético) e calcula a colocação (`1º`, `2º`, ...).
3. Gera hashes `SHA-256` (`hash_name` e `hash_full`) sem jamais salvar números de inscrição em texto puro.
4. Atualiza `aprovados-touros-2027.json`.

---

## Deploy no Render

O projeto já inclui o blueprint [`render.yaml`](./render.yaml) pronto para publicação com **Web Service Python + PostgreSQL**:

1. Envie o repositório para o GitHub.
2. No painel do **Render**, clique em **New + → Blueprint** e conecte o repositório.
3. O Render provisionará automaticamente:
   - Serviço Web `baixinhanews-touros-2027` (`pip install -r requirements.txt` / `uvicorn server:app --host 0.0.0.0 --port $PORT`)
   - Banco PostgreSQL `baixinhanews-touros-db` vinculado via `DATABASE_URL`
   - `SESSION_SECRET` gerado automaticamente
4. **Recomendação de Segurança**: após criar o serviço no Render, altere `ADMIN_PASS` nas variáveis de ambiente do painel Render para uma senha forte exclusiva de produção.

---

## Créditos & Equipe

- **Realização & Cobertura Editorial**: **Baixinha News** (`@baixinhanews`)
- **Instituição**: **IFRN Campus Touros** — 1ª Turma Pioneira 2027.1 (Diretoria de Implantação — DIMP/TOU • Sede Provisória: Av. 27 de Março, Touros/RN, CEP 59584-000 • `gabin.tou@ifrn.edu.br`)
- **Concepção, Engenharia, Design Editorial, Pixel Art & Auditoria QA**: Equipe Editorial & Tecnologia **Baixinha News — Portal dos Calouros Touros 2027.1**
