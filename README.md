# Ali Akbar · Portfolio

Personal portfolio website of Ali Akbar, Google Ads expert and Google Partner, who runs Evixow Agency.
20 pages (Home, About, Services, Google Ads, Shopping and Performance Max, Lead generation, Shopify speed,
WordPress speed, Pinterest, Ecommerce, Local business, SaaS, Results, Own brands, Evixow Agency, Projects,
LinkScan, Process, Credentials, Contact), with original illustrations.

## How it is built

| Part | Technology |
|---|---|
| Website | One HTML file (`index.html`), hand-written CSS and JavaScript, pages switched with `#page` links |
| Server | Python 3 and Flask, run by gunicorn |
| Database | PostgreSQL on Neon (contact-form messages); SQLite when run locally |
| Hosting | Code on GitHub, server on Render |

## API

- `GET /api/health`: shows whether the database is connected and how many messages are stored.
- `POST /api/contact`: saves a contact message (name, email, website, goal, budget, message).
  Input is validated, queries are parameterised, and each connection can send 5 messages per 10 minutes.

## Run on your own computer

```
pip install -r requirements.txt
python app.py
```
Open http://127.0.0.1:5000. Without `DATABASE_URL`, messages go to a local `messages.db` file.

## Deploy (GitHub → Render → Neon)

1. Push this folder to a GitHub repository.
2. Neon: create a project and copy its connection string (`postgresql://...`).
3. Render: New → Web Service → pick the repository.
   - Build command: `pip install -r requirements.txt`
   - Start command: `gunicorn app:app`
   - Environment variable: `DATABASE_URL` = the Neon connection string
4. Open `https://<your-service>.onrender.com/api/health` and check `"database_connected": true`.

## Reading contact messages

Neon console → your project → Tables → `messages`. Each row is one message, newest last.

The free Render plan sleeps after about 15 minutes without visitors; the first visit after that takes up to a minute.
