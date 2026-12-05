// motion.py 가 대본을 검사하고 타이밍을 붙여 이 모양으로 넘긴다. 정본은 motion.py 의 KINDS 다.

export type Edge = {from: string; to: string; label?: string};

export type Visual =
  | {kind: 'title'; text: string}
  | {kind: 'flow'; nodes: string[]; edges: Edge[]}
  | {kind: 'remove'; nodes: string[]; edges: Edge[]; remove: string; before: string; after: string}
  | {kind: 'split'; unit?: string; digits?: number; total: string; parts: {label: string; value: number}[]}
  | {kind: 'bars'; unit?: string; digits?: number; items: {label: string; value: number}[]}
  | {kind: 'steps'; items: {label: string; value?: string}[]}
  | {kind: 'compare'; columns: string[]; rows: {criterion: string; cells: string[]}[]; pick?: number}
  | {kind: 'points'; items: {title: string; detail: string}[]}
  | {kind: 'sources'; items: {id: number; label: string; url: string}[]};

export type Caption = {text: string; who: 'host' | 'guest'; from: number; dur: number};

export type Scene = {
  index: number;
  heading: string;
  from: number;
  dur: number;
  captions: Caption[];
  beats: number[];
  visual: Visual;
};

export type Props = {
  title: string;
  definition: string;
  fps: number;
  total: number;
  speakers: Record<'host' | 'guest', string>;
  audio: string | null;
  scenes: Scene[];
};
