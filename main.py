from pathlib import Path
from typing import List

import chromadb
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from pypdf import PdfReader
from openai import APIError, AuthenticationError, OpenAI, RateLimitError
from agents import Agent, Runner, function_tool

_PROJECT_ROOT = Path(__file__).resolve().parent
# Resolve relative to this file so startup works regardless of cwd; root `.env` wins over `.venv/.env`.
load_dotenv(_PROJECT_ROOT / ".env")
load_dotenv(_PROJECT_ROOT / ".venv" / ".env")

app = FastAPI(title="RTL Verification AI Agent")

client = OpenAI()

chroma_client = chromadb.PersistentClient(path=str(_PROJECT_ROOT / "vector_db"))
collection = chroma_client.get_or_create_collection(
    name="rtl_verification_docs"
)


class ChatRequest(BaseModel):
    message: str


def read_pdf(file_path: str) -> str:
    reader = PdfReader(file_path)
    text = ""

    for page in reader.pages:
        page_text = page.extract_text()
        if page_text:
            text += page_text + "\n"

    return text


def read_text_file(file_path: str) -> str:
    with open(file_path, "r", encoding="utf-8", errors="ignore") as file:
        return file.read()


def chunk_text(text: str, chunk_size: int = 1200, overlap: int = 200) -> List[str]:
    chunks = []
    start = 0

    while start < len(text):
        end = start + chunk_size
        chunks.append(text[start:end])
        start = end - overlap

    return chunks


def get_embedding(text: str):
    response = client.embeddings.create(
        model="text-embedding-3-small",
        input=text
    )
    return response.data[0].embedding


def detect_doc_type(file_path: str) -> str:
    path = file_path.lower()

    if "ip_specs" in path:
        return "ip_spec"
    if "cts_scripts" in path:
        return "cts_script"
    if "sva_libraries" in path:
        return "sva_library"
    if "customer_rtl" in path:
        return "customer_rtl"
    if "errata_docs" in path:
        return "errata_doc"

    return "unknown"


@app.post("/ingest")
def ingest_documents():
    base_path = _PROJECT_ROOT / "data"
    supported_files = list(base_path.rglob("*"))

    total_chunks = 0

    for file_path in supported_files:
        if file_path.is_dir():
            continue

        if file_path.suffix.lower() == ".pdf":
            text = read_pdf(str(file_path))

        elif file_path.suffix.lower() in [
            ".txt", ".md", ".sv", ".v", ".vh", ".sva", ".tcl", ".sh", ".py"
        ]:
            text = read_text_file(str(file_path))

        else:
            continue

        if not text.strip():
            continue

        doc_type = detect_doc_type(str(file_path))
        chunks = chunk_text(text)

        for index, chunk in enumerate(chunks):
            chunk_id = f"{file_path.name}_{index}_{doc_type}"
            try:
                embedding = get_embedding(chunk)
            except RateLimitError as exc:
                raise HTTPException(
                    status_code=429,
                    detail=(
                        "OpenAI embeddings failed: rate limit or insufficient quota. "
                        "Add billing or credits at https://platform.openai.com/account/billing. "
                        f"{exc}"
                    ),
                ) from exc
            except AuthenticationError as exc:
                raise HTTPException(
                    status_code=401,
                    detail=f"OpenAI authentication failed: {exc}",
                ) from exc
            except APIError as exc:
                raise HTTPException(
                    status_code=502,
                    detail=f"OpenAI API error during embedding: {exc}",
                ) from exc

            collection.add(
                ids=[chunk_id],
                embeddings=[embedding],
                documents=[chunk],
                metadatas=[{
                    "file_name": file_path.name,
                    "file_path": str(file_path),
                    "doc_type": doc_type,
                    "chunk_index": index
                }]
            )

            total_chunks += 1

    return {
        "status": "ingestion completed",
        "total_chunks": total_chunks
    }


@function_tool
def search_verification_docs(query: str) -> str:
    """
    Search RTL verification documents including IP specs, CTS scripts,
    SVA libraries, customer RTL, and errata documents.
    """

    query_embedding = get_embedding(query)

    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=8
    )

    response = ""

    for doc, metadata in zip(results["documents"][0], results["metadatas"][0]):
        response += f"""
Source File: {metadata["file_name"]}
Document Type: {metadata["doc_type"]}
Path: {metadata["file_path"]}

Content:
{doc}

---
"""

    return response


verification_agent = Agent(
    name="RTL Verification AI Agent",
    instructions="""
You are an RTL Design Verification AI Agent.

You help verification engineers understand RTL testing.

You can answer questions about:
1. IP specification documents
2. CTS or regression scripts
3. SVA assertion libraries
4. Customer RTL files
5. Errata documents

Rules:
- Always search the verification documents before answering.
- Do not guess.
- Mention the source file used.
- If testing coverage is missing, clearly say it is a gap.
- If errata affects RTL or tests, explain the impact.
- If SVA assertions exist, mention assertion names.
- If CTS or regression scripts are relevant, mention which script to run.
- Keep the answer practical for RTL design verification.
""",
    tools=[search_verification_docs],
)


@app.post("/chat")
async def chat(request: ChatRequest):
    result = await Runner.run(verification_agent, request.message)

    return {
        "response": result.final_output
    }


@app.get("/health")
def health_check():
    return {"status": "RTL Verification AI Agent is running"}


@app.get("/")
def serve_ui():
    return FileResponse(_PROJECT_ROOT / "static" / "index.html")