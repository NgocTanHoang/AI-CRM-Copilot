"""Engineer access to policy files, chunks and retrieval."""
from pathlib import Path
from tempfile import NamedTemporaryFile
from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile
from app.auth import ENGINEERS, require_roles
from app.schemas import Search
from app.services.document_parser import DocumentContentError, EXTENSIONS

router = APIRouter(prefix="/api/knowledge",dependencies=[Depends(require_roles(ENGINEERS))])
MAX_BYTES = 10*1024*1024


def document_path(request, name):
    if not name or "/" in name or "\\" in name or ":" in name:
        raise HTTPException(422,"Tên tài liệu không hợp lệ")
    suffix = Path(name).suffix.lower()
    if suffix == ".doc":
        raise HTTPException(400, "Tệp .doc cũ chưa được hỗ trợ. Hãy lưu hoặc chuyển tài liệu sang .docx rồi tải lại.")
    if suffix not in EXTENSIONS:
        raise HTTPException(422, "Định dạng tệp không được hỗ trợ. Hãy dùng .txt, .md, .pdf hoặc .docx.")
    folder = request.app.state.config.knowledge_path.resolve()
    path = folder / name
    if path.resolve().parent != folder or path.is_symlink():
        raise HTTPException(422,"Đường dẫn tài liệu không hợp lệ")
    return path


@router.get("")
@router.get("/documents")
def documents(request: Request):
    counts = {}
    for chunk in request.app.state.index.chunks():
        name = chunk["source_file"]
        counts[name] = counts.get(name,0)+1
    return [{"filename":name,"chunk_count":count,"status":"indexed"} for name,count in counts.items()]


@router.post("/upload")
def upload(request: Request, file: UploadFile):
    path = document_path(request,file.filename)
    raw = file.file.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:
        raise HTTPException(413,"Tệp vượt quá 10 MB")
    index = request.app.state.index
    with index.lock:
        path.parent.mkdir(parents=True,exist_ok=True)
        if path.exists():
            raise HTTPException(409,"Tên tài liệu đã tồn tại")
        with NamedTemporaryFile(dir=path.parent, suffix=".upload", delete=False) as staged:
            staged_path = Path(staged.name)
        try:
            staged_path.write_bytes(raw)
            count = index.index(path.name,raw)
            staged_path.replace(path)
        except DocumentContentError as exc:
            raise HTTPException(422, str(exc)) from exc
        finally:
            staged_path.unlink(missing_ok=True)
    return {"filename":path.name,"chunk_count":count,"status":"indexed"}


@router.post("/playground")
def search(payload: Search, request: Request):
    state = request.app.state
    return state.index.search(payload.query,payload.top_k or state.settings.load().rag_top_k)


@router.get("/documents/{name}/chunks")
def chunks(name: str, request: Request):
    path = document_path(request,name)
    return request.app.state.index.chunks(path.name)


@router.post("/documents/{name}/reindex")
def reindex(name: str, request: Request):
    path = document_path(request,name)
    index = request.app.state.index
    with index.lock:
        if not path.exists():
            raise HTTPException(404,"Không tìm thấy tài liệu")
        try:
            return {"filename":name,"chunk_count":index.index(name,path.read_bytes())}
        except DocumentContentError as exc:
            raise HTTPException(422, str(exc)) from exc


@router.delete("/documents/{name}",status_code=204)
def delete(name: str, request: Request):
    path = document_path(request,name)
    index = request.app.state.index
    with index.lock:
        if not path.exists() and not index.chunks(name):
            raise HTTPException(404,"Không tìm thấy tài liệu")
        if index.chunks(name):
            index.delete(name)
        path.unlink(missing_ok=True)
