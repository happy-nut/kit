import React from 'react';
import {interpolate, spring, useVideoConfig} from 'remotion';
import type {Edge, Visual as V} from './types';

// 색은 영상 전체에서 같은 뜻이다. accent 는 지금 말하는 것, warn 은 빠지거나 바뀐 것, good 은 결과다.
export const C = {
  bg: '#0d1117',
  grid: 'rgba(255,255,255,0.05)',
  band: 'rgba(8,10,14,0.92)',
  text: '#f2f4f7',
  muted: '#8a93a6',
  line: '#3a4252',
  box: '#161b24',
  accent: '#7c9cff',
  warn: '#ffb066',
  good: '#5ee6a8',
  fills: ['#7c9cff', '#5ee6a8', '#ffb066', '#d98cff', '#6fd3ff'],
};

const W = 1680;
const H = 600;
const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;

type Ctx = {f: number; starts: number[]; fps: number};

// k 번째 자막이 시작된 뒤 지난 프레임. 아직이면 음수다.
const since = (c: Ctx, k: number) => c.f - c.starts[Math.min(k, c.starts.length - 1)];
// 모든 움직임의 길이에 곱한다. 작을수록 빠르다
const SPEED = 0.5;
const pop = (c: Ctx, k: number) => spring({frame: since(c, k) / SPEED, fps: c.fps, config: {damping: 16, stiffness: 160}});
const ease = (c: Ctx, k: number, len = 20) => interpolate(since(c, k), [0, len * SPEED], [0, 1], clamp);
const current = (c: Ctx, k: number) => since(c, k) >= 0 && (k + 1 >= c.starts.length || since(c, k + 1) < 0);

const count = (value: number, p: number, fixed?: number) => {
  const digits = fixed ?? (Number.isInteger(value) ? 0 : String(value).split('.')[1].length);
  return (value * p).toLocaleString('ko-KR', {minimumFractionDigits: digits, maximumFractionDigits: digits});
};

const Title = ({c, heading, text}: {c: Ctx; heading: string; text: string}) => {
  const t = pop(c, 0);
  const typed = Math.floor(interpolate(c.f, [16 * SPEED, (16 + text.length * 1.2) * SPEED], [0, text.length], clamp));
  return (
    <div style={{height: '100%', display: 'flex', flexDirection: 'column', justifyContent: 'center', alignItems: 'center', textAlign: 'center'}}>
      <div style={{fontSize: 120, fontWeight: 900, color: C.text, transform: `scale(${0.85 + 0.15 * t})`, opacity: t}}>{heading}</div>
      <div style={{height: 8, width: 520 * ease(c, 0, 30), background: C.accent, borderRadius: 4, margin: '36px 0'}} />
      <div style={{fontSize: 46, color: C.text, maxWidth: 1500, lineHeight: 1.5, wordBreak: 'keep-all', minHeight: 140}}>
        {text.slice(0, typed)}
        <span style={{opacity: typed < text.length ? 1 : 0, color: C.accent}}>▍</span>
      </div>
    </div>
  );
};

// 노드를 한 줄에 놓는다. 이웃한 앞으로 가는 선은 곧게, 나머지는 위로 휜다.
const place = (nodes: string[], y: number) => {
  const m = 170;
  return Object.fromEntries(nodes.map((n, i) => [n, {x: nodes.length === 1 ? W / 2 : m + (i * (W - 2 * m)) / (nodes.length - 1), y}]));
};
const NW = 280;
const NH = 120;

