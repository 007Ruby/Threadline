# Setup guide

The commands assume Git Bash, macOS or Linux. On Windows, replace `.venv/bin/` with `.venv/Scripts/`.

## What you need

- Python 3.12 or newer
- Node 22 or newer
- Docker Desktop, for the local test database

## 1. Create the repository

Start in a new, empty folder, away from your existing code.

```bash
git init -b main
git commit --allow-empty -m "chore: initial commit"
```

## 2. Run and merge each branch

Run the scripts in order, from the repository root, on `main`. After each one, run the tests listed for it and then merge it:

```bash
git switch main
git merge --no-ff <branch-name> -m "merge: <branch-name>"
```

| Script | Branch |
| --- | --- |
| `01-backend-foundation.sh` | `chore/backend-foundation` |
| `02-users-auth.sh` | `feat/users-auth` |
| `03-data-model.sh` | `feat/data-model` |
| `04-frontend-shell.sh` | `feat/frontend-shell` |
| `05-frontend-pages.sh` | `feat/frontend-pages` |
| `06-setup-guide.sh` | `docs/setup-guide` |

### After script 01

```bash
docker compose up -d
cd backend
python -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

Paste the printed value into `DJANGO_SECRET_KEY` in `backend/.env`. `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS` and `DATABASE_URL` already suit local development. Then run:

```bash
.venv/bin/python -m pytest
cd ..
```

### After script 02

Add these lines to `backend/.env`. The placeholders are enough for the tests.

```
FRONTEND_URL=http://localhost:5173
TIME_ZONE=Asia/Dubai
MICROSOFT_CLIENT_ID=replace-me
MICROSOFT_CLIENT_SECRET=replace-me
```

Then run `cd backend && .venv/bin/python -m pytest && cd ..`.

On the hosted version the frontend and the API have different addresses, so two more settings matter there and are left unset in development. In the backend's `.env`, `COOKIE_DOMAIN` is the shared parent domain (such as `.threadlinecm.com`), so the frontend can read the CSRF cookie the API sets. In the frontend's build settings, `VITE_API_URL` is the API's address. `FRONTEND_URL` must be the hosted frontend's address, because only it may call the API with the login cookie.

### After script 03

Run `cd backend && .venv/bin/python -m pytest && cd ..`.

### After scripts 04 and 05

```bash
cd frontend
npm ci
npm test
npm run build
cd ..
```

### After script 06

Run `cd backend && .venv/bin/python -m pytest && cd ..`.

## 3. See the app without signing in

```bash
cd frontend
cp .env.example .env.local
```

Set `VITE_PREVIEW_WITHOUT_SIGN_IN=true` in `.env.local`, then run `npm run dev` and open http://localhost:5173. This setting is ignored in production builds.

## 4. Sign in

Accounts use a username and password. Open http://localhost:5173 and choose **Create an account**. The first account in a company becomes its administrator.

## 5. Move the app's database to Supabase

Tests always stay on the local Docker database. Only `DATABASE_URL` points to Supabase.

1. Create a Supabase project in the region you've decided on.
2. Select **Connect** and copy the **session pooler** connection string. Don't use the transaction pooler.
3. Put it in `DATABASE_URL` in `backend/.env`, adding `?sslmode=require` to the end. Percent-encode any special characters in the password.
4. Run `cd backend && .venv/bin/python manage.py migrate`.
5. In the project's Data API settings, turn off the Data API, because Django is the only app that should reach this database.

Each migration also turns on row level security for every table as a second layer of protection.

## Rename the product

Change `frontend/src/brand.ts` and the `<title>` in `frontend/index.html`.

## Connect the chatbot to OpenAI

Add your key to `OPENAI_API_KEY` in `backend/.env`, then restart the backend. `OPENAI_CHAT_MODEL` and `OPENAI_EMBEDDING_MODEL` can change the models without code changes. `CONTRACT_CONTEXT_MODE` chooses between searching the contract (`hybrid`) and sending all of it (`full`). Contract and email text is sent to OpenAI when the chatbot answers, so check this is acceptable before using real project data.

## Load the demo project

With `DJANGO_DEBUG=true`, run `.venv/bin/python manage.py seed_demo` from `backend`. Then sign in as `demo` with password `ReemGardens2026`. The project includes events, emails, due dates and the SAMA/BuildCo sample contract with its priority order confirmed. Running the command again does nothing once the demo account exists.

## Use the chatbot

Open **Chatbot** and ask a question. It can answer about the contract, your events, items still waiting in the inbox, and how Threadline itself works. Attaching an event is optional, and makes the answer more precise. Each answer cites its sources: select a contract citation to read the clause, or an event or record citation to open it. The chatbot only answers and links; it doesn't write claims, RFIs or letters. Nothing is ever sent.

To try the screens without an OpenAI key, add `AI_PROVIDER=fake` to `backend/.env` and restart the backend. Every answer is then "Fake answer.", which is only useful for checking the screens work.

Chats are private to the person who wrote them. Asking is limited to 20 messages a minute for each person.

## Receive emails

Every email, real or test, goes through the same intake. It's stored once, and a reply joins the thread of the email it answers.

### Test emails, during development

Load a folder of `.eml` files into the demo project, or into any project by its ID:

```bash
cd backend
.venv/bin/python manage.py load_emails records/fixtures/test_emails --demo
.venv/bin/python manage.py load_emails path/to/folder --project <project-id>
```

This only runs with `DJANGO_DEBUG=true`, and running it again adds nothing new. `records/fixtures/test_emails/EXPECTED.md` lists where each test email should end up. Outlook and Gmail can both save a real email as an `.eml` file to test with.

### Real emails, through forwarding

Each member forwards their own mailbox, so every email has an owner and stays in that person's inbox until they file it. An inbound email service gives you an address. Every email sent to it is posted to your secret forwarding URL. These steps use Postmark, but any service that posts the raw email works.

1. In Threadline, open **Settings → Your email forwarding**. Enter your email address and select **Turn on forwarding**. Copy the URL, which is only shown once. Each colleague does the same for their own mailbox.
2. In Postmark, create a server and open its **Default Inbound Stream**. Paste the URL as the webhook URL, and turn on **Include raw email content in JSON payload**.
3. In Outlook, add a rule that **redirects** project emails to the Postmark inbound address. Redirect, unlike forward, keeps the original sender. To record sent emails, BCC the inbound address.

Postmark has to reach the URL over the internet. Locally, run a tunnel such as `ngrok http 8000`, then use the tunnel's address in place of `localhost:5173` in the URL. Add the tunnel's host to `DJANGO_ALLOWED_HOSTS` in `backend/.env`.

### Who sees which emails

Each person's inbox holds only emails from their own mailbox. An unfiled email is visible to nobody else. Filing an email shares it with every project member on its events, unless **Keep private** is ticked, in which case only its owner sees it on those events and colleagues see no sign of it. `records/visibility.py` holds this rule, and every list, count, search, download and AI prompt goes through it.

### Your Gmail, read directly

`sync_mail` reads a Gmail inbox and sent folder and imports new emails into the project that uses that address. If you're in more than one project, each email goes to the project it's about, or waits in **Choose a project** when that isn't clear. Emails you receive land in **Action required**. Emails you send land in **You**, where they can be filed under events too. Nothing in Gmail is changed: folders are opened read-only and emails are not marked as read.

1. In your Google Account, turn on **2-Step Verification**, then open **myaccount.google.com/apppasswords**, create an app password called Threadline and copy the 16 letters. Gmail refuses your normal password here.
2. Add these lines to `backend/.env`. Put the address you'll send test emails from in `IMAP_ONLY_ADDRESSES`, so the rest of your Gmail stays out of Threadline (and away from the AI):

   ```bash
   IMAP_USERNAME=you@gmail.com
   IMAP_PASSWORD=abcdabcdabcdabcd
   IMAP_ONLY_ADDRESSES=you@uni.example.edu
   ```

3. Give a project your Gmail address, for example with `seed_practice` below, then run this in a second terminal and leave it open:

   ```bash
   cd backend
   .venv/bin/python manage.py sync_mail
   ```

It checks every 60 seconds (`--every 30` to change it, `--once` to check once). `IMAP_HOST` defaults to `imap.gmail.com`; another provider's IMAP server works the same way. Only emails sent after the project was connected are imported, and each is imported once, however often it runs. To disconnect, stop the command and delete the app password in your Google Account.

### Practise with your own Gmail

The practice project starts part-way through a job, with events, monthly payments, their emails and due dates, on your own account and connected to your Gmail. It also adds a colleague, Noor Khalil (username `noor`, password `Practice-Noor-2026`, development only), with her own mailbox and a private record, so you can sign in as each person and see what the other can't. For trying drafting, it leaves one email unfiled (the mobile crane hire), keeps one of yours private (the TC-1 service record), and sets your company's email domain to `buildco.example` if none is set, so the site team's emails count as internal. A site note on the crane event, typed into Threadline with a photo attached, shows the approval popup when a claim using it is downloaded. The practice seed guide describes every record and what each person sees. Sign up in the app first, set up `sync_mail` as above, then:

```bash
cd backend
.venv/bin/python manage.py seed_practice --username <your-username> --email you@gmail.com
.venv/bin/python manage.py sync_mail
```

To show the app without sending anything, deliver the 27 practice emails (18 to you, 9 to Noor) as if they'd been emailed. `--emails waiting` leaves them in the inbox with the AI's suggestions, ready to sort in front of someone. `--emails filed` also files each one where the guide says, so every event has its history. They always go to the practice project, even when you have others. `--reset` replaces your existing practice project:

```bash
.venv/bin/python manage.py seed_practice --username <your-username> --email you@gmail.com --reset --emails waiting
```

Add `--every-step` for a second practice project, "Safa Clinic", which has one record at every step: each point of a payment, a variation and a claim, one in dispute, a variation half asked for, everything the Engineer can answer, and every suggestion the AI can make. All of it works with the AI off. Each event says which step it shows. Leave it out when you're practising with your own Gmail, because someone in two projects is asked which one each new email belongs to:

```bash
.venv/bin/python manage.py seed_practice --username <your-username> --email you@gmail.com --reset --emails filed --every-step
```

With `OPENAI_API_KEY` set, each email is sorted by the AI and the scanned pumping log is read from its page images, so this makes about 35 AI calls (more with `filed`, which also looks for due dates).

Otherwise, send emails to your Gmail from another address, and reply from Gmail. Within a minute each appears in the practice project's inbox: received emails in **Action required** or **Not relevant**, your replies in **You**. The practice guide lists what to send and where each should end up. The demo project is not changed.

### Measure how well emails are sorted

`eval_triage` sends the practice emails E1 to E14 through the real intake and scores where the AI files each one against the practice guide's answers. It works in a temporary copy that is rolled back, so nothing is saved and no project changes. It needs `OPENAI_API_KEY`, and each run costs one AI call per email.

```bash
cd backend
.venv/bin/python manage.py eval_triage --runs 3 --json before.json
```

Each wrong answer shows what was expected, what the AI chose and its reason. The AI doesn't answer the same way every time, so run it more than once. Save a baseline with `--json`, change the instructions in `records/triage.py`, then run it again and compare.

### Attachments

Every email attachment is kept as it arrived in `backend/private_media/`, which is never committed and never served directly. Members download attachments through the app. The text of PDFs is read when the email arrives: from the PDF's text layer where there is one, and by the AI for scanned pages (up to `OCR_MAX_PAGES`, 10 by default). After pulling this change, install the new package with `.venv/bin/pip install -r requirements-dev.txt`.

## How emails are sorted

When an email arrives, Threadline suggests where it belongs:

- A reply to an email that's already filed goes with that email's event, without asking the AI.
- IPAs, IPCs and remittances are suggested for that month's payment, which holds its own emails.
- Otherwise the AI suggests an existing event or a new one. The email waits in **Action required** with the suggestion selected. Select **Save** to confirm it, or choose another event.
- A suggested new event says what caused it (Variation, Access delay, Information delay, Site conditions or Other) with the words that show it. If the email doesn't make the cause clear, you pick it.
- It opens a filled-in form. Change anything you like and save. You're taken back to the email with the new event chosen, ready to save.
- Emails the AI judges not relevant go straight to **Not relevant**, with the reason. **Move back to Action required** returns one and suggests an event for it.

If the AI can't be reached, Threadline suggests the closest event by wording, and never files an email as not relevant. Every decision you make is recorded against its suggestion, so the AI's accuracy can be measured later.

## Adding a contract

A project manager opens **Contract** and chooses **Upload the contract**, as a PDF or a Word (.docx) file. Threadline shows what it read, with anything that looks wrong, and uses it only after **Use this contract**. Scanned copies are refused, because they can't be read yet. `manage.py ingest_contract <project id> <file>` still adds one without that check, for tests.

## Due date sources and AI reports

Due dates come from the contract's own time limits. Threadline reads them from the contract and lists them in **Contract → Contract dates**, each with the clause behind it, ready to accept. This needs `OPENAI_API_KEY`. **Read the contract again** on that page reads it afresh, for a contract added before this existed or read badly. Threadline then counts each due date itself, from the record that starts the clock, and shows it in **What's next** on the event or payment. Its **Why?** button shows the clause, the record and the count, each with a link.

To report the AI getting something wrong, use **This source is wrong** in a Why? popup, or **Not helpful** under a chat answer. Each report is kept for the person who made it, under **Contract → Project details**. Ticking **Escalate** also shares it with the Threadline team.

### The Review page, for the Threadline team

Make your own account staff, then sign out and back in:

```bash
cd backend
.venv/bin/python manage.py make_staff <your-username>
```

A **Review** link appears in the menu. It lists escalated reports from every company, with what the AI did, what it relied on and the person's comment. Set a status and a team note on each. Every report a staff member opens is recorded in that company's history. `make_staff <username> --remove` takes access away.

## What's checked before anything is saved

Threadline asks before saving something that looks wrong, such as a date in the future, more certified than you asked for, or closing an event with a contract date still running. Nothing is ever blocked. "Carry on" saves it, and the question and any reason stay in the history. The checks are in `backend/tracking/guards.py` and `backend/drafting/checks.py`.

The AI's own answers are checked first, in `backend/records/quotes.py`: a quote has to be in the source word for word, and a number of days has to be the one the quote gives. **Contract → Project details** shows how many answers failed in the last 30 days, and why. An email that seems to be written to an AI is held until someone has read it.

## Sign in with Microsoft (optional)

Threadline can offer "Sign in with Microsoft" beside username and password. It asks Microsoft only who the person is (basic sign-in), never for email, and keeps no Microsoft tokens. Without these settings the button is hidden and nothing else changes.

1. In the Azure portal, open **Microsoft Entra ID → App registrations → New registration**.
2. Name it Threadline. Under **Supported account types**, choose accounts in any organisational directory and personal Microsoft accounts.
3. Under **Redirect URI**, choose **Web** and enter `http://localhost:5173/api/auth/microsoft/callback/`. Register.
4. Open **Authentication**, add a second Web redirect URI `https://api.threadlinecm.com/api/auth/microsoft/callback/`, and save.
5. From **Overview**, copy the **Application (client) ID** into `MICROSOFT_CLIENT_ID`.
6. Open **Certificates & secrets → New client secret**. Copy its **Value** straight into `MICROSOFT_CLIENT_SECRET` in `backend/.env`. Never commit it or paste it anywhere else, and note its expiry date so you can replace it in time.
7. Under **API permissions**, the default Microsoft Graph `User.Read` can be removed: sign-in doesn't need it.
8. Set `MICROSOFT_REDIRECT_URI` to the callback for that machine: `http://localhost:5173/api/auth/microsoft/callback/` on your laptop, `https://api.threadlinecm.com/api/auth/microsoft/callback/` on the server. Restart the backend.

The first person from an organisation chooses a username and names the company; colleagues from the same organisation join it as members, and see a project once someone adds them. Personal Microsoft accounts each get a company of their own. Someone with a username account can connect Microsoft from Settings.

## The daily check

Once a day, Threadline looks for steps worked out by code alone, such as a reply that is now late. Run it by hand:

```bash
cd backend && .venv/bin/python manage.py daily_check
```

On a server, run the same command once a day with cron, as the user that runs the app, from the `backend` folder.
