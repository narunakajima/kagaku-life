import React from 'react';
import {
  AbsoluteFill,
  Img,
  interpolate,
  Easing,
  Sequence,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import {CARD_BOX, FONT, INK, PAPER, SUB} from './theme';

// ---- 型（エピソードJSONの visuals から kl_remotion.py が書き出す） ----
type ChartItem = {label: string; value: number};
type Chart = {kind: 'bar' | 'number' | 'line'; title: string; unit?: string; highlight?: number | string; source: string; items?: ChartItem[]; value?: number; caption?: string};
type SourceCard = {kind: string; source: string; quote?: string; quote_type?: string; highlight?: string; items?: string[]};
type Visual = {start: number; end: number; label: string; color: string; chart?: Chart; source_card?: SourceCard};
export type CheckSceneProps = {duration: number; bg: string; visuals: Visual[]};

const BOX_W = CARD_BOX.x1 - CARD_BOX.x0;
const BOX_H = CARD_BOX.y1 - CARD_BOX.y0;
const PAD = 36;

// ---- 背景: ぼかしたカフェが、ゆっくり右へ流れて少し寄る ----
const Background: React.FC<{bg: string; total: number}> = ({bg, total}) => {
  const f = useCurrentFrame();
  const t = f / Math.max(1, total);
  const scale = 1.08 + 0.04 * t;
  const x = interpolate(t, [0, 1], [-18, 18]);
  return (
    <AbsoluteFill style={{overflow: 'hidden', background: '#1b2026'}}>
      <Img
        src={staticFile(bg)}
        style={{width: '100%', height: '100%', objectFit: 'cover', filter: 'blur(14px) brightness(0.62)', transform: `translateX(${x}px) scale(${scale})`}}
      />
    </AbsoluteFill>
  );
};

// ---- 紙: 少し奥から起き上がって落ち着き、退場は上へ抜ける ----
const Paper: React.FC<{len: number; children: React.ReactNode; accent: string; label: string; source: string; foot: string}> = ({len, children, accent, label, source, foot}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const enter = spring({frame: f, fps, config: {damping: 16, stiffness: 120, mass: 0.9}});
  const exit = interpolate(f, [len - 10, len], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.in(Easing.cubic)});
  const rotX = interpolate(enter, [0, 1], [14, 0]);
  const y = interpolate(enter, [0, 1], [60, 0]) - exit * 40;
  const op = Math.min(1, enter * 1.6) * (1 - exit);
  const shadow = interpolate(enter, [0, 1], [4, 26]);
  // 見出しの下線が左から引かれる
  const rule = interpolate(f, [6, 22], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic)});
  return (
    <AbsoluteFill style={{perspective: 1400}}>
      <div
        style={{
          position: 'absolute', left: CARD_BOX.x0, top: CARD_BOX.y0, width: BOX_W, height: BOX_H,
          background: PAPER, borderRadius: 18, opacity: op,
          transform: `translateY(${y}px) rotateX(${rotX}deg)`, transformOrigin: '50% 100%',
          boxShadow: `0 ${shadow * 0.5}px ${shadow * 1.4}px rgba(0,0,0,0.45)`,
          fontFamily: FONT, color: INK, padding: `26px ${PAD}px`, boxSizing: 'border-box',
        }}
      >
        <div style={{display: 'flex', alignItems: 'center', gap: 18}}>
          <span style={{background: accent, color: '#fff', fontWeight: 800, fontSize: 26, padding: '4px 16px', borderRadius: 8}}>{label}</span>
          <span style={{fontWeight: 600, fontSize: 24, color: SUB}}>{source}</span>
        </div>
        <div style={{height: 3, background: accent, marginTop: 12, width: `${rule * 100}%`}} />
        {children}
        <div style={{position: 'absolute', right: PAD, bottom: 22, fontSize: 19, fontWeight: 600, color: 'rgb(130,134,142)'}}>{foot}</div>
      </div>
    </AbsoluteFill>
  );
};

