# 🚀 Render Deployment Guide — Health AI System

## Files Added for Deployment
- `render.yaml` — Render config (Web Service + PostgreSQL database)
- `.gitignore` — Git ignore file
- `requirements.txt` — gunicorn + psycopg2-binary added

## Step-by-Step Deploy on Render

### 1. GitHub pe code upload karo
```bash
git init
git add .
git commit -m "Health AI - Render ready (PostgreSQL)"
git remote add origin https://github.com/YOUR_USERNAME/health-ai.git
git push -u origin main
```

### 2. Render pe Blueprint se deploy karo (recommended)
1. https://render.com pe login karo
2. **New → Blueprint** click karo
3. GitHub repo select karo — Render `render.yaml` ko auto-detect karega
4. Render khud ek **Web Service** (`health-ai-diagnosis`) aur ek **PostgreSQL database** (`health-ai-db`) bana dega, aur `DATABASE_URL` automatically web service mein inject ho jaayega
5. **Deploy Blueprint** click karo

### 2b. Manually bhi bana sakte ho (Blueprint use nahi karna ho to)
1. **New → PostgreSQL** se pehle database banao (name: `health-ai-db`)
2. Phir **New → Web Service** banao:
   - **Build Command:** `pip install -r requirements.txt && python init_db.py`
   - **Start Command:** `gunicorn app:app --bind 0.0.0.0:$PORT --workers 2 --timeout 120`
3. Web service ke Environment tab mein `DATABASE_URL` env var add karo, value = database ka **Internal Database URL** (Postgres dashboard se copy karo)

### 3. Environment Variables (Blueprint use karne par auto-set ho jaate hain)
| Key | Value |
|-----|-------|
| `SECRET_KEY` | (Auto-generate karo) |
| `FLASK_ENV` | production |
| `DATABASE_URL` | (Render Postgres se auto-link, `fromDatabase` ke through) |
| `REPORTS_DIR` | /tmp/reports |

### 4. Deploy karo
- Blueprint se deploy kiya to automatically ho jaayega
- Manual setup mein **Manual Deploy** click karo

---

## ⚠️ Important Notes

### Database (PostgreSQL) ✅
- Pehle SQLite use ho raha tha, jo Render ke **ephemeral filesystem** ki wajah se har deploy/restart pe reset ho jaata tha
- Ab **Render PostgreSQL** use ho raha hai — data persistent rehta hai across deploys/restarts
- `database.py` ab `psycopg2` se Postgres se connect hota hai, using `DATABASE_URL` env var
- App ke baaki saare functions/queries waise hi hain (sirf SQL placeholders `?` → `%s` aur SQLite-specific syntax → Postgres-equivalent kiya gaya hai), to `app.py` ya templates mein koi change nahi karna pada
- Admin account har deploy ke baad dobara nahi banta — sirf pehli baar (table empty hone par) ban'ta hai, baaki data persist karta hai
- **Render Free Postgres** plan 90 din baad expire ho jaata hai (1GB storage) — production ke liye paid plan (`Basic-256mb` ya upar) use karo

### PDF Reports
- `/tmp/reports/` mein save hote hain
- Server restart hone par delete ho jaate hain
- Download karne ke baad safe hai

### ML Models
- `model/` folder GitHub pe push karo — ye models deploy time pe load honge
- Agar load fail hue to app auto-retrain kar lega (time lagega ~2-3 min)

### Default Login
| Role | Username | Password |
|------|----------|----------|
| Admin | admin | admin123 |

---

## Local Development
Local mein bhi ab ek Postgres instance chahiye (Docker se aasaan hai):
```bash
# Local Postgres start karo (Docker)
docker run --name health-ai-pg -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=health_ai -p 5432:5432 -d postgres:16

# .env ya terminal mein set karo
export DATABASE_URL="postgresql://postgres:postgres@localhost:5432/health_ai"

pip install -r requirements.txt
python init_db.py
python app.py
# Open: http://localhost:5000
```

