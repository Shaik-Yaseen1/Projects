import os
import io
import glob
import hashlib
from pathlib import Path
from typing import List, Tuple

import streamlit as st
from PIL import Image

try:
    import numpy as np  # Optional but used if semantic search is enabled
except Exception:  # pragma: no cover
    np = None

# Try to import sentence-transformers lazily; app still works without it
_SENTENCE_TRANSFORMERS_AVAILABLE = True
try:
    from sentence_transformers import SentenceTransformer
except Exception:
    _SENTENCE_TRANSFORMERS_AVAILABLE = False


# -----------------------------
# Utility functions
# -----------------------------

def list_image_files(
    directory: str,
    recursive: bool = True,
    valid_extensions: Tuple[str, ...] = (".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"),
) -> List[str]:
    base = Path(directory)
    if not base.exists() or not base.is_dir():
        return []
    pattern = "**/*" if recursive else "*"
    files = [
        str(p)
        for p in base.glob(pattern)
        if p.is_file() and p.suffix.lower() in valid_extensions
    ]
    files.sort()
    return files


def open_image_safe(path: str) -> Image.Image:
    with Image.open(path) as img:
        return img.convert("RGB")


def compute_list_digest(paths_with_mtimes: List[Tuple[str, float]]) -> str:
    hasher = hashlib.sha256()
    for p, m in paths_with_mtimes:
        hasher.update(p.encode("utf-8"))
        hasher.update(str(m).encode("utf-8"))
    return hasher.hexdigest()


# -----------------------------
# Caching model and embeddings
# -----------------------------

if _SENTENCE_TRANSFORMERS_AVAILABLE:

    @st.cache_resource(show_spinner=False)
    def load_clip_model() -> "SentenceTransformer":
        return SentenceTransformer("clip-ViT-B-32")

    @st.cache_data(show_spinner=False)
    def compute_image_embeddings(
        paths_with_mtimes: List[Tuple[str, float]]
    ) -> Tuple[np.ndarray, List[str]]:
        model = load_clip_model()
        image_paths = [p for p, _ in paths_with_mtimes]
        images: List[Image.Image] = [open_image_safe(p) for p in image_paths]
        embeddings = model.encode(
            images,
            batch_size=16,
            convert_to_numpy=True,
            show_progress_bar=False,
            normalize_embeddings=True,
        )
        return embeddings, image_paths


# -----------------------------
# UI helpers
# -----------------------------

def display_image_grid(
    image_paths: List[str],
    num_columns: int,
    max_images: int,
    caption_mode: str = "filename",
    image_width: int = 256,
) -> None:
    if not image_paths:
        st.info("No images found in the selected folder.")
        return

    paths = image_paths[: max_images or len(image_paths)]

    columns = st.columns(num_columns, gap="small")
    for index, path in enumerate(paths):
        col = columns[index % num_columns]
        with col:
            try:
                img = open_image_safe(path)
                st.image(img, width=image_width, use_column_width=False)
                if caption_mode == "filename":
                    st.caption(Path(path).name)
                elif caption_mode == "relative path":
                    st.caption(str(Path(path)))
            except Exception as ex:
                st.warning(f"Failed to load image: {path} ({ex})")


