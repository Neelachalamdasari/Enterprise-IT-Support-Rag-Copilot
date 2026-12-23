import time
from pathlib import Path
from app.core.config import get_settings
from app.services.ingestion import SUPPORTED, load_file, chunk_documents
from app.rag.vectorstore import add_documents

settings = get_settings()
folder = Path(settings.sample_kb_dir)
files = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED]

t0 = time.perf_counter()
all_docs = []
for path in files:
    all_docs.extend(load_file(path))
chunks = chunk_documents(all_docs)
ids = add_documents(chunks)
elapsed = time.perf_counter() - t0

print(f"Indexed {len(files)} files -> {len(chunks)} chunks -> {len(ids)} vectors in {elapsed:.2f}s ({len(chunks)/elapsed:.1f} chunks/sec)")