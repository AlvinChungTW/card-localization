# usage: py ocr.py <書代號資料夾>…   <b>/pNN.jpeg → pNN_w.json（每個字的框）、pNN_t.txt（每行座標＋文字）
import cv2,subprocess,glob,sys,csv,io,json,os,shutil
T=shutil.which('tesseract') or r'C:\Program Files\Tesseract-OCR\tesseract.exe'
from concurrent.futures import ThreadPoolExecutor
def run(f):
    i=cv2.imread(f); t=f.replace('.jpeg','_2x.png'); cv2.imwrite(t,cv2.resize(i,None,fx=2,fy=2,interpolation=cv2.INTER_CUBIC))
    r=subprocess.run([T,t,'-','-l','eng','--psm','3','--dpi','400','tsv'],capture_output=True,text=True,encoding='utf-8',env={**os.environ,'OMP_THREAD_LIMIT':'1'})
    os.remove(t); W=[]
    for d in csv.DictReader(io.StringIO(r.stdout),delimiter='\t',quoting=csv.QUOTE_NONE):
        if d['level']=='5' and d['text'].strip() and float(d['conf'])>20:
            W.append(dict(k=(int(d['block_num']),int(d['par_num']),int(d['line_num'])),x=int(d['left'])//2,y=int(d['top'])//2,w=int(d['width'])//2,h=int(d['height'])//2,c=float(d['conf']),t=d['text']))
    json.dump(W,open(f.replace('.jpeg','_w.json'),'w'))
    L={}
    for w in W: L.setdefault(w['k'],[]).append(w)
    out=[];last=None
    for k,ws in L.items():
        if last and k[:2]!=last[:2]: out.append('')
        last=k
        x0=min(w['x'] for w in ws);y0=min(w['y'] for w in ws);x1=max(w['x']+w['w'] for w in ws);y1=max(w['y']+w['h'] for w in ws)
        out.append(f"[{x0},{y0},{x1},{y1}] "+' '.join(w['t'] for w in ws))
    open(f.replace('.jpeg','_t.txt'),'w',encoding='utf-8').write('\n'.join(out))
fs=sorted(f for b in sys.argv[1:] for f in glob.glob(b+'/p*.jpeg'))
with ThreadPoolExecutor(8) as e: list(e.map(run,fs))
