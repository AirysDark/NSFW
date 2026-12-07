# Private Image Studio

A modular Flask starter for a private, single-user, reference-image generation website. It includes two image uploads, custom positive/negative prompts, a private gallery, deletion, SQLite metadata, and an engine adapter.

## Critical hosting limitation

PythonAnywhere is CPU-only and is not suitable for practical large diffusion-model inference. A paid plan does not add a GPU. This starter therefore ships with generation **disabled by default**. The optional `diffusers_cpu` adapter is experimental and may be extremely slow or time out; it uses Photo 2 for image-to-image composition and does **not** preserve Photo 1's identity. For reliable two-reference conditioning, integrate a compatible reference/IP-Adapter workflow on hardware that can run it, or choose a GPU host.

## Local smoke test

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export STUDIO_PASSWORD='replace-with-a-long-random-password'
export STUDIO_SECRET_KEY='replace-with-a-long-random-secret'
python app.py
```

Open `http://127.0.0.1:5000`.

## PythonAnywhere deployment

1. Upload/extract this project under `/home/YOURUSERNAME/own_nsfw_studio`.
2. Create a Flask web app in the PythonAnywhere Web tab, or use manual configuration.
3. In a Bash console, create a virtualenv matching the web app's Python version and run `pip install -r /home/YOURUSERNAME/own_nsfw_studio/requirements.txt`.
4. Set `STUDIO_PASSWORD` and `STUDIO_SECRET_KEY` in the web app's WSGI configuration before importing the app. Never commit secrets.
5. Set the project path in the WSGI file and import `app` as `application`, following PythonAnywhere's Flask documentation.
6. Reload the web app.
7. Keep `STUDIO_DATA_DIR` outside the static web directory. Do not map `private_data` as static files.

Example WSGI fragment (replace YOURUSERNAME):
```python
import os, sys
path = '/home/YOURUSERNAME/own_nsfw_studio'
if path not in sys.path:
    sys.path.insert(0, path)
os.environ['STUDIO_PASSWORD'] = 'use-a-unique-long-password'
os.environ['STUDIO_SECRET_KEY'] = 'use-a-long-random-secret'
os.environ['STUDIO_DATA_DIR'] = '/home/YOURUSERNAME/private_image_studio_data'
from app import app as application
```

## Engine module

`engine.py` is the boundary for your chosen local model/workflow. Set `IMAGE_ENGINE=disabled` until you intentionally configure an engine. The optional `diffusers_cpu` path requires separately installing compatible model dependencies and downloading a model you are licensed to use; do not install large ML packages blindly on PythonAnywhere.

## Safety and privacy

- Use only images you own or are authorised to process.
- Do not generate sexual imagery of real people without their explicit consent.
- This starter is single-user password gated, but is not a security audit. Use HTTPS, a unique password and secret key, keep dependencies updated, and back up private data securely.
- The web app is synchronous. A production generator should use a job queue and a separate worker with appropriate resource limits.
