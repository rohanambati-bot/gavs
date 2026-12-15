"""Prepare editable Remotion scenes and exact-script caption tracks from offline WAV timings."""
from pathlib import Path
import json,re,subprocess,shutil
ROOT=Path(__file__).resolve().parent
scripts=json.loads((ROOT/'scripts.json').read_text())
def probe(p):return float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',str(p)]))
def state(start,duration,title,image=None,body=None,phone=False,dark=False):return dict(start=start,duration=duration,title=title,image=image,body=body,phone=phone,dark=dark,eyebrow='Har Gram Hisab')
def row(title,img=None,phone=False,body=None,dark=False):return dict(title=title,image=img,phone=phone,body=body,dark=dark)
# Every screen is an unaltered capture of an actual state, recorded in evidence.json.
visuals={
'impact':[
[row("Gold is measured in milligrams. Trust isn't.",dark=True)],
[row('One shared record. Two accountable parties.','08-receipt')],
[row('A familiar conversation.','02-whatsapp',True,'WhatsApp prototype · connected to the shared record')],
[row('Ordinary keypad phones.','03-language-menu',True,'Multilingual voice-call prototype · browser demonstration')],
[row('Choose Telugu once.','04-telugu-pin',True,'A language preference that continues across conversations.'),row('Your next conversation. In Telugu.','05-return-telugu',True,'Same registered phone. Saved preference. PIN verification.'),row('Secure PIN. User control.','06-return-pin',True,'A returning call still requires PIN verification.')],
[row('The jeweller proposes.','15-proposal'),row('The karigar disagrees.','16-objection'),row('Settlement blocked.','17-blocked')],
[row('AI proposes. People decide.','12-date-pending'),row('A record both sides can check.','20-verified')],
[row('Digitizing gold. Preserving trust.',body='Built for the jeweller. Designed for the karigar.',dark=True)]],
'walkthrough':[
[row('When records disagree, who decides?',dark=True,body='Gold issued. Agreed wastage. Delivery deadlines. Payments.'),row('One shared record.','08-receipt'),row('A record both parties can access.','02-whatsapp',True,'A familiar business interface for the karigar.')],
[row('Technology should adapt to people.','02-whatsapp',True,'WhatsApp prototype · familiar messaging'),row('No smartphone?','03-language-menu',True,'Voice-call prototype designed for ordinary keypad phones.'),row('Phone-based authentication.','04-telugu-pin',True,'A registered phone and a private PIN connect to the same record.')],
[row('First interaction. Choose Telugu.','03-language-menu',True,'Four languages. One connected system.'),row('Preference saved.','04-telugu-pin',True,'The first Telugu session reaches the authenticated helpline.'),row('Next call. Already in Telugu.','05-return-telugu',True,'The real returning session skips the first language menu.'),row('Verify the saved PIN.','06-return-pin',True,'A familiar experience with PIN protection.'),row('Change language when you choose.','07-switch-language',True,'Language stays under the karigar’s control.')],
[row('Follow an actual demonstration job.','08-receipt'),row('The karigar confirms the job.','09-confirmed'),row('An authenticated conversation.','10-ai-call',True,'Browser call · offline scripted assistant'),row('“Two more days.”','11-date-readback',True,'The assistant reads back the request.'),row('The proposal waits for the owner.','12-date-pending'),row('Owner approval comes first.','13-date-approved'),row('Then record the final return.','14-loss')],
[row('What happens when they disagree?','15-proposal'),row('The karigar rejects the deduction.','16-objection'),row('Disputed terms remain blocked.','17-blocked'),row('A fresh proposal needs fresh approval.','18-revised'),row('Both parties agree.','19-both-approved'),row('The earlier objection is preserved.','22-job-final')],
[row('Trust also requires evidence.','20-verified'),row('Check the receipt independently.','21-receipt-check'),row('PIN authentication.','06-return-pin',True,'Registered phone · hashed credentials · failed-attempt lockout'),row('AI assistance. Human authority.','12-date-pending'),row('704 passing tests.',body='Previously verified baseline: 624 backend · 35 frontend · 45 browser tests',dark=True)],
[row('A connected business workflow.','22-job-final'),row('Gold. Deadlines. Shared decisions.','23-history'),row('The same shared record.','02-whatsapp',True,'Accessible communication prototypes connect people to their records.')],
[row('One shared record. Two accountable parties.',dark=True),row('Every agreement remembered.','20-verified'),row('Digitizing gold. Preserving trust.',dark=True,body='Har Gram Hisab · Experience the interactive guided tour.')]]}
def stamp(t,sep='.'):
 h=int(t//3600);m=int(t%3600//60);s=t%60
 return f'{h:02}:{m:02}:{s:06.3f}'.replace('.',sep)
for kind,target in [('impact',70),('walkthrough',300)]:
 audio=ROOT/'public'/'audio'; chunks=sorted(audio.glob(f'{kind}-[0-9][0-9].wav'))
 if len(chunks)!=len(scripts[kind]):raise SystemExit(f'Need {len(scripts[kind])} {kind} paragraph WAVs, got {len(chunks)}')
 raw=[probe(p) for p in chunks];total=sum(raw);tempo=max(.9,total/target);gap=(target-total/tempo)/len(raw)
 # Keep narration natural: modest tempo fitting, then paragraph pauses to requested length.
 out=ROOT/'public'/f'{kind}-narration.wav'
 prepared=[]
 for i,(p,d) in enumerate(zip(chunks,raw)):
  fitted=audio/f'{kind}-fitted-{i+1:02}.wav';prepared.append(fitted)
  subprocess.run(['ffmpeg','-y','-v','error','-i',str(p),'-af',f'atempo={tempo:.9f},apad','-t',str(d/tempo+gap),'-ar','24000','-ac','1',str(fitted)],check=True)
 concat=audio/f'{kind}-concat.txt';concat.write_text('\n'.join("file '"+str(p)+"'" for p in prepared))
 subprocess.run(['ffmpeg','-y','-v','error','-f','concat','-safe','0','-i',str(concat),'-af','apad','-t',str(target),'-ar','24000','-ac','1',str(out)],check=True)
 scenes=[];caps=[];vtt=['WEBVTT',''];srt=[];cursor=0
 for i,(text,d) in enumerate(zip(scripts[kind],raw)):
  speech=d/tempo;dur=speech+gap; choices=visuals[kind][i]
  for j,v in enumerate(choices):scenes.append(dict(v,start=cursor+j*dur/len(choices),duration=dur/len(choices),eyebrow=f'{i+1:02} / {len(raw):02} · '+('Impact' if kind=='impact' else 'Product walkthrough')))
  # Readable exact-script caption phrases distributed within each spoken paragraph.
  words=text.split();groups=[];group=[]
  for w in words:
   group.append(w)
   if len(group)>=11 or (len(group)>=5 and re.search(r'[.!?]$',w)):groups.append(group);group=[]
  if group:groups.append(group)
  nwords=len(words);acc=0
  for g in groups:
   st=cursor+speech*acc/nwords;acc+=len(g);en=cursor+speech*acc/nwords;caption=' '.join(g)
   caps.append(dict(text=caption,startMs=round(st*1000),endMs=round(en*1000),timestampMs=None,confidence=None))
   vtt += [f'{stamp(st)} --> {stamp(en)}',caption,''];srt += [str(len(caps)),f'{stamp(st,",")} --> {stamp(en,",")}',caption,'']
  cursor+=dur
 film=dict(duration=target,audio=out.name,scenes=scenes,captions=caps)
 (ROOT/'public'/f'{kind}.json').write_text(json.dumps(film,indent=2));(ROOT/'public'/f'{kind}.vtt').write_text('\n'.join(vtt));(ROOT/'public'/f'{kind}.srt').write_text('\n'.join(srt));(ROOT/'public'/f'{kind}-transcript.txt').write_text('\n\n'.join(scripts[kind])+'\n')
 print(kind,'raw seconds',total,'tempo',tempo,'paragraph pause',gap,'final',target)
