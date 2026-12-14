"""Publish only complete, validated exports; preserve their original script and capture provenance."""
from pathlib import Path
import json,hashlib,subprocess,shutil,sys
ROOT=Path(__file__).resolve().parent;PUB=ROOT.parent.parent/'web'/'public'/'jury-media'
scripts=json.loads((ROOT/'scripts.json').read_text());entries=[]
def atomic_text(path,text):
 temp=path.with_name(path.name+'.building');temp.write_text(text);temp.replace(path)
for kind,target in [('impact',70),('walkthrough',300)]:
 if len(sys.argv)>1 and kind not in sys.argv[1:]:continue
 path=PUB/f'{kind}-en.mp4'
 # Normalize JPEG-derived full-range source to standard BT.709 limited-range for browsers.
 # Place the MP4 index before media data for progressive browser playback.
 temp=PUB/f'{kind}-en.faststart.mp4'
 source_info=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=color_range,color_space,pix_fmt','-of','json',str(path)]))['streams'][0]
 conversion=['-c','copy'] if source_info.get('color_range')=='tv' and source_info.get('color_space')=='bt709' else ['-vf','scale=in_range=pc:out_range=tv:in_color_matrix=bt601:out_color_matrix=bt709','-c:v','libx264','-preset','veryfast','-crf','18','-pix_fmt','yuv420p','-color_range','tv','-colorspace','bt709','-color_trc','bt709','-color_primaries','bt709','-c:a','copy']
 subprocess.run(['ffmpeg','-y','-v','error','-i',str(path),'-map','0',*conversion,'-movflags','+faststart',str(temp)],check=True);temp.replace(path)
 metadata=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_format','-show_streams','-of','json',str(path)]))
 video=next(x for x in metadata['streams'] if x['codec_type']=='video');audio=next(x for x in metadata['streams'] if x['codec_type']=='audio');duration=float(metadata['format']['duration'])
 assert video['codec_name']=='h264' and audio['codec_name']=='aac'
 assert video['pix_fmt']=='yuv420p' and video['color_space']=='bt709'
 assert (video['width'],video['height'])==(1920,1080) and video['r_frame_rate']=='30/1'
 assert abs(duration-target)<.1,(kind,duration)
 data=path.read_bytes();assert data.index(b'moov')<data.index(b'mdat'),'MP4 requires faststart'
 for ext in ['vtt','srt']:shutil.copy2(ROOT/'public'/f'{kind}.{ext}',PUB/f'{kind}-en.{ext}')
 shutil.copy2(ROOT/'public'/f'{kind}-transcript.txt',PUB/f'{kind}-en.txt')
 subprocess.run(['ffmpeg','-y','-v','error','-ss','1.6','-i',str(path),'-frames:v','1','-q:v','2',str(PUB/f'{kind}-en.jpg')],check=True)
 entry=dict(id=kind,lang='en',src=f'/jury-media/{kind}-en.mp4',poster=f'/jury-media/{kind}-en.jpg',captions=f'/jury-media/{kind}-en.vtt',transcript='\n\n'.join(scripts[kind]),durationSeconds=duration,title='Impact film' if kind=='impact' else 'Full product walkthrough')
 if kind=='walkthrough' and len(data)>35_000_000:
  low=PUB/'walkthrough-en-720p.mp4';low_temp=PUB/'walkthrough-en-720p.building.mp4'
  subprocess.run(['ffmpeg','-y','-v','error','-i',str(path),'-vf','scale=1280:720','-c:v','libx264','-preset','veryfast','-b:v','700k','-maxrate','850k','-bufsize','1700k','-pix_fmt','yuv420p','-color_range','tv','-colorspace','bt709','-color_trc','bt709','-color_primaries','bt709','-c:a','aac','-b:a','96k','-movflags','+faststart',str(low_temp)],check=True)
  low_temp.replace(low)
  low_metadata=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_format','-show_streams','-of','json',str(low)]));lv=next(x for x in low_metadata['streams'] if x['codec_type']=='video')
  assert (lv['width'],lv['height'])==(1280,720) and lv['codec_name']=='h264' and lv['r_frame_rate']=='30/1'
  assert abs(float(low_metadata['format']['duration'])-target)<.1
  assert next(x for x in low_metadata['streams'] if x['codec_type']=='audio')['codec_name']=='aac'
  low_data=low.read_bytes();assert low_data.index(b'moov')<low_data.index(b'mdat')
  entry.update(lowBandwidthSrc='/jury-media/walkthrough-en-720p.mp4',lowBandwidthBytes=low.stat().st_size)
  print('Optional 720p download',low.stat().st_size,'bytes')
 entries.append(entry)
 chapters=json.loads((ROOT/'public'/f'{kind}.json').read_text())['scenes']
 manifest=dict(**entry,transcriptFile=f'/jury-media/{kind}-en.txt',srt=f'/jury-media/{kind}-en.srt',width=1920,height=1080,fps=30,videoCodec='h264',audioCodec='aac',pixelFormat='yuv420p',colorSpace='bt709',faststart=True,sha256=hashlib.sha256(data).hexdigest(),bytes=len(data),narration={'provider':'offline Piper','voice':'en_US/mike/medium','accent':'US English synthetic fallback','paidCalls':0,'modelCard':'https://huggingface.co/rhasspy/piper-voices/blob/main/en/en_US/mike/medium/MODEL_CARD'},captionsTiming='Phrase timings estimated from each synthesized paragraph',captureEvidence='video/product/public/capture/evidence.json',chapters=chapters)
 atomic_text(PUB/f'{kind}-en.manifest.json',json.dumps(manifest,indent=2))
 print(kind,duration,'H264/AAC 1920x1080@30 faststart',len(data),'bytes')
atomic_text(PUB/'manifest.json',json.dumps({'media':entries,'language':'en','note':'New product films use offline synthetic US-English narration; earlier regional introductions remain separate fallbacks.'},indent=2))
out="import type {Lang} from './format';\nexport type SubmissionMedia={id:'impact'|'walkthrough';lang:Lang;src:string;poster:string;captions:string;transcript:string;durationSeconds:number;title:string;lowBandwidthSrc?:string;lowBandwidthBytes?:number};\n/** Actual exported films validated with ffprobe. */\nexport const SUBMISSION_MEDIA:SubmissionMedia[]="+json.dumps(entries,ensure_ascii=False,indent=2)+';\n'
atomic_text(ROOT.parent.parent/'web'/'lib'/'submission-media.ts',out)
