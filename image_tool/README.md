# Image Grid + RAG-style Semantic Search

A lightweight Streamlit app to:

- Display images from a folder in a responsive grid
- Optionally run CLIP-based semantic search (retrieval) over the images

## Features

- Folder scanner with optional recursive search
- Grid with configurable columns, captions, and max images
- Uploader to add images into the selected folder
- Optional RAG-style retrieval using CLIP (via sentence-transformers)

## Quickstart

1. Create and activate a virtual environment (optional but recommended):

```bash
python -m venv .venv
source .venv/bin/activate
```

2. Install base dependencies (grid only):

```bash
pip install -r requirements.txt
```

3. (Optional) Enable semantic search by installing ML extras:

```bash
pip install -r requirements-ml.txt
```

4. Run the app:

```bash
streamlit run app.py
```

5. Open the URL shown in the terminal (typically http://localhost:8501).

## Usage

- In the sidebar, set the `Images folder` path (default is `/workspace/images`).
- Upload images or point to an existing folder.
- Configure the grid (`Columns`, `Max images`, `Caption`).
- Expand the RAG section to run semantic search. Enter a text query and click `Search`.

## Notes

- CLIP search requires `sentence-transformers` (which depends on `torch`). If you don't need search, the grid works with only `streamlit` and `Pillow`.
- If you have many images, first-run embedding can take time. Subsequent runs are cached until files change.