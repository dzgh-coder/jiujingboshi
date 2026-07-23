"""Public contribution routes: POST /contribute/text, POST /contribute/upload, GET /contribute/my."""

import os
import tempfile
import uuid

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Query
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.session import get_db
from backend.core.security import get_current_user
from backend.models.user import User
from backend.services.contribution_service import ContributionService
from backend.schemas.contribution import ContributionCreate, ContributionStatus

router = APIRouter()


@router.post("/text", status_code=201)
async def contribute_text(
    body: ContributionCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Submit a text-based knowledge contribution."""
    service = ContributionService(db)
    contribution = await service.submit_text(
        user_id=current_user.id,
        title=body.title,
        content=body.content,
        category=body.category,
        references=body.references,
    )
    return {
        "id": contribution.id,
        "title": contribution.title,
        "status": contribution.status.value,
        "message": "贡献已提交，等待审核",
    }


@router.post("/upload", status_code=201)
async def contribute_upload(
    title: str = Form(..., min_length=1, max_length=500),
    category: str = Form(..., max_length=200),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Upload a document as a knowledge contribution.

    The file is saved to a temp location and the content is extracted.
    For supported types (.txt, .md), text content is read directly.
    For PDFs and other formats, content extraction would be handled by
    the ingest pipeline when the contribution is approved.
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="文件名不能为空")

    # Save uploaded file to a temp location
    ext = os.path.splitext(file.filename)[1].lower()
    suffix = ext if ext else ".tmp"
    tmp_path = os.path.join(tempfile.gettempdir(), f"jjb_upload_{uuid.uuid4().hex}{suffix}")

    try:
        content_bytes = await file.read()
        with open(tmp_path, "wb") as f:
            f.write(content_bytes)

        # Extract text for .txt and .md files
        content_text = ""
        if ext in (".txt", ".md"):
            content_text = content_bytes.decode("utf-8", errors="replace")
        elif ext == ".pdf":
            # PDF content will be extracted by ingest pipeline on approval
            content_text = f"[PDF文档: {file.filename}，将在审核通过后自动解析入库]"
        else:
            content_text = content_bytes.decode("utf-8", errors="replace")

        service = ContributionService(db)
        contribution = await service.submit_document(
            user_id=current_user.id,
            title=title,
            content=content_text,
            category=category,
            filename=file.filename,
        )
        return {
            "id": contribution.id,
            "title": contribution.title,
            "status": contribution.status.value,
            "filename": file.filename,
            "message": "文件已上传，等待审核",
        }
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="无法解析文件内容，请上传 UTF-8 编码的文本文件")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"文件上传失败: {str(exc)}")


@router.get("/my")
async def get_my_contributions(
    status: str | None = Query(default=None, pattern="^(pending|approved|rejected)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get current user's contribution history with status and reject reason."""
    service = ContributionService(db)
    result = await service.get_my_contributions(
        user_id=current_user.id,
        page=page,
        page_size=page_size,
        status_filter=status,
    )
    return result