def show_semantic_search(
    image_paths: List[str],
    similarity_top_k: int,
) -> None:
    if not _SENTENCE_TRANSFORMERS_AVAILABLE or np is None:
        st.warning(
            "Semantic search requires optional dependencies. Install ML extras:\n"
            "pip install -r requirements-ml.txt"
        )
        return

    if not image_paths:
        st.info("Add images to enable semantic search.")
        return

    query_text = st.text_input(
        "Text query (CLIP semantic search)",
        placeholder="e.g., cats playing, red car, sunset beach",
    )
    trigger = st.button("Search", type="primary")

    if not query_text or not trigger:
        return

    # Prepare cache key using path and mtime so embeddings refresh on file changes
    paths_with_mtimes = [(p, os.path.getmtime(p)) for p in image_paths]

    with st.spinner("Encoding images and running search..."):
        img_embeddings, indexed_paths = compute_image_embeddings(paths_with_mtimes)
        model = load_clip_model()
        query_embedding = model.encode(
            [query_text],
            convert_to_numpy=True,
            show_progress_bar=False,
            normalize_embeddings=True,
        )[0]

        # Cosine similarity becomes simple dot product thanks to normalization
        scores = img_embeddings @ query_embedding
        top_k = min(similarity_top_k, len(indexed_paths))
        top_indices = np.argsort(-scores)[:top_k]
        top_paths = [indexed_paths[i] for i in top_indices]
        top_scores = scores[top_indices]

    # RAG-style: show retrieval results with simple Red/Amber/Green scoring bands
    def rag_color(score: float) -> str:
        if score >= 0.30:
            return "green"
        if score >= 0.20:
            return "orange"
        return "red"

    st.subheader("Results")
    columns = st.columns(3, gap="small")
    for rank, (p, s) in enumerate(zip(top_paths, top_scores), start=1):
        col = columns[(rank - 1) % 3]
        with col:
            try:
                img = open_image_safe(p)
                st.image(img, use_column_width=True)
                color = rag_color(float(s))
                st.markdown(
                    f"<div style='display:flex;justify-content:space-between;align-items:center'>"
                    f"<span>#{rank} — {Path(p).name}</span>"
                    f"<span style='padding:2px 6px;border-radius:6px;background:{color};color:white'>"
                    f"{s:.3f}</span></div>",
                    unsafe_allow_html=True,
                )
            except Exception as ex:
                st.warning(f"Failed to load result image: {p} ({ex})")


# -----------------------------
# App
# -----------------------------

def main() -> None:
    st.set_page_config(page_title="Image Grid + RAG Search", layout="wide")
    st.title("Image Grid + RAG-style Semantic Search")
    st.write(
        "Load images from a folder, view them in a grid, and optionally run a CLIP-based "
        "semantic search (retrieval)."
    )

    with st.sidebar:
        st.header("Source")
        default_dir = "/workspace/images"
        images_dir = st.text_input("Images folder", value=default_dir)
        recursive = st.checkbox("Scan subfolders", value=True)

        st.divider()
        st.header("Grid settings")
        num_columns = st.slider("Columns", min_value=2, max_value=8, value=4)
        max_images = st.number_input(
            "Max images to display", min_value=0, value=48, step=12,
            help="0 means no limit"
        )
        caption_mode = st.selectbox(
            "Caption",
            options=["filename", "relative path", "none"],
            index=0,
        )
        if caption_mode == "none":
            caption_mode = ""  # normalize

        st.divider()
        st.header("Upload")
        uploaded_files = st.file_uploader(
            "Upload images to the folder",
            type=["jpg", "jpeg", "png", "gif", "bmp", "webp"],
            accept_multiple_files=True,
        )
        if uploaded_files and images_dir:
            Path(images_dir).mkdir(parents=True, exist_ok=True)
            saved_count = 0
            for uf in uploaded_files:
                try:
                    data = uf.read()
                    out_path = Path(images_dir) / uf.name
                    with open(out_path, "wb") as f:
                        f.write(data)
                    saved_count += 1
                except Exception as ex:
                    st.warning(f"Failed to save {uf.name}: {ex}")
            if saved_count:
                st.success(f"Saved {saved_count} file(s) to {images_dir}")

    image_paths = list_image_files(images_dir, recursive=recursive)

    st.subheader("Grid")
    if not image_paths:
        st.info(
            "No images found. Use the uploader in the sidebar or point to a folder that contains images."
        )
    else:
        display_image_grid(
            image_paths=image_paths,
            num_columns=num_columns,
            max_images=max_images,
            caption_mode=caption_mode or "filename",
            image_width=256,
        )

    with st.expander("RAG model: CLIP semantic search (optional)"):
        st.caption(
            "Retrieval step of RAG using CLIP embeddings. Install ML extras to enable."
        )
        top_k = st.slider("Top K", min_value=1, max_value=30, value=9)
        show_semantic_search(image_paths=image_paths, similarity_top_k=top_k)


if __name__ == "__main__":
    main()