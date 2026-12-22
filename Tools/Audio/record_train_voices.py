import json,time,numpy as np,soundfile as sf
from kokoro_onnx import Kokoro
k=Kokoro('/tmp/tts/kokoro-v1.0.onnx','/tmp/tts/voices-v1.0.bin')
L=[("G","Josiah. I'm on the train.",.95),
("J","Good. Anyone sitting near you?",1.0),
("G","No. Carriage is empty. What's wrong?",.95),
("J","There's a conspiracy, Gareth. Against the Prime Minister.",.92),
("G","You mean a leadership challenge.",.95),
("J","No. I mean a conspiracy. Names. Dates. Money. People inside the building.",.97),
("G","Then we take it upstairs.",.95),
("J","Upstairs might be in on it.",.92),
("J","Listen to me. We're civil servants. We don't pick sides, and we do not get involved. Not directly.",.95),
("G","Not directly.",.85),
("J","No emails. No statements. Nothing with our names on it.",.97),
("G","So what do we do?",.93),
("J","We watch. We listen. And we make sure the right people find out.",.92),
("J","Get off at Charing Cross, and walk. And Gareth? Don't use your work phone again.",.97),
("G","Josiah. This is my work phone.",.9)]
out=[]
for i,(w,t,s) in enumerate(L,1):
    a,sr=k.create(t,voice={'G':'bm_george','J':'bm_lewis'}[w],speed=s,lang='en-gb')
    idx=np.where(np.abs(a)>.012)[0]; a=a[max(0,idx[0]-1200):idx[-1]+2400]
    sf.write(f'raw_{i:02d}.wav',a,sr); out.append(dict(id=i,who=w,text=t,dur=len(a)/sr)); print(i,w,round(len(a)/sr,2),t,flush=True)
json.dump(out,open('lines.json','w'),indent=1); print('total',sum(o['dur'] for o in out),sr)
