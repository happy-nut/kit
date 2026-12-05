import {Composition} from 'remotion';
import {Video} from './Video';
import type {Props} from './types';

const empty: Props = {title: '', definition: '', fps: 30, total: 30, speakers: {host: '진행', guest: '해설'}, audio: null, scenes: []};

export const Root = () => (
  <Composition
    id="Explainer"
    component={Video}
    width={1920}
    height={1080}
    fps={30}
    durationInFrames={30}
    defaultProps={empty}
    calculateMetadata={({props}) => ({durationInFrames: props.total, fps: props.fps})}
  />
);