type Pt = {x: number; y: number};
// 선은 곧은 선이나 2차 베지어다. 점의 위치를 식으로 구해 프레임마다 같은 값이 나오게 한다.
const edgePath = (a: Pt, b: Pt, adjacent: boolean) => {
  if (adjacent && b.x > a.x) {
    const p0 = {x: a.x + NW / 2, y: a.y};
    const p2 = {x: b.x - NW / 2, y: b.y};
    return {d: `M ${p0.x} ${p0.y} L ${p2.x} ${p2.y}`, mx: (a.x + b.x) / 2, my: a.y - NH / 2 - 22, at: (t: number) => ({x: p0.x + (p2.x - p0.x) * t, y: p0.y + (p2.y - p0.y) * t})};
  }
  const lift = 150 + Math.abs(b.x - a.x) * 0.06;
  const p0 = {x: a.x, y: a.y - NH / 2};
  const p1 = {x: (a.x + b.x) / 2, y: a.y - NH / 2 - lift};
  const p2 = {x: b.x, y: b.y - NH / 2};
  const at = (t: number) => ({
    x: (1 - t) ** 2 * p0.x + 2 * (1 - t) * t * p1.x + t ** 2 * p2.x,
    y: (1 - t) ** 2 * p0.y + 2 * (1 - t) * t * p1.y + t ** 2 * p2.y,
  });
  return {d: `M ${p0.x} ${p0.y} Q ${p1.x} ${p1.y} ${p2.x} ${p2.y}`, mx: p1.x, my: a.y - NH / 2 - lift / 2 - 18, at};
};

const Graph = ({c, nodes, edges, y, revealAll, dim, struck, h = H}: {
  c: Ctx; nodes: string[]; edges: Edge[]; y: number; revealAll: boolean; dim?: Set<number>; struck?: string; h?: number;
}) => {
  const pos = place(nodes, y);
  const firstUse = (n: string) => {
    const i = edges.findIndex((e) => e.from === n || e.to === n);
    return i < 0 ? 0 : i;
  };
  const strike = struck ? ease(c, 1, 18) : 0;
  return (
    <svg viewBox={`0 0 ${W} ${h}`} style={{width: '100%', height: '100%', overflow: 'visible'}}>
      <defs>
        {[C.accent, C.line, C.warn].map((col, i) => (
          <marker key={i} id={`h${i}`} viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M0,0 L10,5 L0,10 z" fill={col} />
          </marker>
        ))}
      </defs>
      {edges.map((e, k) => {
        const a = pos[e.from];
        const b = pos[e.to];
        const adjacent = Math.abs(nodes.indexOf(e.from) - nodes.indexOf(e.to)) === 1;
        const {d, mx, my, at} = edgePath(a, b, adjacent);
        const p = revealAll ? ease(c, 0, 24) : ease(c, k, 24);
        const isDim = dim?.has(k) && strike > 0;
        const live = !revealAll && current(c, k);
        const col = isDim ? C.warn : live ? C.accent : revealAll ? C.accent : C.line;
        const travel = (Math.max(0, since(c, revealAll ? 0 : k) - 24 * SPEED) % (60 * SPEED)) / (60 * SPEED);
        return (
          <g key={k}>
            <path d={d} fill="none" stroke={col} strokeWidth={6} pathLength={1} strokeDasharray={isDim ? '0.02 0.02' : `${p} 1`} markerEnd={p > 0.98 ? `url(#h${isDim ? 2 : col === C.line ? 1 : 0})` : undefined} opacity={isDim ? 0.7 : 1} />
            {p >= 1 && !isDim && (live || revealAll) && travel >= 0 && <circle cx={at(travel).x} cy={at(travel).y} r={12} fill={C.text} />}
            {e.label && (
              <text x={mx} y={my} textAnchor="middle" fill={isDim ? C.warn : C.text} fontSize={34} fontWeight={700} opacity={p} style={{paintOrder: 'stroke', stroke: C.bg, strokeWidth: 10}}>
                {e.label}
              </text>
            )}
          </g>
        );
      })}
      {nodes.map((n) => {
        const s = revealAll ? pop(c, 0) : pop(c, firstUse(n));
        const p = pos[n];
        const gone = n === struck ? strike : 0;
        return (
          <g key={n} transform={`translate(${p.x} ${p.y}) scale(${Math.max(0, s) * (1 - 0.12 * gone)})`} opacity={1 - 0.6 * gone}>
            <rect x={-NW / 2} y={-NH / 2} width={NW} height={NH} rx={22} fill={C.box} stroke={gone ? C.warn : C.accent} strokeWidth={4} />
            <text textAnchor="middle" dominantBaseline="central" fill={C.text} fontSize={40} fontWeight={700}>{n}</text>
            {gone > 0 && (
              <g stroke={C.warn} strokeWidth={10} strokeLinecap="round" opacity={gone}>
                <line x1={-NW / 2 - 10} y1={-NH / 2 - 10} x2={-NW / 2 - 10 + (NW + 20) * gone} y2={-NH / 2 - 10 + (NH + 20) * gone} />
              </g>
            )}
          </g>
        );
      })}
    </svg>
  );
};

