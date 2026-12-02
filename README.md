# Communitea backend

FastAPI + PostgreSQL API for the Communitea tea and coffee shop (bilingual Hebrew/English, Google login through Amazon Cognito, customer and admin roles).

## Run locally

```bash
docker compose up --build -d
docker compose exec api python -m app.seed      # creates tables + 15 bilingual sample products
```

API: http://localhost:8000 · interactive docs: http://localhost:8000/docs

Local mode uses fake tokens, so you don't need AWS to develop:

| Header | You are |
|---|---|
| `Authorization: Bearer dev-admin` | admin |
| `Authorization: Bearer dev-dana` (any `dev-<name>`) | a customer |

Without Docker: create a virtualenv, `pip install -r requirements-dev.txt`, copy `.env.example` to `.env`, point `DATABASE_URL` at a Postgres, run `python -m app.seed` and `uvicorn app.main:app --reload`.

Tests: `pytest` (runs against in-memory SQLite, no Postgres needed).

## API

Prices are JSON numbers. Fields that have two languages come as `name_en` / `name_he`, `description_en` / `description_he`, `tasting_notes_*`, `brewing_guide_*`, and the frontend picks the one for the active language.

**Public**
- `GET /categories`
- `GET /products?category=&origin=&type=&caffeine=&featured=&q=&sort=newest|price_asc|price_desc|name` (only available products)
- `GET /products/{id}`

**Signed-in user (customer or admin)**
- `GET /me`, `PUT /me` (full_name, preferred_language `en|he`, preferred_origin)
- `GET /me/favorites`, `POST /me/favorites` `{product_id}`, `DELETE /me/favorites/{product_id}`
- `GET /me/recommendations`
- `POST /orders` — body: delivery details + `items: [{product_id, quantity}]`. Price and total are computed on the server, stock is checked and decremented in one transaction. Returns `409` with the problem items if something is unavailable.
- `GET /orders/me`, `GET /orders/me/{id}`, `POST /orders/me/{id}/cancel` (only while `pending`)

**Admin only**
- `GET /admin/dashboard`
- `GET|POST /admin/products`, `PUT|PATCH|DELETE /admin/products/{id}` (`PUT` takes the full product, `PATCH` only `is_available`, `is_featured`, `stock_quantity`, `price`)
- `POST /admin/uploads/presign` `{content_type}` → presigned S3 upload URL
- `POST /admin/categories`, `PUT|DELETE /admin/categories/{id}`
- `GET /admin/orders?status=&limit=&offset=`, `GET /admin/orders/{id}`, `PATCH /admin/orders/{id}/status` `{status}`
- `GET /admin/customers`

Order status flow: `pending → confirmed → preparing → shipped → delivered`, and `cancelled` is possible until the order ships (cancelling returns the stock). Admin order responses include `user: {id, full_name, email}`.

Health checks: `GET /health` (liveness) and `GET /health/ready` (checks the database).

## Production auth: Cognito with Google

1. Create a Cognito **user pool** and an **app client** (no client secret, for the browser).
2. Under the pool's sign-in experience, add **Google** as a federated identity provider (you need an OAuth client ID and secret from Google Cloud Console) and map the attributes `email`, `name` and `picture`.
3. Add the hosted UI domain, and allow your site's URL as the callback and sign-out URL.
4. Create a user group named **`admin`** and add yourself to it after your first Google login.
5. Set `AUTH_MODE=cognito`, `COGNITO_REGION`, `COGNITO_USER_POOL_ID`, `COGNITO_APP_CLIENT_ID`.

The frontend must send the **ID token** (not the access token) as `Authorization: Bearer ...`. The API verifies the signature, issuer, audience and expiry, creates the user on first request, and sets the role on every request: admin if the user is in the `admin` group (or their verified email is in `ADMIN_EMAILS`), otherwise customer. The API refuses to start with `AUTH_MODE=dev` when `ENV=production`.

## Deploying on AWS (suggested layout)

- **Database:** RDS for PostgreSQL in private subnets. Create the tables with `python -m app.seed --tables-only` or by applying `schema.sql`.
- **API:** the Docker image on ECS Fargate (or App Runner) behind an Application Load Balancer, health check on `/health`. Keep `DATABASE_URL` in Secrets Manager.
- **Images:** an S3 bucket (CORS allowing `PUT` from your site) with CloudFront in front; set `S3_BUCKET`, `S3_REGION`, `CDN_BASE_URL`, and give the task role `s3:PutObject` on `products/*`.
- **Frontend:** Amplify Hosting or S3 + CloudFront. Set `CORS_ORIGINS` to the site's URL.
- **Email, payments:** not included. SES for order emails and Stripe for payments are the natural next additions.

## Not included yet

- Database migrations (Alembic): the schema is created with `create_all`, so add Alembic before you change the schema on a database that has real data.
- Payments, shipping rates, VAT, order confirmation emails.
- Rate limiting (put AWS WAF or an API gateway in front).

## Layout

```
app/
  main.py        app + CORS + health checks
  config.py      settings from environment variables
  database.py    engine and session
  models.py      tables
  schemas.py     request and response shapes
  auth.py        Cognito JWT check, roles, dev tokens
  services.py    order status rules, stock restore, search
  storage.py     S3 presigned upload URLs
  seed.py        tables + bilingual sample menu
  routers/       catalog, me, orders, admin
tests/           pytest suite
schema.sql       PostgreSQL schema (reference)
```
