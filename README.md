# beesbloom7

## Bees Bloom

Bees Bloom is a Vite/React storefront with a Django REST API and private payment-receipt uploads.

## Deploy to Vercel

Create two Vercel projects from this repository:

1. **Frontend:** set the Root Directory to `frontend`. Vercel detects Vite.
2. **Backend:** set the Root Directory to `backend`. Vercel detects Django from `manage.py`.

The Django API needs persistent storage. Before its first deployment, connect a PostgreSQL database integration and a **private** Vercel Blob store to the backend project. The app deliberately refuses to use ephemeral SQLite or filesystem storage on Vercel. Vercel Marketplace providers and Blob may have usage charges; check their current plans and pricing.

### Backend environment variables

Configure these on the backend Vercel project:

- `DJANGO_SECRET_KEY`: generate a unique value with `python -c "import secrets; print(secrets.token_urlsafe(50))"`.
- `DATABASE_URL`: PostgreSQL connection URL from the database integration.
- `BLOB_STORE_ID`: set automatically when the private Blob store is connected. Vercel Blob authentication uses the project OIDC token.
- `UPI_ID`: `ngggg92959@okicici` (or set the business's current UPI ID).
- `UPI_PAYEE_NAME`: `Bees Bloom`.
- `CORS_ALLOWED_ORIGINS`: the frontend's production origin, for example `https://your-store.vercel.app`.
- `CSRF_TRUSTED_ORIGINS`: the backend origin, for example `https://your-api.vercel.app`.
- `DJANGO_DEBUG`: `False`.

Vercel supplies `VERCEL_URL` for the backend host. Add any custom backend domain to `DJANGO_ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS`.

### Frontend environment variable

Configure `VITE_API_BASE` on the frontend Vercel project to point to the deployed Django API, for example:

```text
https://your-api.vercel.app/api
```

Redeploy both projects after changing environment variables. Product and brand images are collected as static assets during the Django build; customer receipts remain private in Blob and are only served through the authenticated admin.

### Database setup and admin account

After connecting the backend project and setting its environment variables, install the backend dependencies locally, link the backend directory to its Vercel project, then pull the production environment:

```powershell
cd backend
python -m pip install -r requirements.txt
vercel link
vercel env pull .env.local --environment production
python manage.py migrate
python manage.py createsuperuser
```

The local SQLite database and `backend/private_uploads/` are intentionally excluded from Git because they contain customer/order data and payment receipts. They are not copied to the production database or Blob store; only new production orders and receipts will appear in the deployed admin.
