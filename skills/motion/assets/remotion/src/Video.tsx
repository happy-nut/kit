import {AbsoluteFill, interpolate, Sequence, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {loadFont} from '@remotion/google-fonts/NotoSansKR';
import type {Props, Scene} from './types';
import {C, Visual} from './visuals';

const {fontFamily} = loadFont('normal', {weights: ['400', '700', '900']});

const Background = () => {
  const f = useCurrentFrame();
  const x = interpolate(f % 900, [0, 900], [0, 60]);
  return (
    <AbsoluteFill style={{background: C.bg}}>
      <AbsoluteFill
        style={{
          backgroundImage: `linear-gradient(${C.grid} 1px, transparent 1px), linear-gradient(90deg, ${C.grid} 1px, transparent 1px)`,
          backgroundSize: '60px 60px',
          backgroundPosition: `${x}px ${x}px`,
          maskImage: 'radial-gradient(ellipse at 50% 40%, black 20%, transparent 75%)',
        }}
      />
    </AbsoluteFill>
  );
};

const SceneView = ({scene, count, title}: {scene: Scene; count: number; title: string}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const enter = spring({frame: f, fps, config: {damping: 200}, durationInFrames: 18});
  const exit = interpolate(f, [scene.dur - 10, scene.dur], [1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const starts = scene.captions.map((c) => c.from);
  let beat = 0;
  starts.forEach((s, i) => {
    if (f >= s) beat = i;
  });
  const cap = scene.captions[beat];
  const capIn = spring({frame: f - cap.from, fps, config: {damping: 200}, durationInFrames: 12});
  const intro = scene.visual.kind === 'title';
  return (
    <AbsoluteFill style={{opacity: exit}}>
      {!intro && (
        <div style={{position: 'absolute', left: 120, top: 70, right: 120, opacity: enter, transform: `translateY(${(1 - enter) * 24}px)`}}>
          <div style={{color: C.muted, fontSize: 28, letterSpacing: 2}}>
            {String(scene.index).padStart(2, '0')} / {String(count).padStart(2, '0')} · {title}
          </div>
          <div style={{color: C.text, fontSize: 60, fontWeight: 900, marginTop: 8}}>{scene.heading}</div>
        </div>
      )}
      <div style={{position: 'absolute', left: 120, right: 120, top: intro ? 140 : 250, bottom: 230}}>
        <Visual visual={scene.visual} f={f} starts={starts} heading={scene.heading} />
      </div>
      <div style={{position: 'absolute', left: 0, right: 0, bottom: 0, height: 190, display: 'flex', alignItems: 'center', justifyContent: 'center', background: C.band}}>
        <div
          style={{
            color: C.text,
            fontSize: 48,
            fontWeight: 700,
            maxWidth: 1600,
            textAlign: 'center',
            lineHeight: 1.35,
            wordBreak: 'keep-all',
            opacity: capIn,
            transform: `translateY(${(1 - capIn) * 14}px)`,
          }}
        >
          {cap.text}
        </div>
      </div>
      <div style={{position: 'absolute', left: 0, bottom: 186, height: 4, width: `${(f / scene.dur) * 100}%`, background: C.accent, opacity: 0.8}} />
    </AbsoluteFill>
  );
};

export const Video = (props: Props) => (
  <AbsoluteFill style={{fontFamily}}>
    <Background />
    {props.scenes.map((s) => (
      <Sequence key={s.index} from={s.from} durationInFrames={s.dur}>
        <SceneView scene={s} count={props.scenes.length} title={props.title} />
      </Sequence>
    ))}
  </AbsoluteFill>
);
