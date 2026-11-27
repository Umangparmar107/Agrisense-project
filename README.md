# 🌾 AgriSense: Smart Agriculture Platform

AgriSense is a Django web app that helps farmers in India decide what to grow, identify crop diseases and plan fertilizer use. It also puts government schemes and market prices in one dashboard.

> **Solo project.** I designed and built the whole application, from the recommendation model to the database layer.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-4.2-092E20?logo=django&logoColor=white)
![MongoDB](https://img.shields.io/badge/MongoDB-PyMongo-47A248?logo=mongodb&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-auth-003B57?logo=sqlite&logoColor=white)
![Bootstrap](https://img.shields.io/badge/Bootstrap-5-7952B3?logo=bootstrap&logoColor=white)

## ✨ Features

| Feature | What it does |
|---|---|
| 🌱 **Crop recommender** | Ranks the best crops for a field from 7 inputs: nitrogen, phosphorus, potassium, pH, temperature, humidity and rainfall. Results are filtered by the farmer's agro-climatic zone and show the top 5 crops with a match score, season, soil type, duration and growing tips. |
| 🩺 **Disease identifier** | The farmer picks a crop and its symptoms. AgriSense matches them against 56 diseases across 43 crops and suggests organic and chemical treatments. Each diagnosis is saved to the farmer's history. |
| 🤖 **Farm assistant chatbot** | Answers questions about growing crops, diseases, fertilizer, irrigation, pests, government schemes and market prices, using keyword-based intent detection over 60+ crops. |
| 🧮 **Fertilizer calculator** | Converts a crop's recommended N-P-K dose and the land size (hectares or acres) into bags of DAP, urea and MOP. |
| 🏛️ **Government schemes** | PM-KISAN, PM Fasal Bima Yojana, Kisan Credit Card and more, with benefits, eligibility, documents and official links. |
| 📈 **Mandi rates** | MSP and market price ranges with trends for major crops. |
| 👤 **Accounts and dashboard** | Signup and login with Django authentication, and a personal dashboard based on the farmer's state. |

## 🧠 How the crop recommender works

The model is written from scratch in pure Python, without ML libraries (`backend/core/ml_model.py`).

1. **Reference data:** 204 labelled samples covering 60 crops. Each sample is a vector `[N, P, K, temperature, humidity, pH, rainfall]` based on ICAR soil health norms and agro-climatic data.
2. **Normalisation:** each feature is divided by its typical range, so large values like rainfall do not drown out small ones like pH.
3. **Feature importance:** each feature gets its own weight. pH and temperature count the most.
4. **Zone filter:** the farmer's state is mapped to an agro-climatic zone, and crops unsuited to that zone are skipped. If nothing matches, the model falls back to all of India.
5. **Ranking:** the model computes a weighted Euclidean distance (a nearest-neighbour approach) to every sample. The closest distance per crop becomes a 0–100 match score through exponential decay, and the top 5 crops are returned.

### 📏 How accurate is it?

I benchmarked this recommender in a separate project, [crop-recommendation-ml](https://github.com/Umangparmar107/crop-recommendation-ml), on 400 labelled rows from a public dataset. As deployed, with its hand-written reference values, it ranks the right crop first in **14.5%** of rows. The same formula with real training data as its reference table reaches **98.0%**, and a scikit-learn Gaussian Naive Bayes model reaches **99.5%**. The next step is to replace the hand-written reference table with the trained model.

## 🏗️ Architecture

- **Backend:** Django 4.2 on Python 3.12, with one `core` app for views, routing and the model
- **Data:** MongoDB through PyMongo for diseases and diagnosis history, and SQLite for Django users and sessions
- **Resilience:** if MongoDB is not running, a JSON-file fallback with the same interface takes over automatically, so the app still works offline
- **Frontend:** Django templates, Bootstrap 5, vanilla JavaScript and custom CSS
- **Tests:** 12 unit tests in `backend/core/tests.py`

```text
Agrisense-project/
├── backend/
│   ├── agrisense_project/      # Django settings and root URLs
│   ├── core/
│   │   ├── ml_model.py         # crop recommendation model
│   │   ├── views.py            # pages, disease matcher, chatbot, calculators
│   │   ├── db_connection.py    # MongoDB connection with JSON fallback
│   │   ├── seed_db.py          # loads the disease dataset
│   │   ├── tests.py            # unit tests
│   │   └── data/disease_data.json
│   ├── manage.py
│   └── requirements.txt
└── frontend/
    ├── templates/              # HTML pages
    └── static/                 # CSS and images
```

## ▶️ Run locally

You need Python 3.12. MongoDB is optional.

```powershell
git clone https://github.com/Umangparmar107/Agrisense-project.git
cd Agrisense-project
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
cd backend
copy .env.example .env      # optional: set your own SECRET_KEY and MongoDB URI
python manage.py migrate
python core\seed_db.py      # loads the disease dataset
python manage.py runserver
```

Open http://127.0.0.1:8000 in your browser. Run the tests with `python manage.py test core`.

## 👤 Author

**Umang Parmar** · [GitHub](https://github.com/Umangparmar107) · [LinkedIn](https://www.linkedin.com/in/umangparmar107/)
