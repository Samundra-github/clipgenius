from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.entities import TemplateRecord
from app.schemas import TemplateCreateRequest, TemplateOut

router = APIRouter(prefix="/api/templates", tags=["templates"])

BUILTIN_TEMPLATES = [
    {
        "id": "tpl_gaming_split",
        "name": "Streamer Split 40/60",
        "description": "Facecam top (40%) over gameplay bottom (60%) with bold gaming captions.",
        "layout": "facecam_top_gameplay_bottom",
        "aspect_ratio": "9:16",
        "split_preset": "40/60",
        "split_ratio": 0.40,
        "subtitle_preset": "gaming",
        "is_builtin": True,
    },
    {
        "id": "tpl_gameplay_first",
        "name": "Gameplay Focus 65/35",
        "description": "Gameplay on top (65%) with streamer reaction cam below (35%).",
        "layout": "gameplay_top_facecam_bottom",
        "aspect_ratio": "9:16",
        "split_preset": "65/35",
        "split_ratio": 0.65,
        "subtitle_preset": "bold_viral",
        "is_builtin": True,
    },
    {
        "id": "tpl_pip_overlay",
        "name": "HUD Picture-in-Picture",
        "description": "Full vertical gameplay with rounded facecam overlay in corner.",
        "layout": "facecam_overlay_gameplay",
        "aspect_ratio": "9:16",
        "split_preset": "50/50",
        "split_ratio": 0.50,
        "subtitle_preset": "word_by_word",
        "is_builtin": True,
    },
    {
        "id": "tpl_podcast_side",
        "name": "Dual Host Side-by-Side",
        "description": "Left/Right 50/50 split ideal for interviews and podcasts.",
        "layout": "facecam_left_gameplay_right",
        "aspect_ratio": "9:16",
        "split_preset": "50/50",
        "split_ratio": 0.50,
        "subtitle_preset": "podcast",
        "is_builtin": True,
    },
]


def seed_builtin_templates(db: Session) -> None:
    for tpl in BUILTIN_TEMPLATES:
        existing = db.get(TemplateRecord, tpl["id"])
        if not existing:
            db.add(TemplateRecord(**tpl))
    db.commit()


@router.get("", response_model=List[TemplateOut])
def list_templates(db: Session = Depends(get_db)):
    return db.query(TemplateRecord).order_by(TemplateRecord.is_builtin.desc(), TemplateRecord.created_at.desc()).all()


@router.post("", response_model=TemplateOut)
def create_template(req: TemplateCreateRequest, db: Session = Depends(get_db)):
    tpl = TemplateRecord(
        name=req.name.strip(),
        description=req.description,
        layout=req.layout,
        aspect_ratio=req.aspect_ratio,
        split_preset=req.split_preset,
        split_ratio=req.split_ratio,
        composition_json=req.composition_json,
        subtitle_preset=req.subtitle_preset,
        is_builtin=False,
    )
    db.add(tpl)
    db.commit()
    db.refresh(tpl)
    return tpl


@router.delete("/{template_id}")
def delete_template(template_id: str, db: Session = Depends(get_db)):
    tpl = db.get(TemplateRecord, template_id)
    if not tpl:
        raise HTTPException(status_code=404, detail="Template not found")
    if tpl.is_builtin:
        raise HTTPException(status_code=400, detail="Built-in templates cannot be deleted")
    db.delete(tpl)
    db.commit()
    return {"deleted": True}
