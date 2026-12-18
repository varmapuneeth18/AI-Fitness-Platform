# 🏋️ AI Fitness Platform

AI-powered fitness coach with intelligent agent-based workout routing and immersive 3D visualizations. Built for personalized fitness journeys with real-time tracking and automated insights.

![Platform Demo](./assets/demo.gif)
<!-- TODO: Add a GIF showing the 3D workout visualization or agent routing in action -->

## 🎯 Overview

This platform combines cutting-edge AI agent orchestration with interactive 3D visualizations to deliver a personalized fitness coaching experience. Users receive intelligent workout recommendations, track their progress in real-time, and visualize their fitness journey through immersive 3D interfaces.

### Key Features

- **🤖 Agent-Based Routing** - LangGraph orchestrates intelligent workout recommendations based on user goals, fitness level, and progress
- **🎨 3D Interactive UI** - Three.js-powered immersive workout visualizations and body tracking
- **📊 Real-Time Tracking** - Live workout and nutrition monitoring with instant feedback
- **💡 Automated Insights** - AI-generated progress analysis and personalized recommendations
- **🎯 Goal Management** - Smart goal setting with adaptive milestone tracking
- **📱 Responsive Design** - Seamless experience across desktop and mobile devices

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                        Frontend (Next.js)                    │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │   3D Viewer  │  │  Dashboard   │  │  Nutrition   │      │
│  │  (Three.js)  │  │  (React)     │  │   Tracker    │      │
│  └──────────────┘  └──────────────┘  └──────────────┘      │
└─────────────────────────────────────────────────────────────┘
                            ▼
┌─────────────────────────────────────────────────────────────┐
│                     Backend (FastAPI)                        │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │  LangGraph   │  │   Workout    │  │  Analytics   │      │
│  │   Agents     │  │     API      │  │   Engine     │      │
│  └──────────────┘  └──────────────┘  └──────────────┘      │
└─────────────────────────────────────────────────────────────┘
                            ▼
┌─────────────────────────────────────────────────────────────┐
│              Data Layer (PostgreSQL)                         │
│   User Profiles | Workouts | Nutrition | Progress Data      │
└─────────────────────────────────────────────────────────────┘
                            ▼
┌─────────────────────────────────────────────────────────────┐
│                  AI Services (LangChain)                     │
│            OpenAI API | Vector Store | Embeddings           │
└─────────────────────────────────────────────────────────────┘
```

## 🛠️ Tech Stack

### Frontend
- **Framework:** Next.js 14 (App Router)
- **UI Library:** React 18
- **3D Graphics:** Three.js
- **State Management:** React Context + Hooks
- **Styling:** Tailwind CSS
- **Type Safety:** TypeScript

### Backend
- **API Framework:** FastAPI
- **AI Orchestration:** LangGraph
- **LLM Integration:** LangChain + OpenAI API
- **Database:** PostgreSQL
- **ORM:** SQLAlchemy
- **Authentication:** JWT

### DevOps
- **Containerization:** Docker
- **Deployment:** Vercel (Frontend), AWS ECS (Backend)
- **CI/CD:** GitHub Actions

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

# Optional: seed foods, exercises and a starter workout plan
.venv/bin/python seed_food.py
.venv/bin/python seed_workouts.py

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

## 📸 Screenshots

### Dashboard
![Dashboard](./assets/dashboard.png)
<!-- TODO: Add screenshot of the main dashboard showing workout overview -->

### 3D Workout Visualization
![3D Visualization](./assets/3d-workout.png)
<!-- TODO: Add screenshot of Three.js 3D workout interface -->

### AI Agent Routing
![Agent Routing](./assets/agent-routing.png)
<!-- TODO: Add screenshot or diagram showing LangGraph agent decision flow -->

### Nutrition Tracker
![Nutrition Tracker](./assets/nutrition.png)
<!-- TODO: Add screenshot of nutrition tracking interface -->

## 🧠 Agent Orchestration

The platform uses LangGraph to orchestrate multiple AI agents:

```python
# Example agent routing logic
fitness_graph = StateGraph(AgentState)

# Define agents
fitness_graph.add_node("workout_planner", workout_planner_agent)
fitness_graph.add_node("nutrition_advisor", nutrition_advisor_agent)
fitness_graph.add_node("progress_analyzer", progress_analyzer_agent)

# Define routing logic
fitness_graph.add_conditional_edges(
    "workout_planner",
    route_to_next_agent,
    {
        "nutrition": "nutrition_advisor",
        "analysis": "progress_analyzer",
        "end": END
    }
)
```

Agents collaborate to:
- Generate personalized workout plans
- Provide nutrition recommendations
- Analyze progress and suggest adjustments
- Motivate users with contextual insights

## 📊 Key Features Deep Dive

### 1. Intelligent Workout Recommendations
- Analyzes user fitness level, goals, and progress
- Adapts workout difficulty dynamically
- Considers rest days and recovery needs
- Integrates exercise science principles

### 2. 3D Body Tracking
- Real-time form visualization
- Exercise demonstration with 3D models
- Progress visualization across muscle groups
- Interactive anatomy education

### 3. Nutrition Intelligence
- Macro and micronutrient tracking
- Meal suggestions based on workout intensity
- Integration with fitness goals (bulk/cut/maintain)
- Automated meal logging via AI

### 4. Progress Analytics
- Trend analysis across multiple metrics
- Predictive modeling for goal achievement
- Comparative analytics (personal bests, averages)
- Export reports in multiple formats

## 🔒 Security

- JWT-based authentication
- Password hashing with bcrypt
- Rate limiting on API endpoints
- CORS configuration for production
- Environment variable management
- SQL injection prevention via ORM

## 🧪 Testing

```bash
# API tests (temporary SQLite database)
cd apps/api && .venv/bin/python -m pytest -q tests

# Same tests against a scratch Postgres. The tests drop all tables: never point this at real data.
TEST_DATABASE_URL=postgresql://postgres@localhost:5432/fitness_test .venv/bin/python -m pytest -q tests

# Web app
cd apps/web && npx tsc --noEmit && npm run lint && npm run build
```

## 📈 Performance

- Frontend: Lighthouse score 95+ (Performance, Accessibility, Best Practices)
- Backend: Average response time <100ms for API endpoints
- 3D Rendering: 60 FPS on modern devices
- Database queries optimized with indexing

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

- Three.js community for 3D visualization resources
- LangChain team for the AI orchestration framework
- OpenAI for LLM capabilities
- FastAPI for an excellent async Python framework

## 📧 Contact

Puneeth Varma - [varma.puneeth07@gmail.com](mailto:varma.puneeth07@gmail.com)

LinkedIn: [linkedin.com/in/puneethvarma180745](https://www.linkedin.com/in/puneethvarma180745)

Project Link: [https://github.com/varmapuneeth18/AI-Fitness-Platform](https://github.com/varmapuneeth18/AI-Fitness-Platform)

---

⭐ Star this repo if you find it helpful!
