# MANAS-AI

Ayurvedic **Manas Prakriti** (mental constitution) assessment, explained by the **AyurParam** language model.

> **Disclaimer.** MANAS-AI is a wellness and self-reflection prototype, not a medical or psychiatric diagnosis,
> and not a substitute for a doctor, therapist or prescribed treatment. The questionnaire, weights and type
> profiles are drafts awaiting review by the team's Ayurveda experts. If you are struggling, call
> **Tele-MANAS on 14416** (free, 24×7, India) or **112** in an emergency.

## Table of contents

- [Overview](#overview)
- [Features](#features)
- [How to use](#how-to-use)
- [How AyurParam is used](#how-ayurparam-is-used)
- [Architecture](#architecture)
- [Getting started](#getting-started)
- [Configuration](#configuration)
- [Project structure](#project-structure)
- [Testing and evaluation](#testing-and-evaluation)
- [Deployment](#deployment)
- [Classical sources](#classical-sources)
- [License](#license)
- [Contributing](#contributing)
- [Security](#security)

## Overview

Charaka Samhita describes three qualities of the mind (Gunas): **Sattva** (clarity, balance), **Rajas**
(activity, restlessness) and **Tamas** (heaviness, inertia). Their balance points to one of **16 classical
mental types** (Charaka Samhita, Sharira Sthana 4.36–40).

MANAS-AI turns this into a calm, six-minute reflection for adults aged 18 and over, in English and Hindi.
A transparent rule-based engine computes the result. AyurParam then explains it and answers questions,
grounded in classical verses that are shown with every answer.

## Features

- **Questionnaire:** 44 statements, one per screen, with save and resume. No sign-up.
- **Transparent result:** your Sattva / Rajas / Tamas balance, the classical types you are closest to, and why.
  A result can be *clear*, *leaning*, *mixed* or *unclear*, so a type is never forced. Careless answering
  (straight-lining, contradictions, rushing) is detected.
- **Explanation by AyurParam:** what the result means for daily life, with the classical passages it drew on.
- **Ask:** questions about your result or about Ayurveda in general. Follow-ups remember the conversation.
- **7-day Sattva plan:** small daily practices (food, routine, yoga, breathing, conduct), each linked to its
  classical source. Practices that clash with health conditions you mention are left out.
- **Safety:** help is always one tap away, distress messages skip the model and show helplines, and you can
  delete your answers at any time.
- **English and Hindi**, light and dark mode, mobile first.

## How to use

1. **Start.** Open the app and choose **Begin the reflection**. Confirm you are 18+ and read the consent note.
   Optionally tell it a little about yourself (for example, health conditions), so the suggestions stay safe.
2. **Answer the questionnaire.** Rate each of the 44 statements honestly. Short breaks come along the way. If you
   leave, the app saves your place and picks up where you stopped.
3. **Read your result.** The **Overview** tab shows your Guna balance, a short portrait, the closest classical
   types, why you got this result, and AyurParam's explanation. Tap a source under it to read the classical
   verse.
4. **See your suggestions.** The **Suggestions** tab has the practices picked for you and a 7-day plan.
5. **Ask questions.** Open the **Ask** tab and choose where answers come from:
   - **About my result:** AyurParam answers with your result in mind, for example "What does my result mean for
     my sleep?" or "What should I eat for more clarity?".
   - **Ask AyurParam:** general Ayurveda questions. Your result is not sent.

   **Conversation history.** Each Ask conversation keeps its thread. A follow-up such as "and in the evening?"
   or "why is that?" is understood in the context of your earlier questions, so answers stay on topic. A thread
   holds up to 5 questions. After that, choose **New chat** to start fresh. You can also start a new chat at any
   time. History is kept in your browser for that conversation only and is not stored on the server.

   Questions about harming someone, medicines or treatment, and topics outside Ayurveda and wellbeing get a short,
   safe reply instead of a model answer.
6. **Delete.** **Delete my answers** on the result page removes your answers and result permanently.

If you ever need support, **Need to talk to someone?** at the top of every page lists free helplines.

## How AyurParam is used

[AyurParam-2.9B](https://huggingface.co/bharatgenai/AyurParam) is BharatGen's Ayurveda language model
(Apache-2.0). In MANAS-AI it **explains and answers, but never classifies**: the result always comes from the
rule-based engine.

| Step | What happens |
|---|---|
| **Hosting** | [`deploy/modal/ayurparam_server.py`](deploy/modal/ayurparam_server.py) runs the official weights in bf16 on a Modal GPU (L4, falling back to A10 or T4) behind an OpenAI-compatible `/v1/chat/completions` endpoint. It scales to zero when idle, checks an API key before any GPU starts, and runs one GPU at most. |
| **Retrieval** | The result's own defining verses, plus BM25 search over English, Hindi and IAST text with light stemming and tag weighting. In a follow-up, the earlier questions of the thread join the search. |
| **Prompt** | The model card's context-based QA format (`<context> … <user> … <assistant>`). The context holds short rules, the person's result (in *About my result* mode) and the 4 most relevant passages, clipped to fit the 2048-token window. Follow-ups add the thread's earlier questions and the last answer. All prompts live in [`content/prompts/prompts.yaml`](content/prompts/prompts.yaml). |
| **Generation** | As the model card recommends: temperature 0.6, top-p 0.95, top-k 50, up to 300 new tokens. |
| **Checks** | Distress, harm, treatment and off-topic questions never reach the model. Any citation must point to a passage it was given. Diagnosis and medication language, loops and wrong-script answers are rejected, and so is any answer that tells the person they have a Guna or type their result doesn't support. |
| **Fallback** | If the model is slow, unavailable or fails a check, the answer is built straight from the classical verses, so the app always works. |

## Architecture

```mermaid
flowchart LR
  U[Person, web, EN/HI] --> W[Next.js web]
  W -- /api --> A[FastAPI]
  A --> E[Scoring engine<br/>rule-based, no LLM]
  A --> R[Plan rules]
  A --> K[Retriever<br/>structured + BM25]
  K --> C[(Classical passages)]
  A --> G[Guardrails]
  G <--> L[AyurParam-2.9B<br/>GPU on Modal]
  A --> D[(Postgres / SQLite)]
```

- **Scoring:** each Guna is `G(k) = Σ w(i,k)·x(i) / Σ w(i,k)` over expert-defined weights. The profile is then
  matched against the 16 types.
- **Content is data:** questions, weights, type profiles, thresholds, the plan, classical passages, prompts and
  UI text live in [`content/`](content/) as YAML, validated against schemas. Code stays generic over
  them, so the Ayurveda reviewers can change content without touching code. Anything not yet reviewed by the
  team's BAMS members is marked `status: draft`.
- **Stack:** Next.js, TypeScript and Tailwind (web); FastAPI and Pydantic (API); Postgres or SQLite.

## Getting started

**Prerequisites:** Python 3.11+ with [uv](https://docs.astral.sh/uv/), and Node.js 20+.

```bash
git clone https://github.com/JadeBear-09/manas-ai-public.git
cd manas-ai-public
make setup        # API virtualenv and web dependencies
make dev-api      # API on http://localhost:8000
make dev-web      # web on http://localhost:3000 (in a second terminal)
```

Or run the full stack with Postgres in Docker:

```bash
cp .env.example .env
make up
```

No model or API key is needed to try it: answers then come straight from the classical passages.

## Configuration

Settings are environment variables with the `MANAS_` prefix; see [`.env.example`](.env.example) and
[`api/src/manas_ai/config.py`](api/src/manas_ai/config.py).

| Variable | Default | Purpose |
|---|---|---|
| `MANAS_LLM_PROVIDER` | `template` | `template` (no model) or `openai` (any OpenAI-compatible endpoint, such as the Modal AyurParam server or a local Ollama) |
| `MANAS_LLM_BASE_URL` | | The model endpoint, ending in `/v1` |
| `MANAS_LLM_API_KEY` | | The key the endpoint expects |
| `MANAS_DATABASE_URL` | `sqlite:///./manas.db` | Database connection string |
| `API_URL` | `http://localhost:8000` | Where the web app forwards `/api/*` |

## Project structure

| Path | Contents |
|---|---|
| `content/` | Questionnaire, scoring, types, classical corpus, plan, safety rules, prompts, UI text |
| `api/src/manas_ai/` | FastAPI app: `scoring/`, `recommend/`, `knowledge/`, `llm/`, `safety/`, `content/` |
| `api/tests/` | Tests for the formula, type separation, guardrails, retrieval, plan and full API flow |
| `web/` | Next.js app: landing, consent, questionnaire, result, suggestions, Ask |
| `deploy/modal/` | AyurParam GPU server for Modal |
| `render.yaml`, `docker-compose.yml` | Render blueprint for the API, and the full stack in Docker |
| `eval/` | Evaluation scripts, labelled questions and saved results |

## Testing and evaluation

```bash
make check          # content check, lint, type checks and tests
make content-check  # validate content/ and confirm the questionnaire can tell all 16 types apart
```

[`eval/answers.py`](eval/answers.py) measures question routing and retrieval on labelled questions
([`eval/questions.yaml`](eval/questions.yaml)) and can also run them against AyurParam. Saved runs are in
[`eval/results/`](eval/results/).

## Deployment

The app runs on **Modal** (AyurParam GPU), **Render** (API), **Neon** (Postgres) and **Vercel** (web).
The browser only talks to Vercel, which forwards `/api/*` to the API, which calls the model.

**1. AyurParam on Modal**

1. Accept the access form at <https://huggingface.co/bharatgenai/AyurParam> and create a Hugging Face read token.
2. Install the Modal CLI (`pip install modal && modal setup`) and store the secrets. The API key is any long
   random string you choose:
   ```bash
   modal secret create manas-ayurparam HF_TOKEN=<hf token> MANAS_LLM_API_KEY=$(openssl rand -hex 24)
   ```
3. Download the weights once, then deploy:
   ```bash
   make model-download
   make model-deploy
   ```
4. Point the API at the printed URL: `MANAS_LLM_PROVIDER=openai`, `MANAS_LLM_BASE_URL=<url>/v1` and
   `MANAS_LLM_API_KEY=<the same key>`. A cold start takes about 90 s; `make model-warm` starts the GPU ahead of time.

Set a spend limit in Modal as well. The API also caps model calls per hour, per day and per visitor
(see `api/src/manas_ai/config.py`), and answers from the passages once a cap is reached.

**2. Database on Neon:** create a project and copy its `postgresql://…?sslmode=require` connection string.

**3. API on Render:** create a Blueprint from this repository. Render reads [`render.yaml`](render.yaml) and asks for
`MANAS_DATABASE_URL`, `MANAS_CORS_ORIGINS`, `MANAS_LLM_BASE_URL` and `MANAS_LLM_API_KEY`. Check
`https://<service>.onrender.com/api/health`.

**4. Web on Vercel:** import the repository with **Root Directory** `web` and set `API_URL` to the Render URL
(no trailing slash) before the first deploy.

**5. Lock the API to the web app:** generate a secret (`openssl rand -hex 24`). Set it as `API_PROXY_SECRET` on
Vercel and redeploy, then set the same value as `MANAS_PROXY_SECRET` on Render. Direct calls to the API then get a
403, and per-visitor limits switch on. Do it in this order: setting Render first refuses every request.

**Any Docker host instead:** `docker compose up --build` runs Postgres, the API and the web app.

## Classical sources

Sanskrit follows the **Jadavji Trikamji Acharya** edition of Charaka Samhita (with Cakrapāṇidatta's Āyurveda Dīpikā),
via the Charak Samhita New Edition digital text. Gita, Yoga Sutra and Aṣṭāṅgahṛdaya are from GRETIL (CC BY-NC-SA 4.0).
English and Hindi renderings are the team's own drafts, marked *awaiting expert verification* in the app until a
BAMS reviewer signs them off. No copyrighted translation or commentary is used. Every passage records its own
source, edition and licence; see [`content/corpus/LICENSE`](content/corpus/LICENSE) and [NOTICE](NOTICE).

## License

- **Code:** [Apache-2.0](LICENSE).
- **Classical corpus** (`content/corpus/`): [CC BY-NC-SA 4.0](content/corpus/LICENSE), inherited from its sources.
- **Fonts** (`web/src/fonts/`): SIL Open Font License 1.1.
- **AyurParam:** Apache-2.0, © BharatGen. Attributions: [NOTICE](NOTICE).

## Contributing

Pull requests are welcome. Content changes go in `content/`, never in code, and `make check` must pass. New
classical passages need a source, an edition and a licence, and copyrighted translations or commentaries cannot be
added.

## Security

Please report security or safety problems privately through GitHub's **Security → Report a vulnerability**, not
in a public issue. This includes anything that exposes stored answers or secrets, bypasses the distress pathway, or
makes the app give diagnosis or medication advice.
