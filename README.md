# Film Vault API

This API extracts movie references from episodes of The Film Vault podcast. It parses the podcast's RSS feed and identifies movie titles mentioned in episode descriptions.

## Setup

1. Create a virtual environment (recommended):
```bash
python -m venv venv
source venv/bin/activate  # On Windows, use: venv\Scripts\activate
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Run the API:
```bash
python main.py
```

The API will be available at `http://localhost:8000`

## API Endpoints

- `GET /`: Welcome message
- `GET /episodes`: List all episodes with their movie references
- `GET /episodes/{episode_number}`: Get a specific episode by number

## API Documentation

Once the server is running, you can access the interactive API documentation at:
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

## Features

- Extracts movie titles and years from episode descriptions
- Provides context around movie mentions
- CORS enabled for web applications
- Full API documentation with OpenAPI/Swagger 