from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

Direction = Literal["N", "E", "S", "W"]
Size = Literal["small", "medium", "large"]
Shape = Literal["rect", "circle", "octagon"]
LLMProvider = Literal["local", "api"]
DoorState = Literal["open", "closed"]
DoorMaterial = Literal["wood", "iron", "stone", "bone", "arcane"]
DoorLock = Literal["none", "locked", "magicSealed", "puzzleSealed"]
DoorGate = Literal["none", "hard", "soft"]

class Door(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    parent_id: int = Field(alias="parentId")
    child_id: int = Field(alias="childId")
    room_id: int = Field(alias="roomId")
    other_room_id: int = Field(alias="otherRoomId")
    state: DoorState = "open"
    material: DoorMaterial = "wood"
    lock: DoorLock = "none"
    reason: str = ""
    key_room_id: Optional[int] = Field(None, alias="keyRoomId")
    key_name: str = Field("", alias="keyName")
    gate: DoorGate = "none"
    checksum: str = ""    

class Room(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: int
    x: int
    y: int
    w: int
    h: int
    parent_id: Optional[int] = Field(None, alias="parentId")
    entrance_dir: Optional[Direction] = Field(None, alias="entranceDir")
    depth: int
    shape: Shape = "rect"
    accent: bool = False
    theme: str = ""

class Prop(BaseModel):
    """A blocking piece of furniture.

    `cells` block movement and x/y/w/h is their bounding box. The drawing is
    centred on cx/cy with its back pointing along `facing` (degrees in grid
    axes: 0 east, 90 south) and may stand between cells, e.g. on a curved wall.
    """

    model_config = ConfigDict(populate_by_name=True)

    id: str
    room_id: int = Field(alias="roomId")
    kind: str
    x: int
    y: int
    w: int = 1
    h: int = 1
    cells: list[tuple[int, int]] = Field(default_factory=list)
    cx: float = 0
    cy: float = 0
    facing: float = 0
    flip_x: bool = Field(False, alias="flipX")
    placement: Literal["center", "wall", "corner"] = "center"
    wall: Optional[Direction] = None
    # props sharing a group form one shape and may touch each other
    group: str = ""
    # which drawing of the kind to show
    variant: int = 0

class Opening(BaseModel):
    """A wall opening to the outside world -- the dungeon's entrance or exit."""

    model_config = ConfigDict(populate_by_name=True)

    room_id: int = Field(alias="roomId")
    direction: Direction

class Corridor(BaseModel):
    """Centerline waypoints of a corridor, from the parent room's wall to the child room's wall."""

    model_config = ConfigDict(populate_by_name=True)

    parent_id: int = Field(alias="parentId")
    child_id: int = Field(alias="childId")
    points: list[list[float]]
    branches_from_corridor: bool = Field(False, alias="branchesFromCorridor")

class GenerateRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    seed: Optional[str] = None
    size: Size = "medium"
    symmetry_break: int = Field(30, ge=0, le=80, alias="symmetryBreak")
    rect_pct: int = Field(60, ge=0, le=100, alias="rectPct")
    circle_pct: int = Field(20, ge=0, le=100, alias="circlePct")
    octagon_pct: int = Field(20, ge=0, le=100, alias="octagonPct")
    accent_pct: int = Field(15, ge=0, le=100, alias="accentPct")
    llm_provider: LLMProvider = Field("local", alias="llmProvider")
    closed_door_pct: int = Field(45, ge=0, le=100, alias="closedDoorPct")


class GenerateResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    seed: str
    target: int
    max_depth: int = Field(alias="maxDepth")
    rooms: list[Room]
    corridors: list[Corridor]
    entrance: Opening
    exit: Opening
    doors: list[Door] = Field(default_factory=list)
    props: list[Prop] = Field(default_factory=list)

