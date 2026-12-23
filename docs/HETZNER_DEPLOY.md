# Hetzner Cloud Deployment Guide (All-in-One: API + FAISS + Web + Auto-HTTPS)

Run **MY SNAP** 24/7 on a single Hetzner Cloud server (~€4.5–€8.5/mo) with Cloudflare R2 delivering original photos directly to guest devices at `$0` egress.

## 1. Create the Hetzner Server
1. Log in to [Hetzner Cloud Console](https://console.hetzner.cloud/) → **New Project** → **Add Server**.
2. **Location**: Choose Nuremberg / Falkenstein / Helsinki (lowest price) or Singapore (lower latency for India).
3. **Image**: **Ubuntu 24.04**.
4. **Type**:
   - **4 GB RAM** (`CX22`/`CX23` or `CPX21`) for events up to ~20,000 photos.
   - **8 GB RAM** (`CX32`/`CX33`) recommended for full 50,000-photo events (~125,000 faces in FAISS).
5. **Networking**: Enable **IPv4** + **IPv6**, add your SSH key, and in **Firewalls** allow inbound TCP ports **22** (SSH), **80** (HTTP), and **443** (HTTPS).

## 2. Install Docker on the Server
SSH into your Hetzner server:
```bash
ssh root@<YOUR_HETZNER_IP>
curl -fsSL https://get.docker.com | sh
```

## 3. Clone & Configure `.env`
```bash
git clone https://github.com/devXsentinel/my-snap.git
cd my-snap
cp .env.example .env
nano .env
```
Set these values inside `.env` (keep `MYSNAP_JWT_SECRET` and `MYSNAP_ADMIN_PASSWORD` identical to your Windows PC):
```env
MYSNAP_ENV=production
MYSNAP_USE_GPU=false
MYSNAP_STORAGE_BACKEND=r2

MYSNAP_R2_ACCOUNT_ID=bbee8113f40d18560eaa73517725d6a8
MYSNAP_R2_ENDPOINT_URL=https://bbee8113f40d18560eaa73517725d6a8.r2.cloudflarestorage.com
MYSNAP_R2_ACCESS_KEY_ID=<YOUR_R2_ACCESS_KEY_ID>
MYSNAP_R2_SECRET_ACCESS_KEY=<YOUR_R2_SECRET_ACCESS_KEY>
MYSNAP_R2_BUCKET_NAME=mysnap-private

MYSNAP_JWT_SECRET=<SAME_64_CHAR_SECRET_AS_LOCAL_PC>
MYSNAP_ADMIN_USERNAME=admin
MYSNAP_ADMIN_PASSWORD=<YOUR_ADMIN_PASSWORD>
MYSNAP_CORS_ORIGINS=https://mysnap.yourdomain.com,http://<YOUR_HETZNER_IP>
```
*(Optional HTTPS domain)* Point an `A` DNS record (`mysnap.yourdomain.com`) to `<YOUR_HETZNER_IP>`, and export `MYSNAP_SITE_ADDRESS=mysnap.yourdomain.com` before starting Compose so Caddy automatically provisions Let's Encrypt TLS. Leave `MYSNAP_SITE_ADDRESS` unset to test over `http://<YOUR_HETZNER_IP>`.

## 4. Enable R2 CORS for Direct Batch Saves
In Cloudflare Dashboard → **R2** → `mysnap-private` → **Settings** → **CORS Policy**, allow `GET` requests from your site origin so desktop/mobile guests can save originals directly from R2 without server ZIP packaging:
```json
[
  {
    "AllowedOrigins": ["https://mysnap.yourdomain.com"],
    "AllowedMethods": ["GET", "HEAD"],
    "AllowedHeaders": ["*"],
    "MaxAgeSeconds": 86400
  }
]
```

## 5. Launch All Services
```bash
docker compose -f infra/docker/docker-compose.hetzner.yml up -d --build
```
Verify health:
```bash
curl http://localhost/api/v1/health
```

## 6. Sync Your Event from Windows PC → Hetzner
On your Windows PC (after indexing from Google Drive):
```powershell
$BASE = "https://mysnap.yourdomain.com"  # or "http://<YOUR_HETZNER_IP>"
$login = Invoke-RestMethod -Method Post -Uri "$BASE/api/v1/admin/login" `
  -ContentType "application/json" `
  -Body '{"username":"admin","password":"<YOUR_ADMIN_PASSWORD>"}'

.\.venv\Scripts\python.exe -m services.local_indexer.cli sync-cloud `
  --event-id test `
  --remote-api-url $BASE `
  --admin-token $login.token
```

You can now turn off your Windows PC — guests can open `https://mysnap.yourdomain.com/events/test` 24/7.
