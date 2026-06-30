# 🏥 Health AI — Smart Disease Diagnosis System

An AI-powered healthcare system for diagnosing Diabetes, Breast Cancer, and Liver Disease using Machine Learning.

## Features

| Feature | Status |
|---------|--------|
| ML Predictions (Diabetes, Breast Cancer, Liver) | ✅ |
| Confidence Score with Probability Distribution | ✅ |
| Disease Risk Level (Low / Moderate / High) | ✅ |
| Health Recommendation Engine | ✅ |
| Patient Medical History with Timeline | ✅ |
| Analytics Dashboard (Chart.js) | ✅ |
| BMI Calculator | ✅ |
| Diabetes Risk Calculator (Rule-based) | ✅ |
| Dark Mode | ✅ |
| Multi-language Support (English, Hindi, Marathi) | ✅ |
| PDF Report Generation | ✅ |
| Doctor Review System | ✅ |
| Role-based Access (Admin / Doctor / Patient) | ✅ |
| Responsive Design | ✅ |

## Quick Start

```bash
pip install -r requirements.txt
python init_db.py
python app.py
```

Open: http://localhost:5000

## Login Credentials

| Role | Username | Password |
|------|----------|----------|
| Admin | admin | admin123 |
| Doctor | Register via /register | - |
| Patient | Register via /register | - |

## Project Structure

```
├── app.py                 # Main Flask application
├── database.py            # Database layer (SQLite)
├── pdf_generator.py       # PDF report generator
├── recommendations.py     # Health recommendation engine
├── localization.py        # Multi-language support (EN/HI/MR)
├── model/                 # Trained ML models
│   ├── diabetes/
│   ├── breast_cancer/
│   └── liver/
├── static/                # CSS, JS, reports
│   ├── global.css         # Global styles + dark mode
│   └── reports/           # Generated PDF reports
└── templates/             # Jinja2 HTML templates
```

## New Files Added

- `recommendations.py` — Health recommendation engine
- `localization.py` — EN/HI/MR translation support
- `static/global.css` — Global styles with dark mode
- `templates/analytics.html` — Analytics dashboard
- `templates/medical_history.html` — Patient history
- `templates/bmi_calculator.html` — BMI calculator
- `templates/diabetes_risk_calculator.html` — Risk calculator
- `templates/base_nav.html` — Shared navigation