const downstream = (edges: Edge[], removed: string) => {
  const hit = new Set<number>();
  const reach = new Set([removed]);
  let grew = true;
  while (grew) {
    grew = false;
    edges.forEach((e, i) => {
      if (reach.has(e.from) && !hit.has(i)) {
        hit.add(i);
        reach.add(e.to);
        grew = true;
      }
    });
  }
  edges.forEach((e, i) => e.to === removed && hit.add(i));
  return hit;
};

const Remove = ({c, v}: {c: Ctx; v: Extract<V, {kind: 'remove'}>}) => {
  const after = ease(c, 2, 16);
  return (
    <div style={{position: 'relative', height: '100%'}}>
      <div style={{position: 'absolute', inset: '0 0 170px 0'}}>
        <Graph c={c} nodes={v.nodes} edges={v.edges} y={250} h={430} revealAll dim={downstream(v.edges, v.remove)} struck={v.remove} />
      </div>
      <div style={{position: 'absolute', left: 0, right: 0, bottom: 0, height: 150, display: 'flex', justifyContent: 'center'}}>
        <div style={{position: 'relative', width: 1300, borderRadius: 24, border: `4px solid ${after > 0.5 ? C.warn : C.good}`, background: C.box, display: 'flex', alignItems: 'center', justifyContent: 'center', opacity: pop(c, 0)}}>
          <div style={{position: 'absolute', fontSize: 44, fontWeight: 700, color: C.good, opacity: 1 - after}}>{v.before}</div>
          <div style={{position: 'absolute', fontSize: 44, fontWeight: 700, color: C.warn, opacity: after, transform: `translateY(${(1 - after) * 20}px)`}}>{v.after}</div>
        </div>
      </div>
    </div>
  );
};

const Split = ({c, v}: {c: Ctx; v: Extract<V, {kind: 'split'}>}) => {
  const sum = v.parts.reduce((a, p) => a + p.value, 0);
  let x = 0;
  return (
    <div style={{height: '100%', display: 'flex', flexDirection: 'column', justifyContent: 'center'}}>
      <div style={{color: C.muted, fontSize: 36, marginBottom: 24}}>{v.total}{v.unit ? ` (단위: ${v.unit})` : ''}</div>
      <div style={{position: 'relative', height: 150, borderRadius: 20, background: C.box, overflow: 'hidden'}}>
        {v.parts.map((p, k) => {
          const w = (p.value / sum) * W;
          const left = x;
          x += w;
          const g = ease(c, k, 22);
          return <div key={k} style={{position: 'absolute', left, top: 0, bottom: 0, width: w * g, background: C.fills[k % C.fills.length], opacity: current(c, k) ? 1 : 0.75}} />;
        })}
      </div>
      <div style={{position: 'relative', height: 170, marginTop: 20}}>
        {(() => {
          let acc = 0;
          return v.parts.map((p, k) => {
            const w = (p.value / sum) * W;
            const left = acc;
            acc += w;
            const g = ease(c, k, 22);
            return (
              <div key={k} style={{position: 'absolute', left, width: Math.max(w, 220), opacity: g, transform: `translateY(${(1 - g) * 16}px)`}}>
                <div style={{fontSize: 64, fontWeight: 900, color: C.fills[k % C.fills.length]}}>{count(p.value, g, v.digits)}</div>
                <div style={{fontSize: 34, color: C.text}}>{p.label}</div>
              </div>
            );
          });
        })()}
      </div>
    </div>
  );
};

