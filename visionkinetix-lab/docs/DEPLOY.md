# Put it online

Two ways. Both use the same code, and nothing in it depends on one host.

| | One server | Split |
|---|---|---|
| What runs where | Everything on one machine, with Docker | Web app on Vercel or any Node host, database on Neon, film in a private bucket, analyzer on any machine with Docker |
| Good for | A first public test | Many uploads at once |
| Film sits on | Your server | Your bucket (Cloudflare R2, AWS S3 or similar) |
| Tested | Yes, in containers over HTTPS with a real film, on a private test machine | The bucket was tested with a stand-in. Vercel and Neon weren't tested |

## One server

You need a Linux machine with Docker, 4 or more CPU cores, 8 GB of memory, and free disk for the film waiting in line. Point your domain at it first.

```bash
cd visionkinetix-lab
cp .env.example .env        # fill it in
docker compose up -d --build
```

It gets its own HTTPS certificate. Open `https://your-domain`, and check `https://your-domain/api/health`. It should say `"ok": true, "analyzer": true`.

- **Update:** pull the new code and run the last command again. The database updates itself, and a film being analyzed picks up where it left off.
- **Training videos:** run this once a day from the server's scheduler. It removes videos that went offline.
  `curl -H "Authorization: Bearer $CRON_SECRET" https://your-domain/api/cron/content`
- **Backups:** back up the `db` volume. Don't back up `film`.

## Split

1. **Database.** Create one on Neon and copy the pooled address.
2. **Bucket.** Create a private one just for this site, then:
   - Allow `PUT` from your site's address in its CORS rules, and expose the `ETag` header.
   - Add a lifecycle rule that deletes everything after 14 days and unfinished uploads after 3. It's a safety net. The app deletes film itself.
3. **Web app.** On Vercel, from the `visionkinetix-lab` folder:
   - Make a project with the root directory `web` and the build command `npm run db:migrate && npm run build`.
   - Set `APP_URL`, `STORAGE` and the other settings below, then run `vercel deploy --prod`.
   - Until the bucket and analyzer exist, set `STORAGE=off`. The site opens without film.
   - On any other host, use `web/Dockerfile`.
4. **Analyzer.** Run `worker/Dockerfile` with the same `DATABASE_URL` and storage settings. Start more copies to analyze more films at once.

## Settings

| Setting | What it does | If you leave it out |
|---|---|---|
| `DATABASE_URL` | PostgreSQL address | Won't start |
| `APP_URL` | The address people open. `https://` turns on the public limits | Won't start |
| `SMTP_URL`, `MAIL_FROM` | Password resets and email confirmation, through any SMTP service. Like `smtps://user:pass@host:465` and `Lab <lab@example.com>` | Nobody can reset a password |
| `OPERATOR_NAME`, `CONTACT_EMAIL` | Who runs the site, on the privacy page | The page says it's missing |
| `SIGNUP_CODE` | Only people with the code can sign up | Anyone can sign up |
| `CRON_SECRET` | Protects the daily video check | The check is off |
| `STORAGE=s3`, `S3_BUCKET`, `S3_REGION`, `S3_ENDPOINT`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY` | Film in a bucket | Film on the server's disk |
| `STORAGE=off` | Opens the site without film. Feed and drills work, and nobody can add a game | |
| `S3_PUBLIC_ORIGIN` | The bucket's address, so browsers may upload to it | Won't start with `STORAGE=s3` |
| `MAX_FILMS_PER_WEEK` | Films per family in 7 days | 4 on a public site |
| `MAX_FILMS_AT_ONCE` | Films per family in progress | 2 on a public site |
| `MAX_FILMS_IN_LINE` | Films waiting across the whole site | 50 on a public site |
| `MAX_FILM_GB` | Largest film | 60 |
| `TRUST_PROXY_HOPS` | How many proxies sit in front of the app. 2 if Cloudflare is in front of another host | 1 |
| `VK_MAX_FILM_HOURS` | Longest film (analyzer) | 4 |
| `YOUTUBE_API_KEY` | Finds new training videos | Uses the starter list |

Every setting is read when the app starts, so one build works on any host. The server prints what's missing, and won't start with settings that would lose film.

## How much it can handle

A 32-minute half takes about 1.3 hours on 4 cores. One analyzer does about 18 halves a day, or 9 full games. Fifty films in line would be a 3-day wait, so lower `MAX_FILMS_IN_LINE` or add analyzers before opening sign-ups. Cost depends on how many analyzers you run, not on how many people sign up.

## Before you let the public in

| | Why |
|---|---|
| **Have a lawyer review it** | Film of minors, parental consent and children's privacy laws like COPPA. `/privacy` describes what the software does. It isn't a legal policy, and there are no terms of use yet |
| **Score it on real games** | Accuracy is only known for computer-generated games. See [BENCHMARK.md](BENCHMARK.md) |
| **Start with `SIGNUP_CODE`** | A few families first, so you see real film before strangers do |
| **Confirm you can use the name** | VisionKinetix is an existing brand |
| **Send yourself a password reset** | Email was tested with a stand-in mail server only |
