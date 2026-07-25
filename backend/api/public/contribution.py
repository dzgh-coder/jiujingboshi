# ============================================================================
# 路由: api/public/contribution.py — 用户知识贡献接口
# ============================================================================
# 【功能】提供用户提交知识和查看贡献历史的功能。
#
# 【审批流程概览】
#   用户提交 (pending) → LLM 自动初筛 (auto_score) → 管理员人工审核 (approve/reject)
#   → approved → 进入 ES 知识库，可被检索
#
# 【原理】为什么需要两阶段审核?
#   - LLM 初筛: 快速过滤明显低质/广告/敏感内容，节省人工
#   - 人工终审: 专业性判断 (LLM 对酒类知识可能有幻觉)
#   - "半自动审核"模式保证了质量又缓解了审核人力瓶颈
#
# 【接口】
#   POST /api/contribute/text   — 提交文本贡献
#   POST /api/contribute/upload — 上传文件贡献 (txt/md/pdf)
#   GET  /api/contribute/my     — 查看我的贡献列表
# ============================================================================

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
    """提交文本形式的知识贡献

    【流程】
      1. Pydantic 校验 (title, content, category)
      2. 创建 Contribution 记录 (status=pending, source_type=user_submit_text)
      3. 返回 ID + 状态给用户
    """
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
    """上传文件作为知识贡献

    【原理】FastAPI 的 UploadFile:
      - 自动处理 multipart/form-data 上传
      - 文件内容通过 file.read() 读取 (存储在内存中，大文件需配置)
      - 保存到临时目录 → 提取文本 → 创建 Contribution

    【支持格式】
      - .txt / .md: 直接读取文本内容
      - .pdf: 保存临时文件，审核通过后由 ingest pipeline 解析
      - 其他: 尝试 UTF-8 解码
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="文件名不能为空")

    # 根据扩展名推断文件类型
    ext = os.path.splitext(file.filename)[1].lower()
    suffix = ext if ext else ".tmp"
    tmp_path = os.path.join(tempfile.gettempdir(), f"jjb_upload_{uuid.uuid4().hex}{suffix}")

    try:
        content_bytes = await file.read()
        with open(tmp_path, "wb") as f:
            f.write(content_bytes)

        # 提取文本内容 (简单文件直接读，PDF 留待审核后处理)
        content_text = ""
        if ext in (".txt", ".md"):
            content_text = content_bytes.decode("utf-8", errors="replace")
        elif ext == ".pdf":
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
    """查看当前用户的贡献列表 (含审核状态和驳回原因)

    【用途】用户可以看到自己提交的每一条贡献的审核进度:
      - pending: 灰色状态，等待审核
      - approved: 绿色状态，已入库
      - rejected: 红色状态，显示驳回原因
    """
    service = ContributionService(db)
    result = await service.get_my_contributions(
        user_id=current_user.id,
        page=page,
        page_size=page_size,
        status_filter=status,
    )
    return result
