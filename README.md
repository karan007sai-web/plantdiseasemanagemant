# Plant Disease Management System

**[Open the live demo](https://plant-disease-management.onrender.com/)**

Upload a leaf photo to try the analysis and translation features. The first visit may take a minute while the free server wakes up.

A college mini-project for exploring visible leaf symptoms. It runs locally on a laptop and uses Google Gemini for inference. No training, datasets, GPU, model weights or JavaScript build tools are needed.

## Quick start

Use Python 3.11 or newer (3.12 recommended). Extract the ZIP and open a terminal in the folder containing app.py.

1. Install the dependencies with `python -m pip install -r requirements.txt`.
2. Get a [Gemini API key](https://aistudio.google.com/apikey). Rename the included `.env.example` to `.env` and replace only `your_api_key_here` with the key. On Windows, enable file extensions to avoid creating .env.txt. Alternatively, run `copy .env.example .env` then `notepad .env` in PowerShell.
3. Run `python app.py`. Open [http://127.0.0.1:5000](http://127.0.0.1:5000). Stop with Ctrl+C. Restart after configuration changes.

Use `py` instead of `python` for both commands if your Windows installation uses the Python launcher. An optional virtual environment can be created before installation with `python -m venv .venv` and activated in Windows Command Prompt with `.venv\Scripts\activate.bat`.

## Features and demo

- Browse or drop one clear, well-lit leaf photo. Verify the preview and click Analyze Leaf. The button locks during processing.
- Read plant, condition, suspected disease, qualitative confidence, symptoms, possible causes, treatment and prevention beside the image.
- Select Kannada, Hindi, Tamil or Telugu, then return to English. Open History to revisit the original report.
- Try a photo of a non-plant object to demonstrate rejection. Only successful leaf reports are saved.

## Architecture and technology

HTML templates, CSS and plain JavaScript handle selection, preview, progress and rendering. Python Flask receives multipart uploads. Pillow validates and resizes photos. Python's urllib sends HTTPS requests to Gemini. SQLite stores reports, with JPEG files on disk. python-dotenv loads server-only configuration.

| Route | Purpose |
| --- | --- |
| GET / and /about | Upload form and project guide |
| POST /analyze | Validate, classify, save and return a result URL |
| GET /result/<id> and /image/<id> | Show a report and its resized photo |
| POST /translate/<id>/<language> | Translate stored text or return original English |
| GET /history | List successful analyses newest first, in UTC |

The JavaScript client adds the X-Leaf-App header to POST requests. Flask runs on the loopback interface only.

## Project structure

| Path | Contents |
| --- | --- |
| app.py | Routes, upload checks, database initialization and storage |
| vision.py | Gemini REST client, prompt, JSON schema and response validation |
| templates/ | Shared base, index, result, history and about pages |
| static/css/style.css and static/js/script.js | Responsive layout and browser interactions |
| database/plant_disease.db | Automatically created analysis_history table |
| database/images/ | UUID-named JPEG copies created after analysis |
| .env.example, .gitignore, requirements.txt | Configuration, exclusions and dependencies |
| test_app.py | Offline tests using simulated API responses |

## Detection and translation

The server checks file presence, extension, decoded format, size (5 MB), pixel count (20 million) and still-image status. It corrects orientation, reduces the longest edge to at most 1280 pixels, and re-encodes as JPEG without original metadata. A single Gemini generateContent request asks the model to check for a leaf first and only then describe evidence. The server checks JSON fields and rejects non-leaves. Ambiguous disease identifications are marked uncertain. Confidence is a model assessment, not a calibrated probability.

The original English report remains in SQLite. Each new language requests only the saved text with a separate translation prompt. The browser caches translations until the page is reloaded. Switching back to English is immediate. Interface labels remain in English.

## Configuration, privacy and limitations

- The default model is gemini-3.1-flash-lite. If unavailable, set VISION_MODEL in .env to an accessible [Gemini model](https://ai.google.dev/gemini-api/docs/models) supporting images and structured JSON. Check [pricing and free-tier availability](https://ai.google.dev/gemini-api/docs/pricing) and your project quota before the demo. Keep your key private and never commit .env.
- Internet and a valid key are required for new AI requests. Existing reports remain available offline. If a request fails, check connectivity, key permissions, quota and model availability. Retry later for temporary errors. A translation failure preserves the current report.
- Photos are sent to Google for analysis and report text for translation. Use non-sensitive images. Local history is shared across browsers on the same app. There is no authentication. Keep this development server local. To erase all history, stop Flask and remove the database directory including its images. This permanently deletes all saved reports.
- Visual identification can miss a disease, misidentify a plant or accept an unrelated image. Translations can contain errors. AI assistance cannot replace professional agricultural advice. Confirm important decisions with a qualified local expert.

## Verification and future improvements

Run `python -m unittest -v` to exercise upload checks, routes, storage, translation payloads, non-leaf rejection, uncertainty and API failures without spending quota. Tests use synthetic images and mocked network responses. To verify live inference after setup, submit a known leaf and compare its visible symptoms with the report.

Future improvements include history search, individual report deletion, multilingual interface labels and expert-reviewed guidance.

## Interactive field guide edition

Five compressed WebP illustrations provide depth. Use the arrows to explore the objects or scroll through How it works. The Motion button remembers your preference in this browser. History search filters the saved reports locally. Brief CSS hover transitions respect the reduced-motion preference. No WebGL, video or continuous rendering loop runs on the home screen. The loading spinner only appears during a request. Use Photo tips for framing advice or Remove to clear your selection.

To upgrade an existing copy, stop Flask and replace only the static and templates folders with those from this edition. Your existing .env and database stay in place. Restart Flask and refresh the browser with Ctrl+F5.

## Public demo on Render

Use the complete project, including render.yaml at the repository root. Never upload .env, database files, or personal photos. In the Render dashboard choose New → Blueprint, connect this repository, review the free web service and enter VISION_API_KEY in the secret field. The blueprint generates SECRET_KEY. After deployment, share the service's HTTPS URL. Test /health and a leaf upload in a private browser window. Never expose the local development server.

PUBLIC_APP=1 enables private browser sessions, HTTPS-only cookies and a single-process limit of five AI requests per visitor and twelve total per minute. These limits reset on restart and do not guarantee protection against quota exhaustion. Use a dedicated key with limited quota. Anyone with the public link can consume your project's AI quota. Keep one Gunicorn worker with this configuration.

This demo uses temporary SQLite and image storage. Free instances can sleep and lose records on sleep, restart or redeploy. Clearing cookies also removes access to previous reports. For durable production use, migrate to managed database and object storage with user accounts, retention controls and shared rate limits.
