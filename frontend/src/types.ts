export type Direction = 'N' | 'E' | 'S' | 'W';
export type Size = 'small' | 'medium' | 'large';
export type Shape = 'rect' | 'circle' | 'octagon';
export type LLMProvider = 'local' | 'api';
export type EnemyType = 'melee' | 'ranged' | 'mage';
export type EnemyDifficulty = 'normal' | 'elite' | 'boss';

export type DoorState = 'open' | 'closed';
export type DoorMaterial = 'wood' | 'iron' | 'stone' | 'bone' | 'arcane';
export type DoorLock = 'none' | 'locked' | 'magicSealed' | 'puzzleSealed';

export interface Room {
  id: number;
  x: number;
  y: number;
  w: number;
  h: number;
  parentId: number | null;
  entranceDir: Direction | null;
  depth: number;
  shape: Shape;
  accent: boolean
  theme?: string;
}

export interface Prop {
  id: string;
  roomId: number;
  kind: string;
  x: number;
  y: number;
  w: number;
  h: number;
  placement: 'center' | 'wall' | 'corner';
  wall?: Direction | null;
  /** Props sharing a group form one shape and may touch each other. */
  group?: string;
  /** Which drawing of the kind to show. */
  variant?: number;
  cells?: [number, number][];
  cx?: number;
  cy?: number;
  facing?: number;
  flipX?: boolean;
}

export type NarrativeElementType =
  | 'loot'
  | 'enemy'
  | 'trap'
  | 'npc'
  | 'clue'
  | 'ritualObject'
  | 'hazard'
  | 'secret';

export type LootType =
  | 'armor'
  | 'weapon'
  | 'treasure'
  | 'spell'
  | 'hpPotion'
  | 'manaPotion';

export interface LootItem {
  name: string;
  type: LootType;
  value: number;
  description?: string;
}

export interface Door {
  id: string;
  parentId: number;
  childId: number;
  roomId: number;
  otherRoomId: number;
  state: DoorState;
  material: DoorMaterial;
  lock: DoorLock;
  reason: string;
  keyRoomId?: number | null;
  keyName?: string;
  gate?: 'none' | 'hard' | 'soft';
  checksum?: string;  
}

export interface NarrativeContent {
  type: NarrativeElementType | string;
  quantity: number;
  description?: string;

  enemyType?: EnemyType | null;
  difficulty?: EnemyDifficulty | null;
  hp?: number | null;

  loot?: LootItem[];
  placement?: 'room' | 'corridor';
  corridorId?: string | null;
  // set on loot kept in a piece of furniture: that piece and its grid position
  propId?: string | null;
  propKind?: string | null;
  at?: [number, number] | null;
}

export interface GenerateRequest {
  seed?: string;
  size: Size;
  symmetryBreak: number;
  rectPct: number;
  circlePct: number;
  octagonPct: number;
  accentPct: number;
  llmProvider?: LLMProvider;
  closedDoorPct?: number;
}

export interface GenerateResponse {
  seed: string;
  target: number;
  maxDepth: number;
  rooms: Room[];
  corridors: Corridor[];
  entrance: Opening;
  exit: Opening;
  doors: Door[];
  props?: Prop[];
}

export interface Corridor {
  parentId: number;
  childId: number;
  points: [number, number][];
  branchesFromCorridor: boolean;
}

export interface Opening {
  roomId: number;
  direction: Direction;
}

export interface RoomNarrative {
  id: number;
  label: string;
  mapLabel?: string;
  description: string;
  content?: NarrativeContent[];
}

export interface DungeonNarrative {
  title: string;
  premise: string;
  rooms: RoomNarrative[];
}