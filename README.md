# BookLens

BookLens is an academic book availability app. Flask provides username/password
authentication and role protected APIs. Supabase PostgreSQL stores users and
books; private Supabase Storage stores the actual cover images. React provides
an admin workspace and a student catalogue. Supabase Auth is not used.

## Requirements

- Windows 10 or 11
- Python 3.11 or 3.12 (EasyOCR/PyTorch may not yet publish wheels for every
  newer Python version)
- Node.js 20 LTS or newer and npm
- An existing Supabase project with the BookLens schema and `book-covers`
  bucket applied

## 1. Configure Supabase

Preserve the existing two-table schema in `database/schema.sql` and its
Supabase migration. If it has not been applied to the project yet, use the
Supabase SQL Editor or the existing migration. It enables RLS and creates a
private `book-covers` bucket. This application does not create or duplicate
database tables at runtime.

In Supabase **Project Settings → API**, copy the Project URL and service-role
secret. From PowerShell at the BookLens root:

```powershell
Copy-Item .env.example .env
notepad .env
```

Set `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, and `FLASK_SECRET_KEY`. Use a
long random Flask secret; for example, generate one with:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Keep `.env` private. The service-role key is only used by Flask and must never
be copied into the frontend. Set `COOKIE_SECURE=true` when serving over HTTPS.

## 2. Install and start Flask

From the BookLens root:

```powershell
py -3.12 -m venv backend\.venv
.\backend\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r backend\requirements.txt
python -m backend.services.model_training
```

If PowerShell blocks venv activation, either open a permitted PowerShell
session or run the interpreter directly as
`backend\.venv\Scripts\python.exe`.

Create the first admin account. This prompts for the password without putting
it in shell history. Use the same command to provision student accounts:

```powershell
python -m flask --app backend.app create-user
```

Start the API in one PowerShell window:

```powershell
python -m flask --app backend.app run --host 127.0.0.1 --port 5000
```

BookLens uses the OCR and metadata stages in the project-root `ml` package.
The checked-in EasyOCR weights in `ml/models/easyocr` are used locally; if
those files are absent, EasyOCR may download them on first use. Scanning also
normalizes image orientation, enhances contrast, tries alternate rotations,
and extracts title, author, publisher, ISBN, and edition candidates. These
remain editable suggestions and must be verified by an administrator before
saving. The scan endpoint does not call the optional Google Books or Open
Library lookups from `ml.pipeline`.

## 3. Install and start React

In a second PowerShell window:

```powershell
cd frontend
npm install
npm run dev
```

Open the local URL printed by Vite (normally `http://127.0.0.1:5173`). Vite
proxies `/api` requests to Flask on port 5000. Both the admin and student use
the same API and Supabase project. Sign in with an account created above.

For a same-origin deployment, build the frontend with `npm run build` from
`frontend`; Flask serves the generated `frontend/dist` files from the same host
as its API. Put that host behind HTTPS and set `COOKIE_SECURE=true`.

## Deploying the frontend and API

Vercel serves the React frontend. The Flask API must also be deployed to a
Python-capable host; Vercel's static frontend does not run this Flask app.
Set VITE_API_BASE_URL in Vercel to the HTTPS base URL of the Flask service,
then redeploy the frontend. On the Flask host, set FRONTEND_ORIGIN to the
exact deployed Vercel origin, COOKIE_SECURE=true, and
COOKIE_SAMESITE=None so credentialed cross-origin requests and session
cookies can work. Keep the Supabase service-role key and Flask secret only in
the API host's environment variables. Do not put backend secrets in Vercel's
VITE_ variables.

## Admin workflow

1. Sign in as an admin and open **Add a book**.
2. Capture a cover with the device camera or choose a JPEG, PNG, or WebP file.
   The Flask service crops and corrects the cover, then the `ml` preprocessing
   and OCR stages enhance the image, detect text, and organize recognized lines
   into editable metadata candidates.
3. Use **Adjust crop** if the detected boundaries need manual correction.
   Review the editable title, author, branch, subject, and availability fields.
4. Save the book. The cover is uploaded to the private bucket under a unique
   path and the path is saved in the existing `books.cover_image` column.
5. Manage the catalogue to edit metadata, replace covers, toggle availability,
   or permanently delete a book and its cover.

## Student workflow

Students can search the shared catalogue by title, author, or subject; browse
engineering branches; filter by the subjects represented in matching books;
open book details; and see the current availability. Signed cover URLs are
generated by Flask for the private bucket.

## Book subject classification

The cover scan sends EasyOCR's extracted title and author through the small
TF-IDF + LinearSVC classifier in `backend/services/subject_classifier.py`.
An available suggestion is shown beside the OCR text and can prefill the
editable subject and branch fields. The administrator must review and save the
form; predictions are never written automatically. If the model is missing,
the text is empty, or the top two LinearSVC decision scores are too close, the
response asks the administrator to select both fields manually. The score
margin is a heuristic over uncalibrated decision scores, not a probability.

`backend/datasets/book_subjects.csv` currently contains 30 genuine book records
(3 per requested subject), each with a publisher or author/catalogue source URL.
The dataset is a small, hand-curated seed, not a representative production
corpus. Its stratified held-out test set is only 11 records (about one per
class), so metrics are highly uncertain and must not be presented as evidence
of good generalization. Grow the dataset with independently verified books
before relying on these predictions.

Train/evaluate the model from the repository root:

```powershell
backend\.venv\Scripts\python.exe -m backend.services.model_training
```

The script normalizes and deduplicates metadata, splits raw rows before fitting
the evaluation TF-IDF vectorizer, prints accuracy, macro precision/recall/F1
and the confusion matrix, and writes detailed metrics to
`backend/models/evaluation.json` plus `confusion_matrix.csv`. Only after the
held-out evaluation does it fit the deployable vectorizer/classifier on all
available records and serialize them to `backend/models/subject_classifier.joblib`.
Retrain after updating the CSV. The small seed metrics are not a quality
guarantee.

## API overview

- `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me`
- `GET /api/branches`, `GET /api/books`, `GET /api/books/{id}`
- `GET /api/admin/dashboard`, `GET /api/admin/books`, `POST /api/admin/books`
- `POST /api/admin/books/scan`, `PUT /api/admin/books/{id}`
- `PATCH /api/admin/books/{id}/availability`, `DELETE /api/admin/books/{id}`

Admin endpoints require an admin session. Book browsing requires an authenticated
admin or student session. Passwords use Werkzeug hashes; the API never returns
password hashes. Session cookies are HTTP-only and same-site.

## Build and verify

```powershell
python -m compileall backend
cd frontend
npm run build
```

Run backend tests with `backend\.venv\Scripts\python.exe -m unittest discover -s backend\tests`.

For an end-to-end Supabase check, create an admin and a student as above, add a
book from the admin interface, sign out and sign in as the student, then search
for the new title and confirm its signed cover and availability. Toggle its
availability as admin and reload the student catalogue to confirm that the
shared record updates.

## Troubleshooting

- **Supabase connection error:** check `.env`, project URL, service-role secret,
  and that the existing schema/storage migration was applied.
- **401 after login:** check the system clock and keep both UI/API on localhost;
  use the browser's network panel to confirm cookies are sent.
- **OCR model download error:** ensure the backend host can download the
  EasyOCR model and has enough disk space. Image cropping does not invent or
  replace the cover.
- **Camera unavailable:** browsers require localhost or HTTPS and camera
  permission. The image upload option remains available.
- **Python dependency install fails:** use Python 3.11 or 3.12 and install in a
  fresh virtual environment; EasyOCR depends on PyTorch platform wheels.
