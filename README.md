# 🏋️ AI Fitness Platform

Track what you eat and how you train, with an AI coach that adapts to you. Log food and workouts in a few taps, see your trends, and ask the coach to plan, log or explain things in plain language.

**Live:** [ai-fitness-platform-theta.vercel.app](https://ai-fitness-platform-theta.vercel.app) · API on Render · Postgres on Supabase

## 🎯 What it does

- **Personal targets** - calories and macros from your profile (Mifflin-St Jeor, activity level and goal), with safe calorie floors. No two users get the same plan.
- **Food diary** - search a shared catalog plus USDA FoodData Central, quick-add calories when you don't know the food, copy yesterday's meals in one tap.
- **Workouts** - starter plans (Full Body, Upper / Lower, Push / Pull / Legs), session logging with sets, reps and weight, and a history of every workout.
- **Progress** - weight trend with a 7-day average, daily calories against target, weekly training volume, estimated one-rep maxes, logging streak.
- **AI coach** - a Claude agent that reads your diary, workouts and weight, logs food and workouts for you, reads meal photos, and remembers what matters (injuries, preferences) across chats.

## 🏗️ Architecture

```
Next.js web app (apps/web)  ──HTTPS + JWT──▶  FastAPI (apps/api)  ──▶  PostgreSQL
  App Router, NextAuth,                          routers: profile, nutrition,
  Tailwind, SVG charts                           workouts, progress, coach
                                                    │
                                                    ├──▶ Claude API (coach agent, tool use)
                                                    └──▶ USDA FoodData Central (food search)
```

The coach is a tool-calling loop (`apps/api/agents/coach.py`). Its tools call the same router functions as the endpoints, so it has the same validation and only ever sees the signed-in user's data.

## 🛠️ Tech Stack

- **Web:** Next.js 16 (App Router), React 19, NextAuth v5, Tailwind CSS v4, TypeScript
- **Landing page:** 3D scene with Three.js (react-three-fiber, drei, postprocessing)
- **API:** FastAPI, SQLAlchemy 2, Alembic, Pydantic v2, JWT auth, bcrypt
- **AI:** Claude API (Anthropic Python SDK) with tool use and image input
- **Data:** PostgreSQL in production, SQLite for local development
- **Hosting:** Vercel (web), Render (API), Supabase (Postgres)
- **CI:** GitHub Actions - API tests on SQLite and Postgres; web typecheck, lint and build

## 🚀 Getting Started

The repo has two apps: the API in `apps/api` (FastAPI) and the web app in `apps/web` (Next.js).

### Prerequisites

- Node.js 20+ and npm
- Python 3.12
- PostgreSQL 15 for production-like runs (local dev can use SQLite, the default)

### Backend (`apps/api`)

```bash
cd apps/api
python3.12 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt

# Optional: copy .env.example to .env and fill in keys (see the table below)

.venv/bin/uvicorn main:app --reload --port 8001
# API docs: http://localhost:8001/docs
```

Environment variables:

| Variable | Required | Notes |
| --- | --- | --- |
| `DATABASE_URL` | Production | Defaults to SQLite at `apps/api/fitness.db`. |
| `SECRET_KEY` | Production | Signs login tokens. The API refuses to start without it unless it's on SQLite. |
| `CORS_ORIGINS` | Production | Comma-separated web origins allowed to call the API. Defaults to `http://localhost:3000`. |
| `CORS_ORIGIN_REGEX` | No | Optional pattern for preview deployments. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | No | Login lifetime. Defaults to 7 days. |
| `ANTHROPIC_API_KEY` | For the coach | Claude API key for the AI coach. Locally it can go in `apps/api/.env` (git-ignored). Without it the coach answers with "not configured" and the rest of the app works. |
| `COACH_MODEL` | No | Claude model for the coach. Defaults to `claude-opus-5-5`. |
| `COACH_EFFORT` | No | How hard the coach thinks: `low`, `medium` (default), `high`. Lower is faster and cheaper. |
| `USDA_API_KEY` | Recommended | Free key from https://fdc.nal.usda.gov/api-key-signup. When a food search has few local matches, the API looks the food up in USDA FoodData Central and saves the results. |

Database setup is automatic: on startup the API creates missing tables, applies the Alembic migrations (all idempotent) and seeds the shared catalog of foods, exercises and workout plans (`apps/api/bootstrap.py`, `apps/api/catalog.py`). To run migrations by hand: from the repo root, `alembic upgrade head`.

### Web app (`apps/web`)

```bash
cd apps/web
npm install
NEXT_PUBLIC_API_URL=http://localhost:8001 AUTH_SECRET=$(openssl rand -hex 32) npm run dev
# http://localhost:3000
```

`AUTH_SECRET` signs the web session cookie; set a fixed value in production.

A local Postgres is available with `docker-compose up db`.

## 🔒 Security

- JWT-based authentication
- Password hashing with bcrypt
- CORS limited to the configured web origins
- Every query scoped to the signed-in user, including the coach's tools
- Row-level security enabled on the Postgres tables
- Secrets only in environment variables, never in the repo
- SQL injection prevention via the ORM

## 🧪 Testing

```bash
# API tests (temporary SQLite database)
cd apps/api && .venv/bin/python -m pytest -q tests

# Same tests against a scratch Postgres. The tests drop all tables: never point this at real data.
TEST_DATABASE_URL=postgresql://postgres@localhost:5432/fitness_test .venv/bin/python -m pytest -q tests

# Web app
cd apps/web && npx tsc --noEmit && npm run lint && npm run build
```

## 🗺️ Roadmap

- [ ] Mobile app (React Native)
- [ ] Social features (share workouts, challenges)
- [ ] Wearable device integration
- [ ] Video form analysis with computer vision
- [ ] Offline mode support
- [ ] Multi-language support

## 🤝 Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

1. Fork the repository
2. Create your feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit your changes (`git commit -m 'Add some AmazingFeature'`)
4. Push to the branch (`git push origin feature/AmazingFeature`)
5. Open a Pull Request

## 📝 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🙏 Acknowledgments

- USDA FoodData Central for nutrition data
- FastAPI, Next.js and the Anthropic Python SDK

## 📧 Contact

Puneeth Varma - [varma.puneeth07@gmail.com](mailto:varma.puneeth07@gmail.com)

LinkedIn: [linkedin.com/in/puneethvarma180745](https://www.linkedin.com/in/puneethvarma180745)

Project Link: [https://github.com/varmapuneeth18/AI-Fitness-Platform](https://github.com/varmapuneeth18/AI-Fitness-Platform)

---

⭐ Star this repo if you find it helpful!
