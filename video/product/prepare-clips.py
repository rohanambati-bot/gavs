from pathlib import Path
from datetime import datetime,timedelta
import subprocess,json
r=Path(__file__).resolve().parent/'public'/'capture';(r/'clips').mkdir(exist_ok=True)
source={'owner':('owner.webm',35.28),'phone':('phone.webm',33.92),'receipt':('receipt.webm',19.36)}
evidence=json.loads((r/'evidence.json').read_text());end=max(datetime.fromisoformat(e['capturedAt'].replace('Z','+00:00')) for e in evidence)+timedelta(seconds=.15);out=[]
for e in evidence:
 name=e['name'];n=int(name[:2]);kind='phone' if n in (2,3,4,5,6,7,10,11) else 'receipt' if n in (8,9,15,16,18) else 'owner'
 file,dur=source[kind];dur=float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',str(r/'raw'/file)]));point=(datetime.fromisoformat(e['capturedAt'].replace('Z','+00:00'))-(end-timedelta(seconds=dur))).total_seconds();start=max(0,point-1.7);length=min(1.7,dur-start)
 if length<=0:continue
 cmd=['ffmpeg','-y','-v','error','-ss',str(start),'-i',str(r/'raw'/file),'-t',str(length),'-an']
 if kind=='phone':cmd+=['-vf','crop=498:900:0:0,scale=520:940,fps=30']
 else:cmd+=['-vf','fps=30']
 cmd+=['-c:v','libx264','-preset','veryfast','-crf','19','-pix_fmt','yuv420p','-movflags','+faststart',str(r/'clips'/f'{name}.mp4')]
 subprocess.run(cmd,check=True);out.append(dict(image=name,source=file,startSeconds=start,durationSeconds=length))
(r/'clips'/'manifest.json').write_text(json.dumps(out,indent=2))
