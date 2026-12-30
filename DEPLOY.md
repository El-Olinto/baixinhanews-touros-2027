# Guia de Deploy Alternativo — Baixinha News Touros 2027.1

O projeto já está **100% pronto para deploy em 1 clique** fora do Google Cloud Run (que bloqueia deploy via CLI no Starter Tier). Todos os arquivos de configuração já estão no repositório:

- **`vercel.json` + `api/index.py`** → Vercel (Recomendado nº 1)
- **`Dockerfile` + `.dockerignore` + `Procfile`** → Leapcell, Hugging Face Spaces, Railway, Fly.io e Cloud Run
- **`render.yaml`** → Render (fallback clássico, com `ADMIN_PASS: sync: false` por segurança)

---

## Comparativo Rápido (Grátis, sem cartão)

| Plataforma | Cartão? | Auto-deploy GitHub | Sono / Cold Start | Banco Recomendado |
| :--- | :---: | :---: | :---: | :--- |
| **Vercel** (Recomendado) | Não | Sim (a cada push) | Sem sono (Fluid Compute) | **Neon PostgreSQL** (`DATABASE_URL`) |
| **Leapcell** | Não | Sim | Rápido (serverless) | **Neon PostgreSQL** (`DATABASE_URL`) |
| **HF Spaces (Docker)** | Não | Via Action / Git | Dorme após 48h (2 vCPU / 16 GB) | **Neon PostgreSQL** ou **Firestore** |
| **Render** | Não | Sim | Dorme após 15 min (~50s wake) | **Neon PostgreSQL** (`DATABASE_URL`) |

> **Dica de Banco de Dados:** ao hospedar fora do Google Cloud (Vercel / Leapcell / Render), usar **Neon PostgreSQL** (`DATABASE_URL`, plano gratuito permanente) é muito mais simples do que autenticar o Firestore via Service Account JSON. O backend seleciona automaticamente:
> 1. `DATABASE_URL` → **PostgreSQL**
> 2. `FIRESTORE_DATABASE` → **Firestore** (ex.: `baixinha-touros-db` no Cloud Run)
> 3. Sem nenhum dos dois → **SQLite local** (`/tmp/baixinha_data/local.db` na Vercel)

---

## Opção 1 — Vercel (Recomendado)

1. Acesse [vercel.com/new](https://vercel.com/new) e entre com sua conta do GitHub (**El-Olinto**).
2. Importe o repositório **`El-Olinto/baixinhanews-touros-2027`**.
3. O `vercel.json` já cuida de tudo:
   - Rotas dinâmicas (`/`, `/informatica`, `/gastronomia`, `/quiz`, `/admin`, `/api/*`) passam pelo FastAPI.
   - Os arquivos estáticos (`public/assets/*`, vídeos, sprites, CSS e JS) saem direto pela CDN global da Vercel.
4. Em **Environment Variables**, adicione:
   - `DATABASE_URL` — sua string de conexão do **Neon PostgreSQL** (crie um banco grátis em `neon.tech` ou pela integração Neon no painel da Vercel)
   - `ADMIN_USER` — `baixinhanews`
   - `ADMIN_PASS` — senha forte do painel `/admin`
   - `SESSION_SECRET` — string aleatória longa
5. Clique em **Deploy**. A cada `git push` na `main`, o portal atualiza sozinho.

---

## Opção 2 — Leapcell / Railway / Hugging Face Spaces (Docker)

1. Conecte o repositório **`El-Olinto/baixinhanews-touros-2027`** na plataforma escolhida.
2. O **`Dockerfile`** e o **`Procfile`** na raiz já configuram Python `3.12-slim` + `uvicorn server:app --host 0.0.0.0 --port ${PORT:-8000}`.
3. Configure as mesmas variáveis acima (`DATABASE_URL`, `ADMIN_USER`, `ADMIN_PASS`, `SESSION_SECRET`).
   - Se mantiver **Firestore** em nuvem externa, defina `FIRESTORE_DATABASE=baixinha-touros-db` e `GOOGLE_APPLICATION_CREDENTIALS`.
   - No **Hugging Face Spaces**, defina também `PORT=7860`.