const Bars = ({c, v}: {c: Ctx; v: Extract<V, {kind: 'bars'}>}) => {
  const max = Math.max(...v.items.map((i) => i.value));
  const bw = Math.min(260, (W - 80) / v.items.length - 60);
  return (
    <div style={{height: '100%', display: 'flex', alignItems: 'flex-end', justifyContent: 'center', gap: 80, paddingBottom: 70, position: 'relative'}}>
      {v.unit && <div style={{position: 'absolute', top: 0, left: 0, color: C.muted, fontSize: 32}}>단위: {v.unit}</div>}
      {v.items.map((it, k) => {
        const g = ease(c, k, 26);
        const h = (it.value / max) * 380 * g;
        const live = current(c, k);
        return (
          <div key={k} style={{width: bw, display: 'flex', flexDirection: 'column', alignItems: 'center', position: 'relative'}}>
            <div style={{fontSize: 56, fontWeight: 900, color: live ? C.accent : C.text, opacity: g, marginBottom: 12}}>{count(it.value, g, v.digits)}</div>
            <div style={{width: '100%', height: h, borderRadius: '16px 16px 0 0', background: live ? C.accent : C.line}} />
            <div style={{position: 'absolute', bottom: -60, fontSize: 34, color: C.text, whiteSpace: 'nowrap', opacity: Math.min(1, g * 2)}}>{it.label}</div>
          </div>
        );
      })}
    </div>
  );
};

const Steps = ({c, v}: {c: Ctx; v: Extract<V, {kind: 'steps'}>}) => {
  const n = v.items.length;
  const gap = 56;
  const cw = (W - gap * (n - 1)) / n;
  return (
    <div style={{height: '100%', display: 'flex', alignItems: 'center', gap}}>
      <div style={{display: 'flex', alignItems: 'stretch', gap, width: '100%'}}>
      {v.items.map((it, k) => {
        const s = pop(c, k);
        const live = current(c, k);
        return (
          <React.Fragment key={k}>
            <div style={{width: cw, minHeight: 300, borderRadius: 28, background: C.box, border: `4px solid ${live ? C.accent : C.line}`, padding: 32, boxSizing: 'border-box', opacity: Math.max(0, s), transform: `translateY(${(1 - s) * 40}px)`, display: 'flex', flexDirection: 'column', gap: 18}}>
              <div style={{width: 64, height: 64, borderRadius: 32, background: live ? C.accent : C.line, color: C.bg, fontSize: 36, fontWeight: 900, display: 'flex', alignItems: 'center', justifyContent: 'center'}}>{k + 1}</div>
              {it.value && <div style={{fontSize: 58, fontWeight: 900, color: live ? C.accent : C.text}}>{it.value}</div>}
              <div style={{fontSize: 36, color: C.text, lineHeight: 1.35, wordBreak: 'keep-all'}}>{it.label}</div>
            </div>
          </React.Fragment>
        );
      })}
      </div>
    </div>
  );
};

