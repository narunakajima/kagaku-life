import React from 'react';
import {Composition} from 'remotion';
import {CheckScene, CheckSceneProps} from './CheckScene';

// 本編と同じ大きさ・コマ数（kl_video_gen.py の 1408x768・24fps）
export const W = 1408;
export const H = 768;
export const FPS = 24;

const defaultProps: CheckSceneProps = {
  duration: 6,
  bg: 'base_cafe.png',
  visuals: [],
};

export const RemotionRoot: React.FC = () => (
  <Composition
    id="CheckScene"
    component={CheckScene}
    width={W}
    height={H}
    fps={FPS}
    durationInFrames={FPS * 6}
    defaultProps={defaultProps}
    // シーンの長さは props（エピソードJSONから書き出したもの）で決める
    calculateMetadata={({props}) => ({durationInFrames: Math.max(1, Math.round(props.duration * FPS))})}
  />
);
