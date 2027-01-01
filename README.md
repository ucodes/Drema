# Drema 🌙 — a baby sleep diary for Telegram

**Drema** («Дрёма», "a light doze") is a Telegram bot (**@drema_baby_bot**) plus a Telegram Mini App for parents:
one-tap sleep marks, a "when to put the baby down" forecast, statistics, care tracking, development notes,
an album, family sharing and a subscription paid in Telegram Stars.

> The bot and the app are in **Russian**. Only the developer documentation is in English;
> [PROMPT_drema.md](PROMPT_drema.md) (the original spec), [PLAN.md](PLAN.md) (stages and manual checks) and
> [DECISIONS.md](DECISIONS.md) (design decisions) are in Russian.

## Contents

1. [Features](#1-features)
2. [Tech stack and layout](#2-tech-stack-and-layout)
3. [Configuration](#3-configuration)
4. [Run locally with Docker](#4-run-locally-with-docker)
5. [Run locally without Docker](#5-run-locally-without-docker-eg-windows)
6. [Demo data and tests](#6-demo-data-and-tests)
7. [Deploy to a VPS (Docker + Caddy)](#7-deploy-to-a-vps-docker--caddy)
8. [Telegram Stars payments](#8-telegram-stars-payments)
9. [Extension points](#9-extension-points)

## 1. Features

- **Bot:** 10-step onboarding; sleep marks from buttons or free text («вчера спал с 13 до 15»); a pinned message
  with the live status; "time to put down" reminders; quiet hours; a morning summary; day/night polls.
- **Mini App** (tabs: Sleep, Statistics, Care, Development, Album, For mom): live status, personal wake windows,
  all sleep charts, feeding/diaper/walk tracking, teeth and growth, a month-by-month photo album, a journal,
  a PDF report, settings.
- **Age norms** in a YAML file, with corrected age for premature babies (due date), special days
  (illness, teething, trips) and a personal rhythm computed from the last week.
- **Family:** several children per account, invitations by deep link, silent family messages. The creator can delete a
  diary for good (bot: `/family`, app: Settings → «Удалить дневник»).
- **Access:** 7-day free trial, then monthly or yearly access for Telegram Stars. No auto-renewal.
  Referrals give +3 days.
- **Admin page:** users, activity, access, payments and a user list, visible only to `ADMIN_IDS`.

## 2. Tech stack and layout

| Part | Technology |
|---|---|
| Bot | Python 3.12, aiogram 3, APScheduler (long polling, no webhook) |
| API | FastAPI, SQLAlchemy 2 (async), Alembic, PostgreSQL 16, WeasyPrint (PDF) |
| Mini App | React 18, Vite, TypeScript, @telegram-apps/sdk, Recharts |
| Runtime | docker compose: `db`, `api`, `bot`, `webapp` (nginx); `caddy` for HTTPS in production |

```
backend/   app/bot (bot), app/api (REST for the Mini App), app/core (norms, parser, statistics, forecasts),
           app/services, app/data/norms.yaml, alembic/ (migrations), tests/, seed_demo.py
webapp/    React Mini App (nginx serves the static files and proxies /api to api:8000)
deploy/    Caddyfile used on the VPS
docs/      sample CSV for the import feature
```

Containers in production:

```
Internet ──443──▶ caddy ──▶ webapp (nginx) ──/api──▶ api ──▶ db (PostgreSQL)
                                       bot ──────────▶ db
bot / api ──(outbound HTTPS)──▶ api.telegram.org
```

## 3. Configuration

Everything is configured through `.env` (copy `.env.example`). The file is in `.gitignore`: never commit it.

| Variable | Meaning |
|---|---|
| `BOT_TOKEN` | Bot token from [@BotFather](https://t.me/BotFather). **Required.** |
| `BOT_USERNAME` | Bot username without `@`, used for deep links (invites, referrals). |
| `WEBAPP_URL` | Public **HTTPS** address of the Mini App. Telegram opens Mini Apps only over HTTPS. |
| `DOMAIN` | Domain for Caddy on a VPS (production only). |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | Database credentials. docker compose builds `DATABASE_URL` from these. |
| `DATABASE_URL` | Only for running **without** Docker (points to `localhost`). Ignored by docker compose. |
| `DEBUG` | `true` enables `DEV_AUTH_USER_ID` and the API docs. **Must be `false` in production.** |
| `DEV_AUTH_USER_ID` | Log in to the Mini App in a plain browser as this Telegram ID (development only; leave empty in production). |
| `ADMIN_IDS` | Telegram IDs of the owners, comma-separated. They get free access with no time limit and the admin page ([7.8](#78-operations)). Numbers only, not usernames. |
| `FREE_IDS` | Telegram IDs that get free access with no time limit but **not** the admin page, e.g. friends. Same format. |
| `PRICE_MONTH_STARS`, `PRICE_YEAR_STARS` | Subscription prices in Telegram Stars (default 250 and 1990). |
| `TRIAL_DAYS`, `REFERRAL_BONUS_DAYS` | Trial length (7) and referral bonus (3). |

## 4. Run locally with Docker

1. Create a bot in [@BotFather](https://t.me/BotFather) (`/newbot`) and copy the token.
2. `cp .env.example .env` and set `BOT_TOKEN` and `BOT_USERNAME`.
3. Telegram needs an HTTPS address for the Mini App, so expose port `8080` (the `webapp` container) with a tunnel:

   ```bash
   cloudflared tunnel --url http://localhost:8080     # or: ngrok http 8080
   ```

   Put the resulting `https://…` address into `.env` as `WEBAPP_URL`.
4. Start everything:

   ```bash
   docker compose up --build
   ```

   `api` applies the migrations itself (`alembic upgrade head`) and listens on `:8000`;
   `bot` uses long polling, so it needs no public address.
5. Send `/start` to your bot. On startup the bot also sets its menu button to `WEBAPP_URL`.

A cloudflared quick-tunnel gets a new address on every start. Update `WEBAPP_URL` and run `docker compose up -d bot`.

> **Never run two copies of the bot with the same token** (for example locally and on the server). Telegram allows
> one polling client per token; the second one fails with a "Conflict" error.

**Developing the Mini App in a browser, without Telegram:** set `DEBUG=true` and `DEV_AUTH_USER_ID=111` in `.env`, then

```bash
docker compose up -d db api
docker compose exec api python seed_demo.py --user-id 111
cd webapp && npm install && npm run dev        # http://localhost:5173, /api is proxied to :8000
```

## 5. Run locally without Docker (e.g. Windows)

You need Python 3.12, Node 20+ and PostgreSQL 16 with a `drema` role and database (password `drema`). In `.env` set
`DATABASE_URL=postgresql+asyncpg://drema:drema@localhost:5432/drema`, `DEBUG=true`, `DEV_AUTH_USER_ID=111`.

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip install -r requirements-dev.txt        # Linux/macOS: .venv/bin/pip
.\.venv\Scripts\python -m alembic upgrade head
.\.venv\Scripts\python seed_demo.py --user-id 111
.\.venv\Scripts\python -m uvicorn app.api.main:app --port 8000
```

In a second terminal: `cd webapp && npm install && npm run dev` → <http://localhost:5173>.
The bot runs with `python -m app.bot.main` from `backend/` (it needs a real `BOT_TOKEN`).

The PDF report needs the Pango system libraries. They are in the Docker image; on Windows the export answers
"PDF is unavailable" (HTTP 503).

## 6. Demo data and tests

```bash
docker compose exec api python seed_demo.py --user-id <TELEGRAM_ID> [--days 30] [--seed 42]
```

Recreates the "Developer Kid" profile (a boy of about 3 months) for that user: sleeps, night wakings, feedings, diapers,
growth, notes, special days. The data is deterministic (`--seed`) and follows the ranges from the spec, so it is handy for
looking at the Statistics tab. Do not seed a production database with real users unless you mean to.

```bash
docker compose run --rm api pytest -q                       # in the container
cd backend && pip install -r requirements-dev.txt && pytest -q   # locally
cd webapp && npx tsc --noEmit                               # type-check the Mini App
```

The tests are pure (no database): text parser, age norms, sleep classification, personal windows and forecast, hints
and quiet hours, statistics, the Telegram `initData` signature check, admin access and the demo-profile ranges.

## 7. Deploy to a VPS (Docker + Caddy)

The production setup is the same `docker-compose.yml` plus the `docker-compose.prod.yml` overlay. The overlay:

- adds **Caddy**, which obtains and renews a Let's Encrypt certificate automatically and is the **only** container that
  publishes ports (`80` and `443`);
- removes the published ports of `api` (8000) and `webapp` (8080). PostgreSQL is never published.

### 7.1 What you need

- An Ubuntu 22.04/24.04 VPS with a public IPv4 address and root or sudo access.
- **Size:** 1 vCPU / 1 GB RAM works if you add 2 GB of swap (the image build is the memory-hungry step); **2 GB RAM is
  recommended**. As a rough estimate (not measured), the running stack needs a few hundred MB. 20 GB of disk is enough.
- A **domain or subdomain** (for example `drema.example.com`) with an `A` record pointing to the VPS
  (and an `AAAA` record only if you also configure IPv6 in the firewall).
- A bot token from @BotFather and the code in a Git repository.

### 7.2 Prepare the server

```bash
sudo apt-get update && sudo apt-get -y upgrade
```

**Swap** (skip with 2 GB+ RAM):

```bash
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile
sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

**Docker Engine and Compose plugin** from Docker's official repository (the overlay uses `!reset`, which needs
**Docker Compose v2.24 or newer**; the older `docker.io` package from Ubuntu's repository may be too old):

```bash
sudo apt-get install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}") stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo usermod -aG docker $USER      # log out and back in afterwards
docker compose version             # must be v2.24+
```

**Limit container log size** (Docker keeps logs forever by default and can fill a small disk):

```bash
echo '{"log-driver":"json-file","log-opts":{"max-size":"10m","max-file":"3"}}' | sudo tee /etc/docker/daemon.json
sudo systemctl restart docker
```

### 7.3 Firewall: which ports to open

#### Inbound (into the server)

| Port | Protocol | Allow from | Why |
|---|---|---|---|
| **22** | TCP | your own IP if it is static, otherwise anywhere (with key-only login) | SSH administration |
| **80** | TCP | anywhere | Let's Encrypt HTTP challenge and the redirect to HTTPS |
| **443** | TCP | anywhere | The Mini App and the API through Caddy |

`443` has to be open to the whole internet: the Mini App is loaded directly by your users' phones, so you cannot
restrict it to Telegram's address ranges.

**Do not open:** `5432` (PostgreSQL), `8000` (API), `8080` (nginx), `2375`/`2376` (Docker daemon). None of these should be
reachable from outside. **Not needed:** UDP 443 (HTTP/3 is not published by the compose file) and any webhook port:
the bot uses long polling, so Telegram never connects to your server.

#### Outbound (from the server)

Most providers and UFW allow all outbound traffic by default, and then there is nothing to configure. If you restrict it,
allow at least TCP `443` (Telegram Bot API `api.telegram.org`, Let's Encrypt, Docker registries, apt mirrors),
`53` (DNS, UDP and TCP) and UDP `123` (time sync). The bot and the API call Telegram; Caddy calls Let's Encrypt.

#### Set it up with UFW

Allow SSH **before** enabling the firewall, or you will lock yourself out:

```bash
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw limit 22/tcp          # allow SSH and rate-limit repeated connections
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable
sudo ufw status verbose
```

If you use IPv6 (an `AAAA` record), make sure `IPV6=yes` is set in `/etc/default/ufw` before enabling UFW.
If your provider has its own network firewall ("security group"), open the same three ports there as well.

#### ⚠️ Docker bypasses UFW

Docker writes its own iptables rules, and traffic to a **published** container port is handled before UFW's rules. So
`ufw deny 5432` does **not** protect a port that a container publishes. In this project that is safe as long as you:

- always start production with **both** compose files (the overlay removes the `api` and `webapp` ports), and
- never add a `ports:` entry to the `db` service.

Running plain `docker compose up` on a VPS would publish `8000` and `8080` to the whole internet, regardless of UFW.
After the first start, verify what is really listening (section 7.6).

#### Basic SSH hardening (recommended)

First confirm that key-based login works from a second terminal, then disable passwords. The file name starts with
`00-` so that it is read before cloud-init's `50-cloud-init.conf` (for `sshd` the first value wins):

```bash
echo 'PasswordAuthentication no' | sudo tee /etc/ssh/sshd_config.d/00-no-password.conf
sudo systemctl reload ssh
```

### 7.4 DNS

Create an `A` record `drema.example.com → <VPS IP>` and wait until it resolves (`dig +short drema.example.com`).
Start Caddy only after that: repeated failed certificate requests can hit Let's Encrypt rate limits.

### 7.5 Get the code and configure it

For a private GitHub repository, use a read-only **deploy key**:

```bash
ssh-keygen -t ed25519 -C "drema-deploy" -f ~/.ssh/drema_deploy -N ""
cat ~/.ssh/drema_deploy.pub     # GitHub → repository → Settings → Deploy keys → Add (leave "write access" off)
git clone -c core.sshCommand="ssh -i ~/.ssh/drema_deploy -o IdentitiesOnly=yes" git@github.com:YOUR-NAME/drema.git
cd drema
```

Create `.env`:

```bash
cp .env.example .env
chmod 600 .env
nano .env
```

```ini
BOT_TOKEN=<token from BotFather>
BOT_USERNAME=drema_baby_bot
DOMAIN=drema.example.com
WEBAPP_URL=https://drema.example.com
POSTGRES_PASSWORD=<see below>
DEBUG=false
DEV_AUTH_USER_ID=
ADMIN_IDS=<your Telegram ID, see 7.8; can be added later>
FREE_IDS=<IDs of friends who use it for free; optional>
```

- Generate the database password with `openssl rand -hex 24`. Use only letters and digits: compose puts it into a URL.
- **Set `POSTGRES_PASSWORD` before the first start.** PostgreSQL applies it only when the data volume is created;
  changing it later in `.env` does not change the password of an existing database.
- Optional: add `COMPOSE_FILE=docker-compose.yml:docker-compose.prod.yml` to `.env`, then plain `docker compose …` commands
  always use both files. The examples below spell the files out.

### 7.6 Start and verify

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

The first build takes several minutes on a small VPS. Then check:

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml ps        # all services "running"/"healthy"
docker compose -f docker-compose.yml -f docker-compose.prod.yml logs --tail=50 api bot caddy
curl -fsS https://drema.example.com/api/health                            # {"ok":true}
sudo ss -tlnp | grep -E ':(80|443|5432|8000|8080)\s'                      # only 80 and 443 may appear
```

From another machine you can also run `nmap -Pn -p 22,80,443,5432,8000,8080 <VPS IP>`: only 22, 80 and 443 should be open.

Containers use `restart: unless-stopped`, and Docker starts at boot, so the stack comes back after a reboot.

### 7.7 Connect it to Telegram

- The bot sets its **menu button** to `WEBAPP_URL` on every start, so nothing else is needed. You can also set it by
  hand: @BotFather → `/mybots` → your bot → **Bot Settings → Menu Button**.
- Optional direct link `t.me/<bot>/app`: @BotFather → `/newapp`, use the same URL.
- Open the bot, send `/start`, go through onboarding and open the app.
- Payments: see [section 8](#8-telegram-stars-payments). Stars are real money, so test with the cheapest plan.

### 7.8 Operations

**Update to a new version** (migrations run automatically when `api` starts):

```bash
git pull
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
docker image prune -f           # remove old images to save disk
```

A restart of the bot drops in-progress onboarding dialogs (their state is kept in memory); saved data is not affected.

**Free access and the admin page.** Send `/start` to the bot first, then look up your numeric Telegram ID:

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml exec db sh -c \
  'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "select id, first_name, username, created_at from users order by created_at limit 20"'
```

Put it in `.env` as `ADMIN_IDS=123456789` (several: `ADMIN_IDS=123456789,987654321`).
To give someone free access **without** the admin page, put their ID in `FREE_IDS` instead. Then recreate the
containers that read these settings:

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d api bot
```

Access follows the **creator** of a diary, so everyone you invite to your child's diary uses it for free as well.
The admin page is in the Mini App: **Settings → «Статистика сервиса»**. It shows counts and accounts, never children's
names or diary records.

**Logs:** `docker compose -f docker-compose.yml -f docker-compose.prod.yml logs -f --tail=100 bot`

**Backup** the database and the photos. They are separate: the photo files live in the `media` volume and are **not** in
the database dump.

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml exec -T db pg_dump -U drema drema | gzip > drema-$(date +%F).sql.gz
docker compose -f docker-compose.yml -f docker-compose.prod.yml exec -T api tar czf - -C /app/media . > drema-media-$(date +%F).tar.gz
```

Photos are shrunk on the phone before upload, so plan for roughly 15 MB per child for a full three-year album.

Run it daily from cron and **copy the files off the server** (another machine or object storage). A backup that lives
only on the same disk is not a backup. For example, `crontab -e`:

```cron
0 3 * * * cd /home/ubuntu/drema && docker compose -f docker-compose.yml -f docker-compose.prod.yml exec -T db pg_dump -U drema drema | gzip > /home/ubuntu/backups/drema-$(date +\%F).sql.gz && find /home/ubuntu/backups -name 'drema-*.sql.gz' -mtime +14 -delete
30 3 * * 0 cd /home/ubuntu/drema && docker compose -f docker-compose.yml -f docker-compose.prod.yml exec -T api tar czf - -C /app/media . > /home/ubuntu/backups/drema-media-$(date +\%F).tar.gz && find /home/ubuntu/backups -name 'drema-media-*.tar.gz' -mtime +30 -delete
```

**Restore.** The API creates the tables when it starts, so the database has to be recreated first. Stop the
writers, recreate the database, load the dump, start them again:

```bash
F="-f docker-compose.yml -f docker-compose.prod.yml"
docker compose $F stop api bot
docker compose $F exec -T db psql -U drema -d postgres -c "DROP DATABASE drema;" -c "CREATE DATABASE drema OWNER drema;"
gunzip -c drema-2027-01-01.sql.gz | docker compose $F exec -T db psql -U drema drema
docker compose $F start api bot
docker compose $F exec -T api tar xzf - -C /app/media < drema-media-2027-01-01.tar.gz   # the photos
```

(Adjust `drema` if you changed `POSTGRES_USER` / `POSTGRES_DB`. This replaces everything in the database.)

### 7.9 Go-live checklist

- [ ] `DEBUG=false`, `DEV_AUTH_USER_ID` empty, a strong `POSTGRES_PASSWORD` set before the first start.
- [ ] `.env` has mode `600` and is not in Git.
- [ ] Firewall enabled; only `22`, `80`, `443` reachable from outside (checked with `ss` / `nmap`).
- [ ] SSH password login disabled; the system gets security updates (`sudo apt-get install unattended-upgrades`).
- [ ] Daily database backup and a weekly photo backup, copied off the server, and a restore that you have tried once.
- [ ] The placeholder terms and privacy pages in `webapp/public/legal/` are replaced with real texts.
- [ ] One real Stars purchase of the cheapest plan went through.

### 7.10 Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| Caddy cannot get a certificate (see `logs caddy`) | DNS does not point to the VPS yet, or port 80/443 is blocked by UFW or the provider's firewall. |
| Compose cannot parse `docker-compose.prod.yml` (an error mentioning `!reset` or `ports`) | Docker Compose is older than v2.24. Install the plugin from Docker's repository (7.2). |
| The build is killed or the server hangs | Out of memory. Add swap (7.2) or use a 2 GB VPS. |
| Bot log: `TelegramConflictError` | Another copy of the bot with the same token is running (your PC, an old container). Stop it. |
| Bot log: `Unauthorized` | Wrong `BOT_TOKEN`. Fix `.env`, then `docker compose … up -d bot`. |
| The Mini App opens blank or shows an error | `WEBAPP_URL` is not the exact HTTPS address of your domain, or the API is down (`curl …/api/health`). |
| "PDF is unavailable" | The Pango libraries are missing. This should not happen in the Docker image; check `logs api`. |
| Changed `POSTGRES_PASSWORD`, API cannot connect | The password is fixed when the volume is created. Restore the old value, or reset the password with `ALTER USER` inside `db`. |

## 8. Telegram Stars payments

Invoices use the `XTR` currency with no payment provider, so there is nothing to configure in @BotFather. Prices are
`PRICE_MONTH_STARS` and `PRICE_YEAR_STARS`. There is no auto-renewal and no reminder when access ends: paid
features close and offer to subscribe. `/paysupport` is a command that Telegram requires every bot that accepts payments to provide.

## 9. Extension points

- Voice marks: `app/services/voice.py` (`transcribe()`), to be wired into the voice-message handler.
- AI insights: `app/services/ai_insights.py` (rule-based now; the interface is ready for an LLM).
- FSM storage in Redis instead of memory: `app/bot/main.py`.

## Important

Drema's hints are guidelines based on general age norms and the parents' own records. They are **not medical advice**.
The texts in `webapp/public/legal/` are templates: replace them before a public launch.
