import React from "react";
import {AbsoluteFill, Audio, Composition, OffthreadVideo, Sequence, registerRoot, staticFile, useVideoConfig} from "remotion";

const FPS = 30;
const sample = {title: "", accent: "#66e2c0", clips: [], voiceover: null};

function Shot({clip, title, accent}) {
  const {width, height} = useVideoConfig();
  const wide = width > height;
  const ratio = clip.width / clip.height;
  const mediaWidth = Math.min(wide ? 1060 : 964, (wide ? 950 : 1480) * ratio);
  const screen = <div style={{
    width: mediaWidth, height: mediaWidth / ratio, flexShrink: 0, overflow: "hidden",
    borderRadius: 28, background: "#0c1018", boxShadow: "0 16px 60px #03061099, 0 0 0 2px #c1d0df45",
  }}>
    <OffthreadVideo src={staticFile(clip.file)} trimBefore={clip.trim} muted
      style={{width: "100%", height: "100%", objectFit: "contain"}} />
  </div>;
  const typography = {fontFamily: "Arial, Helvetica, sans-serif", color: "#f1f5f8", overflowWrap: "anywhere"};
  return <AbsoluteFill style={{
    ...typography, background: "radial-gradient(ellipse at 66% 38%, #24354b 0%, #111d2c 43%, #0a101a 100%)",
    alignItems: "center", justifyContent: "center",
  }}>
    {wide ? <div style={{width: "90%", display: "flex", gap: 70, alignItems: "center", justifyContent: "space-evenly"}}>
      <div style={{width: 610}}>
        <div style={{fontSize: 38, fontWeight: 600, color: accent, marginBottom: 30}}>{title}</div>
        <div style={{fontSize: 78, lineHeight: 1.1, fontWeight: 700, letterSpacing: -2}}>{clip.caption}</div>
      </div>{screen}</div>
    : <div style={{width: "90%", height: "94%", display: "flex", alignItems: "center", justifyContent: "space-evenly", flexDirection: "column"}}>
        <div style={{fontSize: 42, fontWeight: 600, color: accent, textAlign: "center"}}>{title}</div>
        {screen}
        <div style={{fontSize: 53, lineHeight: 1.15, fontWeight: 700, letterSpacing: -1, textAlign: "center"}}>{clip.caption}</div>
      </div>}
  </AbsoluteFill>;
}

function Film({clips, title, accent, voiceover}) {
  let cursor = 0;
  return <AbsoluteFill style={{backgroundColor: "#0a101a"}}>
    {clips.map((clip, index) => {
      const from = cursor;
      cursor += clip.frames;
      return <Sequence key={index} from={from} durationInFrames={clip.frames}>
        <Shot clip={clip} title={title} accent={accent}/></Sequence>;
    })}
    {voiceover && <Audio src={staticFile(voiceover)}/>}
  </AbsoluteFill>;
}

function Root() {
  return <>{[["Portrait",1080,1920],["Landscape",1920,1080]].map(([id,width,height]) =>
    <Composition key={id} id={id} component={Film} width={width} height={height} fps={FPS}
      durationInFrames={30} defaultProps={sample}
      calculateMetadata={({props}) => ({durationInFrames: Math.max(1, props.clips.reduce((n,c) => n+c.frames,0))})}/>
  )}</>;
}
registerRoot(Root);
