# Crop Disease Identifier Backend

FastAPI backend for user authentication and two-stage crop disease analysis using NVIDIA NIM's OpenAI-compatible chat completions API.

## Configuration

Copy `.env.example` to `.env` and set at least:

- `DATABASE_URL` for PostgreSQL (the legacy lowercase `database_url` is also accepted)
- `SECRET` to a strong JWT signing secret
- `NVIDIA_API_KEY` from NVIDIA API Catalog

The model defaults are NVIDIA's Nemotron Nano V2 VL vision model (`nvidia/nemotron-nano-12b-v2-vl`) followed by its Nemotron 70B text model (`nvidia/llama-3.1-nemotron-70b-instruct`). Override `NVIDIA_API_URL`, `NVIDIA_IMAGE_MODEL`, or `NVIDIA_ANALYSIS_MODEL` if using different NVIDIA NIM deployments.

## Run locally

Install dependencies and start the ASGI application:

```bash
pip install -r requirements.txt
uvicorn main:app --reload
```

## API

- `POST /auth/signup`, `POST /auth/login`, `GET /auth/user`, `POST /auth/logout`
- `POST /detection/upload` with a JPEG, PNG, or WebP image as multipart field `image`

Image analysis first asks the vision model to assess the image and identify likely crop/disease details. Non-plant or unusable images are rejected; acceptable assessments are passed to the text model for the diagnosis and recommendations. Uploads are limited to 10 MB.

## Structure

- `app/auth/`: authentication routes, password handling, and JWT support
- `app/detection/`: image validation and detection orchestration
- `app/integrations/`: NVIDIA model API client
- `app/application.py`: FastAPI application setup and router composition
- `database.py`: SQLAlchemy engine and session configuration