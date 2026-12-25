import secrets
from typing import Any

from fastapi import APIRouter

from ..generator.rng import make_rng
from ..generator.pipeline import SIZE_TARGETS, generate_dungeon
from ..generator.locks import build_doors
from ..generator.props import describe, furnish
from ..models import Corridor, Door, GenerateRequest, GenerateResponse, Opening, Prop, Room
from ..narrative.context import build_narrative_context
from ..narrative.llm import generate_narrative
from ..narrative.rewards import apply_rewards

router = APIRouter(prefix="/api/dungeon", tags=["dungeon"])


@router.post("/generate", response_model=GenerateResponse, response_model_by_alias=True)
def generate(req: GenerateRequest) -> GenerateResponse:
    seed = req.seed or secrets.token_hex(4)

    lo, hi = SIZE_TARGETS[req.size]
    count_rng = make_rng(seed + "#count")
    target = count_rng.randint(lo, hi)

    rooms, corridors, entrance, exit_opening = generate_dungeon(
        seed, target, req.symmetry_break,
        shape_weights=(req.rect_pct, req.circle_pct, req.octagon_pct),
        accent_pct=req.accent_pct,
    )

    max_depth = max((r.depth for r in rooms), default=0)

    doors = build_doors(rooms, corridors, entrance, exit_opening, seed, req.closed_door_pct)
    themes, props = furnish(rooms, corridors, (entrance, exit_opening), seed)
    return GenerateResponse(
        seed=seed,
        target=target,
        max_depth=max_depth,
        rooms=[
            Room(
                id=r.id, x=r.x, y=r.y, w=r.w, h=r.h,
                parent_id=r.parent_id, entrance_dir=r.entrance_dir, depth=r.depth,
                shape=r.shape, accent=r.accent, theme=themes[r.id],
            )
            for r in rooms
        ],
        corridors=[
            Corridor(
                parent_id=c.parent_id, child_id=c.child_id, points=[list(p) for p in c.points],
                branches_from_corridor=c.branches_from_corridor,
            )
            for c in corridors
        ],
        entrance=Opening(room_id=entrance.room_id, direction=entrance.direction),
        exit=Opening(room_id=exit_opening.room_id, direction=exit_opening.direction),
        doors=[
            Door(
                id=door.id,
                parent_id=door.parent_id,
                child_id=door.child_id,
                room_id=door.room_id,
                other_room_id=door.other_room_id,
                state=door.state,
                material=door.material,
                lock=door.lock,
                reason=door.reason,
                key_room_id=door.key_room_id,
                key_name=door.key_name,
                gate=door.gate,
                checksum=door.checksum,
            )
            for door in doors
        ],
        props=[
            Prop(
                id=p.id, room_id=p.room_id, kind=p.kind, x=p.x, y=p.y, w=p.w, h=p.h,
                placement=p.placement, wall=p.wall, group=p.group, variant=p.variant,
                cells=p.cells, cx=p.cx, cy=p.cy, facing=p.facing, flip_x=p.flip_x,
            )
            for p in props
        ],
    )

@router.post("/narrate")
def narrate(req: GenerateRequest) -> Any:
    '''Generate a dungeon and return a narrative description of it.'''

    seed = req.seed or secrets.token_hex(4)

    lo, hi = SIZE_TARGETS[req.size]
    count_rng = make_rng(seed + "#count")
    target = count_rng.randint(lo, hi)

    rooms, corridors, entrance, exit_opening = generate_dungeon(
        seed,
        target,
        req.symmetry_break,
        shape_weights=(req.rect_pct, req.circle_pct, req.octagon_pct),
        accent_pct=req.accent_pct,
    )
    doors = build_doors(rooms, corridors, entrance, exit_opening, seed, req.closed_door_pct)

    themes, props = furnish(rooms, corridors, (entrance, exit_opening), seed)
    furnishings = {
        room_id: describe(theme, [p for p in props if p.room_id == room_id])
        for room_id, theme in themes.items()
    }

    context = build_narrative_context(rooms, corridors, entrance, exit_opening, doors, furnishings)
    return apply_rewards(generate_narrative(context, req.llm_provider), props, seed)