// ---- 棒グラフ: 軸が伸び、棒が順にばねで伸び、数字が数え上がる。強調の棒は一度だけ光る ----
const BarChart: React.FC<{chart: Chart; accent: string}> = ({chart}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const items = chart.items ?? [];
  const max = Math.max(...items.map((i) => i.value), 1);
  const hlIdx = typeof chart.highlight === 'number' ? chart.highlight : items.findIndex((i) => i.label === chart.highlight);
  const LABEL_W = 220;
  const VAL_W = 250;
  const trackW = BOX_W - PAD * 2 - LABEL_W - VAL_W - 16;
  const rowH = Math.min(170, 330 / Math.max(1, items.length));
  const axis = interpolate(f, [8, 24], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic)});
  const titleIn = spring({frame: f - 4, fps, config: {damping: 20}});
  return (
    <div>
      <div style={{fontSize: 38, fontWeight: 800, marginTop: 14, opacity: titleIn, transform: `translateX(${(1 - titleIn) * -20}px)`}}>{chart.title}</div>
      <div style={{position: 'relative', marginTop: 18, height: 330}}>
        <div style={{position: 'absolute', left: LABEL_W, top: 0, width: 3, height: 330 * axis, background: 'rgb(190,194,204)'}} />
        {items.map((it, i) => {
          const start = 22 + i * 14;
          const g = spring({frame: f - start, fps, config: {damping: 13, stiffness: 90, mass: 0.8}});
          const shown = Math.round(it.value * Math.min(1, Math.max(0, g)));
          const hl = i === hlIdx;
          const w = Math.max(8, (trackW * it.value) / max) * g;
          // 強調の棒: 伸びきった後に一度だけ明るく脈打つ
          const pulse = hl ? interpolate(f - start - 26, [0, 8, 20], [0, 1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'}) : 0;
          const labelIn = interpolate(f - start, [-6, 4], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
          return (
            <div key={i} style={{position: 'absolute', top: i * rowH + (rowH - 64) / 2, left: 0, height: 64, display: 'flex', alignItems: 'center'}}>
              <div style={{width: LABEL_W - 16, fontSize: 32, fontWeight: 700, opacity: labelIn}}>{it.label}</div>
              <div
                style={{
                  marginLeft: 19, width: w, height: 64, borderRadius: 8,
                  background: hl ? 'rgb(232,128,48)' : 'rgb(92,120,160)',
                  boxShadow: hl ? `0 0 ${10 + pulse * 30}px rgba(232,128,48,${0.25 + pulse * 0.55})` : 'none',
                  transform: `scaleY(${1 + pulse * 0.08})`,
                }}
              />
              <div style={{marginLeft: 16, fontSize: 44, fontWeight: 800, color: hl && g > 0.98 ? 'rgb(200,96,30)' : INK, opacity: Math.min(1, g * 2), whiteSpace: 'nowrap'}}>
                {shown}
                {chart.unit ?? ''}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};

// ---- 資料カード: 引用が一文字ずつ現れ、強調にマーカーが引かれ、箇条書きが順に入る ----
const Card: React.FC<{card: SourceCard; len: number; accent: string}> = ({card, len, accent}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const quote = card.quote ?? '';
  const chars = Array.from(quote);
  const typeStart = 10;
  const perChar = 1.1; // コマ/字（24fps で約22字/秒）
  const typeEnd = typeStart + chars.length * perChar;
  const hl = card.highlight ?? '';
  const hlPos = hl ? quote.indexOf(hl) : -1;
  const before = hlPos >= 0 ? quote.slice(0, hlPos) : quote;
  const after = hlPos >= 0 ? quote.slice(hlPos + hl.length) : '';
  const markerAt = typeEnd + 6;
  const marker = interpolate(f, [markerAt, markerAt + 14], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.inOut(Easing.cubic)});
  const items = card.items ?? [];
  // 箇条書きは、マーカーの後から、シーンの残り時間に散らす（最後は2秒以上残す）
  const itemsFrom = markerAt + 20;
  const itemsTo = Math.max(itemsFrom + 1, len - 2 * fps);
  const step = items.length > 1 ? Math.min(2.6 * fps, (itemsTo - itemsFrom) / items.length) : 0;
  const shownChars = Math.floor(interpolate(f, [typeStart, typeEnd], [0, chars.length], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'}));
  const charStyle = (idx: number): React.CSSProperties => ({opacity: idx < shownChars ? 1 : 0});
  let k = 0;
  const renderRun = (s: string) => Array.from(s).map((c) => <span key={k} style={charStyle(k++)}>{c}</span>);
  return (
    <div>
      <div style={{fontSize: 46, fontWeight: 800, lineHeight: 1.55, marginTop: 22}}>
        <span style={{opacity: f > typeStart - 2 ? 1 : 0}}>「</span>
        {renderRun(before)}
        {hlPos >= 0 && (
          <span style={{position: 'relative', display: 'inline'}}>
            <span style={{position: 'absolute', left: 0, bottom: 6, height: 26, width: `${marker * 100}%`, background: 'rgba(255,205,60,0.85)', zIndex: 0, borderRadius: 3}} />
            <span style={{position: 'relative', zIndex: 1}}>{renderRun(hl)}</span>
          </span>
        )}
        {renderRun(after)}
        <span style={{opacity: shownChars >= chars.length ? 1 : 0}}>」</span>
      </div>
      <div style={{marginTop: 10}}>
        {items.map((it, i) => {
          const at = itemsFrom + i * step;
          const s = spring({frame: f - at, fps, config: {damping: 18, stiffness: 140}});
          return (
            <div key={i} style={{display: 'flex', alignItems: 'center', fontSize: 38, fontWeight: 700, lineHeight: 1.65, opacity: s, transform: `translateX(${(1 - s) * 40}px)`}}>
              <span style={{width: 12, height: 12, borderRadius: 6, background: accent, marginRight: 22, flex: 'none', transform: `scale(${s})`}} />
              {it}
            </div>
          );
        })}
      </div>
    </div>
  );
};

export const CheckScene: React.FC<CheckSceneProps> = ({duration, bg, visuals}) => {
  const {fps} = useVideoConfig();
  const total = Math.round(duration * fps);
  return (
    <AbsoluteFill>
      <Background bg={bg} total={total} />
      {visuals.map((v, i) => {
        const from = Math.round(v.start * fps);
        const len = Math.max(1, Math.round(v.end * fps) - from);
        const last = i === visuals.length - 1;
        const foot = v.chart ? '資料の数字をそのまま図にしたもの' : v.source_card?.quote_type === '原文' ? '原文から引用' : '要約';
        return (
          // 最後の画像は退場させない（+10 コマで退場アニメが範囲外になる）
          <Sequence key={i} from={from} durationInFrames={last ? len + 10 : len}>
            <Paper len={last ? len + 10 : len} accent={v.color} label={v.label} source={(v.chart ?? v.source_card)!.source} foot={foot}>
              {v.chart ? <BarChart chart={v.chart} accent={v.color} /> : <Card card={v.source_card!} len={len} accent={v.color} />}
            </Paper>
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
};