const Compare = ({c, v}: {c: Ctx; v: Extract<V, {kind: 'compare'}>}) => {
  const head = pop(c, 0);
  const cols = `340px repeat(${v.columns.length}, 1fr)`;
  return (
    <div style={{height: '100%', display: 'flex', flexDirection: 'column', justifyContent: 'center', gap: 14}}>
      <div style={{display: 'grid', gridTemplateColumns: cols, gap: 14, opacity: head}}>
        <div />
        {v.columns.map((col, i) => (
          <div key={i} style={{fontSize: 42, fontWeight: 900, color: v.pick === i ? C.accent : C.text, textAlign: 'center', paddingBottom: 8, borderBottom: `4px solid ${v.pick === i ? C.accent : C.line}`}}>{col}</div>
        ))}
      </div>
      {v.rows.map((r, k) => {
        const g = ease(c, k, 18);
        const live = current(c, k);
        return (
          <div key={k} style={{display: 'grid', gridTemplateColumns: cols, gap: 14, opacity: g, transform: `translateX(${(1 - g) * -40}px)`}}>
            <div style={{fontSize: 34, color: live ? C.accent : C.muted, fontWeight: 700, display: 'flex', alignItems: 'center'}}>{r.criterion}</div>
            {r.cells.map((cell, i) => (
              <div key={i} style={{fontSize: 34, color: C.text, textAlign: 'center', padding: '22px 12px', borderRadius: 16, background: live ? 'rgba(124,156,255,0.14)' : C.box, wordBreak: 'keep-all', lineHeight: 1.3}}>{cell}</div>
            ))}
          </div>
        );
      })}
    </div>
  );
};

const Points = ({c, v}: {c: Ctx; v: Extract<V, {kind: 'points'}>}) => (
  <div style={{height: '100%', display: 'flex', alignItems: 'center', gap: 48}}>
    {v.items.map((it, k) => {
      const s = pop(c, k);
      const live = current(c, k);
      return (
        <div key={k} style={{flex: 1, minHeight: 340, borderRadius: 28, background: C.box, borderTop: `8px solid ${live ? C.accent : C.line}`, padding: 40, boxSizing: 'border-box', opacity: Math.max(0, s), transform: `scale(${0.9 + 0.1 * s})`}}>
          <div style={{fontSize: 44, fontWeight: 900, color: live ? C.accent : C.text, marginBottom: 20, wordBreak: 'keep-all', lineHeight: 1.3}}>{it.title}</div>
          <div style={{fontSize: 34, color: C.text, lineHeight: 1.45, wordBreak: 'keep-all'}}>{it.detail}</div>
        </div>
      );
    })}
  </div>
);

const Sources = ({c, v}: {c: Ctx; v: Extract<V, {kind: 'sources'}>}) => (
  <div style={{height: '100%', display: 'flex', flexDirection: 'column', justifyContent: 'center', gap: 22}}>
    {v.items.map((it, k) => {
      const g = interpolate(c.f, [(8 + k * 6) * SPEED, (22 + k * 6) * SPEED], [0, 1], clamp);
      return (
        <div key={k} style={{opacity: g, transform: `translateX(${(1 - g) * 30}px)`, display: 'flex', gap: 24, alignItems: 'baseline'}}>
          <div style={{fontSize: 34, fontWeight: 900, color: C.accent, width: 70}}>[{it.id}]</div>
          <div>
            <div style={{fontSize: 34, color: C.text}}>{it.label}</div>
            <div style={{fontSize: 26, color: C.muted}}>{it.url}</div>
          </div>
        </div>
      );
    })}
  </div>
);

export const Visual = ({visual, f, starts, heading}: {visual: V; f: number; starts: number[]; heading: string}) => {
  const {fps} = useVideoConfig();
  const c = {f, starts, fps};
  switch (visual.kind) {
    case 'title':
      return <Title c={c} heading={heading} text={visual.text} />;
    case 'flow':
      return <Graph c={c} nodes={visual.nodes} edges={visual.edges} y={380} revealAll={false} />;
    case 'remove':
      return <Remove c={c} v={visual} />;
    case 'split':
      return <Split c={c} v={visual} />;
    case 'bars':
      return <Bars c={c} v={visual} />;
    case 'steps':
      return <Steps c={c} v={visual} />;
    case 'compare':
      return <Compare c={c} v={visual} />;
    case 'points':
      return <Points c={c} v={visual} />;
    case 'sources':
      return <Sources c={c} v={visual} />;
  }
};
