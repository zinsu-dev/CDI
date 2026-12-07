# Crop Disease Identifier Backend

FastAPI backend for user authentication and two-stage crop disease analysis using NVIDIA NIM's OpenAI-compatible chat completions API.

## Configuration

Copy `.env.example` to `.env` and set at least:

- `DATABASE_URL` for PostgreSQL (the legacy lowercase `database_url` is also accepted)
- `SECRET` to a strong JWT signing secret
- `NVIDIA_API_KEY` from NVIDIA API Catalog

The model defaults are NVIDIA's Nemotron 3.5 Super VL model (`nvidia/nemotron-3.5-super-vl-120b-a12b`) followed by Nemotron 3.5 Lightning (`nvidia/nemotron-3.5-lightning-30b-a3b`). Override `NVIDIA_API_URL`, `NVIDIA_IMAGE_MODEL`, or `NVIDIA_ANALYSIS_MODEL` if using different NVIDIA NIM deployments.

## Run locally

Install dependencies and start the ASGI application:

```bash
pip install -r requirements.txt
uvicorn main:app --reload
```

Run the backend tests with:

```bash
pip install -r test-requirements.txt
python -m unittest discover -s tests -v
```

## API

- `POST /auth/signup`, `POST /auth/login`, `GET /auth/user`, `POST /auth/logout`
- `POST /detection/upload` with a JPEG, PNG, or WebP image as multipart field `image`
- `POST /chat` with JSON text or multipart `image`, `message`, and `session_id`
- `GET /history` and `GET /history/{session_id}` for the authenticated user's chats

Image analysis first asks the vision model to assess the image and identify likely crop/disease details. Non-plant or unusable images are rejected; acceptable assessments are passed to the text model for the diagnosis and recommendations. Uploads are limited to 10 MB.

Chat sessions and messages are stored per user. Each reply receives the stored
session summary and the eight most recent messages; the model determines whether
the new message is a follow-up or a new topic, answers accordingly, and returns
the next compact summary. For image turns, the user's written question is used
to guide both image inspection and the final reply. Original image files are
not retained; structured diagnoses and an image-attached marker are saved with
the conversation.

## Structure

- `app/auth/`: authentication routes, password handling, and JWT support
- `app/detection/`: image validation and detection orchestration
- `app/integrations/`: NVIDIA model API client
- `app/application.py`: FastAPI application setup and router composition
- `database.py`: SQLAlchemy engine and session configuration