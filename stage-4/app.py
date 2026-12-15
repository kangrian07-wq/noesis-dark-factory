import json, os, re, threading, copy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, unquote
from functools import cmp_to_key

LOCK = threading.RLock()
STATE_FILE = os.environ.get("STATE_FILE", "/app/data/state.json")

VER_RE = re.compile(r'^(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})$')
PKG_RE = re.compile(r'^[a-z0-9][a-z0-9-]{0,63}$')
ID_RE = re.compile(r'^[A-Za-z0-9_.:-]{1,64}$')
ECOSYSTEMS=("plain","wren","heron","crane")
NUM_RE = re.compile(r'^(0|[1-9][0-9]{0,8})$')

def is_int(x): return isinstance(x,int) and not isinstance(x,bool)
def v_tuple(s): return tuple(int(p) for p in s.split('.'))
def valid_version(s, eco="plain"): return isinstance(s,str) and len(s)<=64 and parse_version(eco,s) is not None
def eco_of(obj):
    e=obj.get("ecosystem","plain") if isinstance(obj,dict) else "plain"
    return e
def check_eco_value(e):
    if e not in ECOSYSTEMS: raise err_validation("ecosystem")
    return e

def _num_ok(s): return bool(NUM_RE.match(s))
def parse_version(eco,s):
    if not isinstance(s,str) or not s or len(s)>64: return None
    try:
        if eco=="plain":
            if not VER_RE.match(s): return None
            return ("plain", v_tuple(s))
        if eco=="wren":
            m=re.match(r'^(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?(?:\+([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?$',s)
            if not m: return None
            core=tuple(int(x) for x in m.groups()[:3])
            pre=m.group(4)
            if pre is None: pk=(1,)
            else:
                ids=[]
                for ident in pre.split('.'):
                    if ident.isdigit():
                        if not _num_ok(ident): return None
                        ids.append((1,int(ident),""))
                    else: ids.append((0,0,ident))
                pk=(0,tuple(ids))
            return ("wren",core,pk)
        if eco=="heron":
            m=re.match(r'^(?:(0|[1-9][0-9]*)\!)?((?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*))*)(?:\.?(a|b|rc|post|dev)(0|[1-9][0-9]*))?$',s)
            # suffix forms: aN bN rcN .postN .devN  (dot optional only for post/dev per spec notation)
            m=re.match(r'^(?:(0|[1-9][0-9]{0,8})\!)?((?:0|[1-9][0-9]{0,8})(?:\.(?:0|[1-9][0-9]{0,8})){0,4})(?:(a|b|rc)(0|[1-9][0-9]{0,8})|\.(post|dev)(0|[1-9][0-9]{0,8}))?$',s)
            if not m: return None
            epoch=int(m.group(1)) if m.group(1) else 0
            rel=[int(x) for x in m.group(2).split('.')]
            while rel and rel[-1]==0: rel.pop()
            if m.group(3): suf={"dev":0,"a":1,"b":2,"rc":3}.get(m.group(3),0); snum=int(m.group(4))
            elif m.group(5): suf=5 if m.group(5)=="post" else 0; snum=int(m.group(6))
            else: suf=4; snum=0
            return ("heron",epoch,tuple(rel),suf,snum)
        if eco=="crane":
            m=re.match(r'^(?:([0-9]{1,9}):)?([0-9][0-9A-Za-z.+~]*)(?:-([0-9A-Za-z.+~]+))?$',s)
            if not m: return None
            for part in (m.group(2), m.group(3) or ""):
                for run in re.findall(r'[0-9]+',part):
                    if len(run)>9: return None
            epoch=int(m.group(1)) if m.group(1) else 0
            return ("crane",epoch,m.group(2), m.group(3) or "0")
    except Exception: return None
    return None

def _crane_char_rank(ch):
    if ch=="~": return (0,"")
    if ch==".": return (3,"")
    if ch=="+": return (4,"")
    return (2,ch)  # letters (and any other non-digit allowed)

def _cmp_crane_part(a,b):
    i=j=0
    while i<len(a) or j<len(b):
        # non-digit runs
        ra=""; rb=""
        while i<len(a) and not a[i].isdigit(): ra+=a[i]; i+=1
        while j<len(b) and not b[j].isdigit(): rb+=b[j]; j+=1
        # compare run char by char with end-of-run rank 1
        for k in range(max(len(ra),len(rb))):
            ca=ra[k] if k<len(ra) else None; cb=rb[k] if k<len(rb) else None
            ka=(1,"") if ca is None else _crane_char_rank(ca)
            kb=(1,"") if cb is None else _crane_char_rank(cb)
            if ka!=kb: return -1 if ka<kb else 1
        da=""; db=""
        while i<len(a) and a[i].isdigit(): da+=a[i]; i+=1
        while j<len(b) and b[j].isdigit(): db+=b[j]; j+=1
        na=int(da) if da else 0; nb=int(db) if db else 0
        if na!=nb: return -1 if na<nb else 1
    return 0

def version_cmp(eco,a,b):
    pa=parse_version(eco,a); pb=parse_version(eco,b)
    if pa is None or pb is None: return 0
    if eco=="crane":
        if pa[1]!=pb[1]: return -1 if pa[1]<pb[1] else 1
        c=_cmp_crane_part(pa[2],pb[2])
        if c: return c
        return _cmp_crane_part(pa[3],pb[3])
    ka=pa[1:]; kb=pb[1:]
    if ka<kb: return -1
    if ka>kb: return 1
    return 0
def version_eq(eco,a,b): return version_cmp(eco,a,b)==0
def sort_versions(eco, vers): return sorted(vers, key=cmp_to_key(lambda x,y: version_cmp(eco,x,y)))
def fix_by_for(sev, opened):
    d = 7 if sev>=90 else 30 if sev>=70 else 90 if sev>=40 else 180
    return opened+d

class ApiError(Exception):
    def __init__(self,status,code,msg=""): self.status=status; self.code=code; self.msg=msg or code

def err_validation(m="validation_failed"): return ApiError(422,"validation_failed",m)
def err_notfound(m="not_found"): return ApiError(404,"not_found",m)
def err_stale(): return ApiError(409,"stale_time","stale_time")
def err_conflict(code): return ApiError(409,code,code)

def default_state():
    return {"initialized":False,"highest_day":0,"teams":{},"deployments":{},"releases":{},
            "advisories":{},"tokens":{},"token_history":[],"roles":{"feed":None,"scanner":None,"ops":None},
            "exposures_open":{},"plans":{},"idempotency":{},"yanks":{},"freezes":[],"as_of_floor":0,"acceptances":[],"request_log":[],"seq":0,"import_floor":0}

def normalize_state(st):
    st.setdefault("yanks",{}); st.setdefault("freezes",[])
    # releases: legacy key pkg@ver, no ecosystem
    newrel={}
    for k,r in (st.get("releases") or {}).items():
        if not isinstance(r,dict): continue
        r=dict(r); r.setdefault("ecosystem","plain")
        newrel[r["ecosystem"]+"|"+r["package"]+"|"+r["version"]]=r
    st["releases"]=newrel
    for a in (st.get("advisories") or {}).values():
        if isinstance(a,dict): a.setdefault("ecosystem","plain")
    for d in (st.get("deployments") or {}).values():
        if isinstance(d,dict):
            for p in d.get("packages") or []:
                if isinstance(p,dict): p.setdefault("ecosystem","plain")
    for e in (st.get("exposures_open") or {}).values():
        if isinstance(e,dict): e.setdefault("ecosystem", (st.get("advisories") or {}).get(e.get("advisory_id"),{}).get("ecosystem","plain") if isinstance((st.get("advisories") or {}).get(e.get("advisory_id")),dict) else "plain")
    for pl in (st.get("plans") or {}).values():
        if isinstance(pl,dict):
            for u in pl.get("upgrades") or []:
                if isinstance(u,dict): u.setdefault("ecosystem","plain")
    for y in (st.get("yanks") or {}).values():
        if isinstance(y,dict): y.setdefault("ecosystem","plain")
    for r in (st.get("releases") or {}).values():
        if isinstance(r,dict): r.setdefault("requires",[])
    st.setdefault("as_of_floor",0); st.setdefault("acceptances",[]); st.setdefault("request_log",[]); st.setdefault("seq",0); st.setdefault("import_floor",0)
    for a in (st.get("advisories") or {}).values():
        if isinstance(a,dict):
            a.setdefault("amended_day",None); a.setdefault("withdrawn_day",None); a.setdefault("amendment_history",[]); a.setdefault("publish_seq",0); a.setdefault("withdraw_seq",None); a.setdefault("exploited_seq",None); a.setdefault("orig_ranges",copy.deepcopy(a.get("ranges"))); a.setdefault("orig_severity",a.get("severity"))
    for d in (st.get("deployments") or {}).values():
        if isinstance(d,dict):
            for h in (d.get("scan_history") or []): h.setdefault("seq",0)
            for h in (d.get("change_history") or []): h.setdefault("seq",0)
    return st

def find_release(eco,pkg,version):
    for r in STATE["releases"].values():
        if r.get("ecosystem","plain")==eco and r.get("package")==pkg and version_eq(eco,r["version"],version): return r
    return None
def is_yanked(eco,pkg,version):
    for y in STATE.get("yanks",{}).values():
        if y.get("ecosystem","plain")==eco and y.get("package")==pkg and version_eq(eco,y["version"],version): return True
    return False
def is_frozen(dep_id,day):
    return any(f.get("deployment_id")==dep_id and f.get("from",0)<=day<=f.get("until",-1) for f in STATE.get("freezes",[]))

STATE = default_state()

def save():
    d = os.path.dirname(os.path.abspath(STATE_FILE))
    os.makedirs(d, exist_ok=True)
    tmp = STATE_FILE+".tmp"
    data = json.dumps(STATE, sort_keys=True).encode()
    with open(tmp,"wb") as f:
        f.write(data); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, STATE_FILE)
    try:
        fd=os.open(d, os.O_DIRECTORY); os.fsync(fd); os.close(fd)
    except Exception: pass

def load():
    global STATE
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE,"rb") as f: STATE=json.load(f)
            # ensure keys
            base=default_state()
            for k,v in base.items(): STATE.setdefault(k,v)
            STATE=normalize_state(STATE)
        except Exception:
            STATE=default_state()

load()
# Rebuild tokens index from roles/teams if needed is stored directly

def caller_for(token):
    if not token: return None
    return STATE["tokens"].get(token)  # {"kind":"feed"|"scanner"|"ops"|"team","team_id":...}

def caller_key(c):
    if c["kind"]=="team": return "team:"+c["team_id"]
    return c["kind"]

def in_range(v, r, eco="plain"):
    if r.get("introduced") is not None and version_cmp(eco,v,r["introduced"])<0: return False
    if r.get("fixed") is not None and version_cmp(eco,v,r["fixed"])>=0: return False
    return True

def release_requires(eco,pkg,version,rel=None):
    r=rel if rel is not None else find_release(eco,pkg,version)
    if r is None: return []
    return r.get("requires") or []

def compute_via(pkgs_list, target_eco, target_pkg):
    # pkgs_list: list of {ecosystem,package,version}
    run={}
    for p in pkgs_list: run[(p.get("ecosystem","plain"),p["package"])]=p["version"]
    edges={}
    incoming=set()
    for (eco,pkg),ver in run.items():
        outs=[]
        for req in release_requires(eco,pkg,ver):
            tk=(eco,req["package"])
            if tk in run:
                outs.append(tk); incoming.add(tk)
        edges[(eco,pkg)]=outs
    tops=[k for k in run if k not in incoming]
    via_names=[]
    for t in tops:
        # BFS from t
        seen=set(); stack=[t]
        while stack:
            cur=stack.pop()
            if cur in seen: continue
            seen.add(cur); stack.extend(edges.get(cur,[]))
        if (target_eco,target_pkg) in seen and t[1] not in via_names: via_names.append(t[1])
    return sorted(via_names)

def _visible(seq, cutoff):
    return cutoff is None or (seq or 0) < cutoff

def adv_at(adv, moment, cutoff=None):
    if adv["published_day"]>moment or not _visible(adv.get("publish_seq",0), cutoff): return None
    if adv.get("withdrawn_day") is not None and adv["withdrawn_day"]<=moment and _visible(adv.get("withdraw_seq"), cutoff): return None
    rng=adv.get("orig_ranges",adv["ranges"]); sev=adv.get("orig_severity",adv["severity"])
    for h in sorted(adv.get("amendment_history") or [], key=lambda h:(h["day"],h.get("seq",0))):
        if h["day"]<=moment and _visible(h.get("seq",0),cutoff): rng=h["ranges"]; sev=h["severity"]
    return rng,sev

def dep_at(dep, as_of, cutoff=None):
    crit=dep.get("initial_criticality", dep["criticality"]); win=dep.get("initial_windows", dep["windows"])
    for ch in sorted(dep.get("change_history") or [], key=lambda h:(h["day"],h.get("seq",0))):
        if ch["day"]<=as_of and _visible(ch.get("seq",0),cutoff): crit=ch["criticality"]; win=ch["windows"]
    pkgs=[]; last=None
    for sc in sorted(dep.get("scan_history") or [], key=lambda h:(h["day"],h.get("seq",0))):
        if sc["day"]<=as_of and _visible(sc.get("seq",0),cutoff): pkgs=sc["packages"]; last=sc["day"]
    return crit, sorted(win), copy.deepcopy(pkgs), last

def accepted_until(did, aid, day, cutoff=None):
    vals=[a["until"] for a in STATE.get("acceptances",[]) if a["deployment_id"]==did and a["advisory_id"]==aid and a["from"]<=day<=a["until"] and _visible(a.get("seq",0),cutoff)]
    return max(vals) if vals else None

def exposures_at(as_of, cutoff=None):
    out=[]
    for did,dep in STATE["deployments"].items():
        scans=[sc for sc in dep.get("scan_history") or [] if sc["day"]<=as_of and _visible(sc.get("seq",0),cutoff)]
        scans_sorted=sorted(scans, key=lambda h:(h["day"],h.get("seq",0)))
        for aid,adv in STATE["advisories"].items():
            if adv["published_day"]>as_of or not _visible(adv.get("publish_seq",0),cutoff): continue
            eco=adv.get("ecosystem","plain"); pkg=adv["package"]
            events=[(adv["published_day"], adv.get("publish_seq",0), "pub")]
            for h in adv.get("amendment_history") or []:
                if h["day"]<=as_of and _visible(h.get("seq",0),cutoff): events.append((h["day"],h.get("seq",0),"amend"))
            if adv.get("withdrawn_day") is not None and adv["withdrawn_day"]<=as_of and _visible(adv.get("withdraw_seq"),cutoff):
                events.append((adv["withdrawn_day"], adv.get("withdraw_seq") or 0, "wd"))
            for sc in scans: events.append((sc["day"], sc.get("seq",0), "scan"))
            events.sort(key=lambda x:(x[0],x[1]))
            def adv_state_at(day, seq):
                rng=adv.get("orig_ranges",adv["ranges"]); sev=adv.get("orig_severity",adv["severity"])
                for h in sorted(adv.get("amendment_history") or [], key=lambda h:(h["day"],h.get("seq",0))):
                    if (h["day"],h.get("seq",0)) <= (day,seq) and _visible(h.get("seq",0),cutoff): rng=h["ranges"]; sev=h["severity"]
                return rng,sev
            opened=None; cur_ver=None; cur_pkgs=[]; withdrawn=False; pk=[]; holding=False; published=False
            for (d,seq,kind) in events:
                if kind=="pub": published=True
                if kind=="wd": withdrawn=True
                if kind=="scan":
                    for sc in scans_sorted:
                        if (sc["day"],sc.get("seq",0)) <= (d,seq): pk=sc["packages"]
                if withdrawn or not published: holding=False
                else:
                    rng,sev2=adv_state_at(d,seq)
                    run={(p.get("ecosystem","plain"),p["package"]):p["version"] for p in pk}
                    holding=(eco,pkg) in run and any(in_range(run[(eco,pkg)],r,eco) for r in rng)
                    if holding: cur_ver=run[(eco,pkg)]; cur_pkgs=pk
                if holding:
                    if opened is None: opened=d
                else: opened=None; cur_ver=None; cur_pkgs=[]
            if opened is not None:
                at=adv_at(adv, as_of, cutoff); sev_read=at[1] if at else adv["severity"]
                au=accepted_until(did,aid,as_of,cutoff)
                e={"deployment_id":did,"advisory_id":aid,"ecosystem":eco,"package":pkg,"version":cur_ver,
                   "opened_day":opened,"fix_by":fix_by_for(sev_read,opened),
                   "exploited": adv["exploited_day"] is not None and adv["exploited_day"]<=as_of and _visible(adv.get("exploited_seq",0),cutoff),
                   "via": compute_via(cur_pkgs,eco,pkg),"_sev":sev_read,"accepted_until":au,
                   "overdue": (as_of>fix_by_for(sev_read,opened)) and au is None}
                out.append(e)
    out.sort(key=lambda e:(e["deployment_id"],e["advisory_id"]))
    return out

def parse_as_of(query):
    if "as_of" not in query: return None
    s=query["as_of"]
    if not re.match(r'^-?[0-9]+$',s or ""): raise err_validation("as_of")
    v=int(s)
    if v<0 or v>STATE["highest_day"] or v<STATE.get("as_of_floor",0): raise err_validation("as_of")
    return v

def parse_known(query, ao):
    if "known" not in query: return None
    if ao is None: raise err_validation("known")
    s=query["known"]
    if not re.match(r'^-?[0-9]+$',s or ""): raise err_validation("known")
    v=int(s)
    if v<ao or v>STATE["highest_day"] or v<STATE.get("import_floor",0): raise err_validation("known")
    seqs=[r["seq"] for r in STATE.get("request_log",[]) if r["day"]>v]
    return min(seqs) if seqs else 10**18

def next_seq(day):
    STATE["seq"]=STATE.get("seq",0)+1
    STATE.setdefault("request_log",[]).append({"seq":STATE["seq"],"day":day})
    return STATE["seq"]

def recompute_exposures(day):
    exps=exposures_at(day)
    STATE["exposures_open"]={e["deployment_id"]+"/"+e["advisory_id"]:{k:v for k,v in e.items() if not k.startswith("_")} for e in exps}

def dep_view(dep, as_of=None):
    if as_of is not None:
        crit,win,pkgs,last=dep_at(dep,as_of)
        pkgs=[{"ecosystem":p.get("ecosystem","plain"),"package":p["package"],"version":p["version"]} for p in pkgs]
        return {"deployment_id":dep["deployment_id"],"team_id":dep["team_id"],"criticality":crit,
                "windows":sorted(win),"packages":sorted(pkgs,key=lambda x:(x["ecosystem"],x["package"])),
                "last_scan_day":last}
    pkgs=[{"ecosystem":p.get("ecosystem","plain"),"package":p["package"],"version":p["version"]} for p in dep["packages"]]
    return {"deployment_id":dep["deployment_id"],"team_id":dep["team_id"],"criticality":dep["criticality"],
            "windows":sorted(dep["windows"]),"packages":sorted(pkgs,key=lambda x:(x["ecosystem"],x["package"])),
            "last_scan_day":dep["last_scan_day"]}

def adv_view(adv):
    return {"advisory_id":adv["advisory_id"],"ecosystem":adv.get("ecosystem","plain"),"package":adv["package"],"ranges":copy.deepcopy(adv["ranges"]),
            "severity":adv["severity"],"likelihood":adv["likelihood"],"published_day":adv["published_day"],"exploited_day":adv["exploited_day"],"amended_day":adv.get("amended_day"),"withdrawn_day":adv.get("withdrawn_day")}

def exposure_view(e, as_of=None, pkgs_list=None):
    adv=STATE["advisories"][e["advisory_id"]]
    v={k:copy.deepcopy(val) for k,val in e.items() if not k.startswith("_")}; v.setdefault("ecosystem",adv.get("ecosystem","plain"))
    if as_of is not None:
        v["exploited"]= adv["exploited_day"] is not None and adv["exploited_day"]<=as_of
        v["overdue"]= as_of>e["fix_by"]
        if "via" not in v: v["via"]=compute_via(pkgs_list or [], v.get("ecosystem","plain"), e["package"])
        return v
    dep=STATE["deployments"].get(e["deployment_id"])
    v["via"]=compute_via(dep["packages"] if dep else [], v.get("ecosystem","plain"), e["package"])
    day=STATE["highest_day"]
    a=adv_at(adv,day); sev=a[1] if a else adv["severity"]
    v["fix_by"]=fix_by_for(sev,e["opened_day"])
    v["accepted_until"]=accepted_until(e["deployment_id"],e["advisory_id"],day)
    return {**v,"exploited":adv["exploited_day"] is not None,"overdue":(day>v["fix_by"] and v["accepted_until"] is None)}

def weight(e, day):
    if accepted_until(e["deployment_id"],e["advisory_id"],day) is not None: return 0
    dep=STATE["deployments"][e["deployment_id"]]; adv=STATE["advisories"][e["advisory_id"]]
    sev=e.get("_sev", adv["severity"]); w=dep["criticality"]*sev
    if adv["exploited_day"] is not None and adv["exploited_day"]<=day: w*=10
    if day>fix_by_for(sev,e["opened_day"]): w*=5
    return w

def weight_at(e, day, crit=None):
    dep=STATE["deployments"][e["deployment_id"]]; adv=STATE["advisories"][e["advisory_id"]]
    if crit is None: crit=dep["criticality"]
    if accepted_until(e["deployment_id"],e["advisory_id"],day) is not None: return 0
    sev=e.get("_sev",adv["severity"]); w=crit*sev
    if adv["exploited_day"] is not None and adv["exploited_day"]<=day: w*=10
    if day>fix_by_for(sev,e["opened_day"]): w*=5
    return w

# ---- validation helpers ----
def check_obj(body, required, optional=()):
    if not isinstance(body,dict): raise err_validation()
    allowed=set(required)|set(optional)
    if set(body.keys())-allowed: raise err_validation("unknown field")
    for k in required:
        if k not in body: raise err_validation("missing "+k)

def check_day(body):
    if not is_int(body.get("day")) or body["day"]<0: raise err_validation("day")
    return body["day"]

def check_stale(day):
    if day < STATE["highest_day"]: raise err_stale()

def accept_day(day):
    if day>STATE["highest_day"]: STATE["highest_day"]=day

def validate_windows(v):
    if not isinstance(v,list) or len(v)==0: raise err_validation("windows")
    if any(not is_int(x) or x<0 or x>6 for x in v): raise err_validation("windows")
    if len(set(v))!=len(v): raise err_validation("windows")

def validate_crit(v):
    if not is_int(v) or v<1 or v>5: raise err_validation("criticality")

class Ctx: pass

class Handler(BaseHTTPRequestHandler):
    protocol_version="HTTP/1.1"
    def log_message(self,*a): pass
    def do_GET(self): self.handle_req("GET")
    def do_POST(self): self.handle_req("POST")
    def do_PUT(self): self.handle_req("PUT")
    def do_DELETE(self): self.handle_req("DELETE")
    def do_PATCH(self): self.handle_req("PATCH")

    def send_json(self,status,obj):
        if status==204:
            self.send_response(204); self.send_header("Content-Length","0"); self.end_headers(); return
        data=json.dumps(obj).encode()
        self.send_response(status); self.send_header("Content-Type","application/json"); self.send_header("Content-Length",str(len(data))); self.end_headers(); self.wfile.write(data)

    def handle_req(self,method):
        with LOCK:
            try:
                self.route(method)
            except ApiError as e:
                # persist if state marked dirty? errors that are stored handled inside; save conservatively if changed? save only if mutation flag
                if getattr(self,"_dirty",False):
                    try: save()
                    except Exception: pass
                self.send_json(e.status,{"error":{"code":e.code,"message":e.msg}})
            except BrokenPipeError: pass
            except Exception as e:
                self.send_json(500,{"error":{"code":"internal","message":str(e)}})

    def read_body(self):
        ln=int(self.headers.get("Content-Length") or 0)
        raw=self.rfile.read(ln) if ln>0 else b""
        if not raw: return None,raw
        try: return json.loads(raw.decode()),raw
        except Exception: raise err_validation("malformed")

    def auth(self, allowed):
        # allowed: set of kinds; team allowed handled
        hdr=self.headers.get("Authorization") or ""
        if not hdr.startswith("Bearer "): raise ApiError(401,"unauthenticated","unauthenticated")
        tok=hdr[7:]
        c=caller_for(tok)
        if c is None: raise ApiError(401,"unauthenticated","unauthenticated")
        if c["kind"] not in allowed: raise ApiError(403,"forbidden","forbidden")
        return c,tok

    # idempotency wrapper: body already validated by caller before? We'll handle inside each endpoint manually using helpers
    def idem_check(self, caller, path):
        key=self.headers.get("Idempotency-Key")
        if key is None or not (1<=len(key)<=200): raise err_validation("idempotency-key")
        ck=caller_key(caller)+"|"+key
        rec=STATE["idempotency"].get(ck)
        if rec:
            canon=json.dumps(self._body,sort_keys=True)
            if rec["path"]!=path or rec["body"]!=canon:
                raise ApiError(409,"idempotency_key_reuse","idempotency_key_reuse")
            # return stored response, mark special
            raise _Stored(rec["status"], rec["response"])
        return ck

    def idem_store(self, ck, status, obj):
        if ck:
            STATE["idempotency"][ck]={"path":self._path,"body":json.dumps(self._body,sort_keys=True),"status":status,"response":obj}
            self._dirty=True

    def route(self,method):
        parsed=urlparse(self.path)
        path=parsed.path
        self._path=path
        query={k:v[0] for k,v in parse_qs(parsed.query).items()}
        parts=[unquote(p) for p in path.strip("/").split("/") if p!=""] if path!="/" else []

        # health
        if method=="GET" and path=="/health":
            self.send_json(200,{"status":"ok"}); return
        if method=="GET" and path=="/dashboard":
            data=DASHBOARD_HTML.encode(); self.send_response(200); self.send_header("Content-Type","text/html; charset=utf-8"); self.send_header("Content-Length",str(len(data))); self.end_headers(); self.wfile.write(data); return

        # test endpoints
        if parts[:1]==["_test"] and len(parts)==2:
            if method=="POST" and parts[1]=="reset":
                body,_=self.read_body(); self._body=body
                self.do_reset(body); return
            if method=="GET" and parts[1]=="export":
                obj={"format":"exposure-stage4-v1","state":STATE}
                self.send_json(200,obj); return
            if method=="POST" and parts[1]=="import":
                body,_=self.read_body(); self.do_import(body); return
            raise err_notfound()

        # All other routes: determine allowed kinds first (forbidden before path/body)
        # Map route
        route=None; allowed=set(); path_id=None
        if method=="POST" and parts==["tokens"]: route="tokens"; allowed={"ops"}
        elif method=="POST" and parts==["releases"]: route="releases"; allowed={"feed"}
        elif method=="POST" and parts==["advisories"]: route="advisories_post"; allowed={"feed"}
        elif method=="GET" and len(parts)==2 and parts[0]=="advisories": route="advisory_get"; allowed={"ops"}; path_id=parts[1]
        elif method=="POST" and len(parts)==3 and parts[0]=="advisories" and parts[2]=="exploited": route="exploited"; allowed={"feed"}; path_id=parts[1]
        elif method=="POST" and len(parts)==3 and parts[0]=="advisories" and parts[2]=="amendments": route="amendments"; allowed={"feed"}; path_id=parts[1]
        elif method=="POST" and len(parts)==3 and parts[0]=="advisories" and parts[2]=="withdrawal": route="withdrawal"; allowed={"feed"}; path_id=parts[1]
        elif method=="POST" and len(parts)==3 and parts[0]=="deployments" and parts[2]=="scans": route="scans"; allowed={"scanner"}; path_id=parts[1]
        elif method=="GET" and len(parts)==2 and parts[0]=="deployments": route="dep_get"; allowed={"team","ops"}; path_id=parts[1]
        elif method=="POST" and len(parts)==3 and parts[0]=="deployments" and parts[2]=="changes": route="changes"; allowed={"ops"}; path_id=parts[1]
        elif method=="GET" and parts==["exposures"]: route="exposures"; allowed={"team","ops"}
        elif method=="POST" and parts==["plans"]: route="plans"; allowed={"ops"}
        elif method=="GET" and parts==["summary"]: route="summary"; allowed={"ops"}
        elif method=="POST" and parts==["yanks"]: route="yanks"; allowed={"feed"}
        elif method=="POST" and parts==["freezes"]: route="freezes"; allowed={"team","ops"}
        elif method=="POST" and parts==["acceptances"]: route="acceptances"; allowed={"team","ops"}
        else:
            # unknown route: if no auth? Return 404. Spec: unknown id in path 404. For unknown paths likely 404.
            raise err_notfound()

        caller,tok=self.auth(allowed)

        # path id existence (before body) - read body later but need consume? For errors, we read body first raw to avoid connection issues but validation order: path before body validation. Reading raw is fine.
        raw_body=None; body=None
        if method=="POST":
            body,raw=self.read_body(); self._body=body
        else:
            self._body=None

        # path checks
        dep=None; adv=None
        if route in ("dep_get","scans","changes"):
            dep=STATE["deployments"].get(path_id)
            if dep is None: raise err_notfound()
            if caller["kind"]=="team" and dep["team_id"]!=caller["team_id"]: raise err_notfound()
        if route in ("advisory_get","exploited","amendments","withdrawal"):
            adv=STATE["advisories"].get(path_id)
            if adv is None: raise err_notfound()
        if route=="exposures" and "deployment_id" in query:
            d=STATE["deployments"].get(query["deployment_id"])
            if d is None: raise err_notfound()
            if caller["kind"]=="team" and d["team_id"]!=caller["team_id"]: raise err_notfound()

        # dispatch; each POST handler does body validation, idem check, stale, state; stored response handling
        try:
            status,obj = self.dispatch(route,caller,body,query,dep,adv,path_id)
        except ApiError as e:
            # store refusal if idem key was already checked (ck attached)
            ck=getattr(self,"_idem_ck",None)
            if ck and route in IDEM_ROUTES:
                obj={"error":{"code":e.code,"message":e.msg}}
                self.idem_store(ck,e.status,obj)
                save()
            raise
        except _Stored as s:
            self.send_json(s.status,s.response); return
        # success: save before send if dirty/mutation
        if self._dirty or status in (200,201) and route in IDEM_ROUTES:
            save()
        # for mutations without idem? none
        self.send_json(status,obj)

    def dispatch(self,route,caller,body,query,dep,adv,path_id):
        self._idem_ck=None; self._dirty=False
        if route=="tokens": return self.h_tokens(caller,body)
        if route=="releases": return self.h_releases(caller,body)
        if route=="advisories_post": return self.h_advisory_post(caller,body)
        if route=="advisory_get": return 200,{"advisory":adv_view(adv)}
        if route=="exploited": return self.h_exploited(caller,body,adv)
        if route=="amendments": return self.h_amendments(caller,body,adv)
        if route=="withdrawal": return self.h_withdrawal(caller,body,adv)
        if route=="acceptances": return self.h_acceptances(caller,body)
        if route=="scans": return self.h_scans(caller,body,dep)
        if route=="dep_get":
            if set(query)-{"as_of"}: raise err_validation()
            ao=parse_as_of(query)
            return 200,{"deployment":dep_view(dep,ao)}
        if route=="changes": return self.h_changes(caller,body,dep)
        if route=="exposures": return self.h_exposures(caller,query)
        if route=="plans": return self.h_plans(caller,body)
        if route=="summary": return self.h_summary(query)
        if route=="yanks": return self.h_yanks(caller,body)
        if route=="freezes": return self.h_freezes(caller,body)
        raise err_notfound()

    def begin_idem(self,caller):
        ck=self.idem_check(caller,self._path)
        self._idem_ck=ck
        return ck

    # handlers: validate body, then begin_idem, then stale, then state
    def h_tokens(self,caller,body):
        # validation
        if not isinstance(body,dict): raise err_validation()
        allowed={"team_id","token","day","role","feed","scanner"}
        if set(body)-allowed: raise err_validation()
        for k in ("token","day"):
            if k not in body: raise err_validation()
        if not isinstance(body["token"],str) or body["token"]=="": raise err_validation()
        check_day(body)
        selectors=[k for k in ("role","feed","scanner") if k in body]
        # exactly one selector OR team_id alone
        kind=None; team_id=body.get("team_id")
        if len(selectors)>1: raise err_validation()
        if selectors:
            s=selectors[0]
            if s=="role":
                if body["role"] not in ("feed","scanner","team"): raise err_validation()
                kind=body["role"]
            elif s=="feed":
                if body["feed"] is not True: raise err_validation()
                kind="feed"
            else:
                if body["scanner"] is not True: raise err_validation()
                kind="scanner"
            if kind=="team":
                if not isinstance(team_id,str) or not ID_RE.match(team_id): raise err_validation()
            # feed/scanner may carry team_id only if it names a real team (checked below, 404 if unknown)
        else:
            # team_id alone implies team
            if team_id is None: raise err_validation()
            if not isinstance(team_id,str) or not ID_RE.match(team_id): raise err_validation()
            kind="team"
        if "team_id" in body and (not isinstance(team_id,str) or not ID_RE.match(team_id)): raise err_validation()
        ck=self.begin_idem(caller)
        day=body["day"]; check_stale(day)
        if team_id is not None and team_id not in STATE["teams"]: raise err_notfound()
        if body["token"] in STATE["token_history"]: raise err_conflict("token_taken")
        # apply
        old=None
        if kind=="team":
            old_tok=STATE["teams"][team_id].get("token")
            # remove old mapping
            if old_tok and old_tok in STATE["tokens"]: del STATE["tokens"][old_tok]
            STATE["teams"][team_id]["token"]=body["token"]
            STATE["tokens"][body["token"]]={"kind":"team","team_id":team_id}
            resp_team=team_id
        else:
            old_tok=STATE["roles"].get(kind)
            if old_tok and old_tok in STATE["tokens"]: del STATE["tokens"][old_tok]
            STATE["roles"][kind]=body["token"]
            STATE["tokens"][body["token"]]={"kind":kind,"team_id":None}
            resp_team=None
        STATE["token_history"].append(body["token"])
        accept_day(day); self._dirty=True
        # response format: spec example for team {"token":{"team_id":"t1","day":12}}
        if kind=="team": obj={"token":{"team_id":resp_team,"day":day}}
        elif kind=="feed": obj={"token":{"feed":True,"day":day}}
        else: obj={"token":{"scanner":True,"day":day}}
        self.idem_store(ck,200,obj)
        return 200,obj

    def h_releases(self,caller,body):
        check_obj(body,["package","version","day"],["ecosystem","requires"])
        eco=check_eco_value(body.get("ecosystem","plain"))
        if not isinstance(body["package"],str) or not PKG_RE.match(body["package"]): raise err_validation()
        if not valid_version(body["version"],eco): raise err_validation()
        check_day(body)
        reqs=body.get("requires",[])
        if not isinstance(reqs,list) or len(reqs)>10: raise err_validation()
        seen=set()
        for rq in reqs:
            check_obj(rq,["package","range"])
            if not isinstance(rq["package"],str) or not PKG_RE.match(rq["package"]): raise err_validation()
            if rq["package"]==body["package"]: raise err_validation()
            if rq["package"] in seen: raise err_validation()
            seen.add(rq["package"])
            check_obj(rq["range"],["introduced","fixed"])
            for k in ("introduced","fixed"):
                if rq["range"][k] is not None and not valid_version(rq["range"][k],eco): raise err_validation()
            if rq["range"]["introduced"] is not None and rq["range"]["fixed"] is not None and not (version_cmp(eco,rq["range"]["introduced"],rq["range"]["fixed"])<0): raise err_validation()
        ck=self.begin_idem(caller); check_stale(body["day"])
        if find_release(eco,body["package"],body["version"]) is not None: raise err_conflict("already_released")
        key=eco+"|"+body["package"]+"|"+body["version"]
        reqs_clean=[{"package":rq["package"],"range":copy.deepcopy(rq["range"])} for rq in reqs]
        next_seq(body["day"])
        STATE["releases"][key]={"ecosystem":eco,"package":body["package"],"version":body["version"],"day":body["day"],"requires":reqs_clean}
        accept_day(body["day"]); self._dirty=True
        obj={"release":{"ecosystem":eco,"package":body["package"],"version":body["version"],"day":body["day"],"requires":copy.deepcopy(reqs_clean)}}
        self.idem_store(ck,201,obj); return 201,obj

    def h_yanks(self,caller,body):
        check_obj(body,["package","version","day"],["ecosystem"])
        eco=check_eco_value(body.get("ecosystem","plain"))
        if not isinstance(body["package"],str) or not PKG_RE.match(body["package"]): raise err_validation()
        if not valid_version(body["version"],eco): raise err_validation()
        check_day(body)
        ck=self.begin_idem(caller); check_stale(body["day"])
        rel=find_release(eco,body["package"],body["version"])
        if rel is None: raise err_conflict("unknown_release")
        if is_yanked(eco,body["package"],rel["version"]): raise err_conflict("already_yanked")
        yank={"ecosystem":eco,"package":body["package"],"version":rel["version"],"day":body["day"]}
        STATE.setdefault("yanks",{})[eco+"|"+body["package"]+"|"+rel["version"]]=yank
        accept_day(body["day"]); self._dirty=True
        obj={"yank":yank}; self.idem_store(ck,200,obj); return 200,obj

    def h_freezes(self,caller,body):
        check_obj(body,["deployment_id","from","until","day"])
        if not isinstance(body["deployment_id"],str) or not ID_RE.match(body["deployment_id"]): raise err_validation()
        for k in ("from","until","day"):
            if not is_int(body[k]) or body[k]<0: raise err_validation()
        if body["from"]<body["day"] or body["until"]<body["from"]: raise err_validation()
        ck=self.begin_idem(caller); check_stale(body["day"])
        dep=STATE["deployments"].get(body["deployment_id"])
        if dep is None: raise err_notfound()
        if caller["kind"]=="team" and dep["team_id"]!=caller["team_id"]: raise err_notfound()
        fr={"deployment_id":body["deployment_id"],"from":body["from"],"until":body["until"],"day":body["day"]}
        STATE.setdefault("freezes",[]).append(fr)
        accept_day(body["day"]); self._dirty=True
        obj={"freeze":fr}; self.idem_store(ck,201,obj); return 201,obj

    def h_advisory_post(self,caller,body):
        check_obj(body,["advisory_id","package","ranges","severity","likelihood","day"],["ecosystem"])
        eco=check_eco_value(body.get("ecosystem","plain"))
        if not isinstance(body["advisory_id"],str) or not ID_RE.match(body["advisory_id"]): raise err_validation()
        if not isinstance(body["package"],str) or not PKG_RE.match(body["package"]): raise err_validation()
        if not is_int(body["severity"]) or not (0<=body["severity"]<=100): raise err_validation()
        if not is_int(body["likelihood"]) or not (0<=body["likelihood"]<=1000): raise err_validation()
        check_day(body)
        ranges=body["ranges"]
        if not isinstance(ranges,list) or not (1<=len(ranges)<=10): raise err_validation()
        for r in ranges:
            check_obj(r,["introduced","fixed"])
            for k in ("introduced","fixed"):
                if r[k] is not None and not valid_version(r[k],eco): raise err_validation()
            if r["introduced"] is not None and r["fixed"] is not None and not (version_cmp(eco,r["introduced"],r["fixed"])<0): raise err_validation()
        ck=self.begin_idem(caller); check_stale(body["day"])
        if body["advisory_id"] in STATE["advisories"]: raise err_conflict("already_exists")
        sq=next_seq(body["day"])
        adv={"advisory_id":body["advisory_id"],"ecosystem":eco,"package":body["package"],"ranges":copy.deepcopy(ranges),"severity":body["severity"],"likelihood":body["likelihood"],"published_day":body["day"],"exploited_day":None,"amended_day":None,"withdrawn_day":None,"amendment_history":[],"orig_ranges":copy.deepcopy(ranges),"orig_severity":body["severity"],"publish_seq":sq,"withdraw_seq":None,"exploited_seq":None}
        STATE["advisories"][body["advisory_id"]]=adv
        recompute_exposures(body["day"])
        accept_day(body["day"]); self._dirty=True
        obj={"advisory":adv_view(adv)}; self.idem_store(ck,201,obj); return 201,obj

    def h_exploited(self,caller,body,adv):
        check_obj(body,["day"],["since"]); check_day(body)
        since=body.get("since", body["day"])
        if not is_int(since) or since<0 or since>body["day"]: raise err_validation("since")
        ck=self.begin_idem(caller); check_stale(body["day"])
        if adv.get("withdrawn_day") is not None: raise err_conflict("withdrawn")
        if adv["exploited_day"] is not None: raise err_conflict("already_exploited")
        if since<adv["published_day"]: raise err_conflict("before_publication")
        sq=next_seq(body["day"])
        adv["exploited_day"]=since; adv["exploited_seq"]=sq; accept_day(body["day"]); self._dirty=True
        obj={"advisory":adv_view(adv)}; self.idem_store(ck,200,obj); return 200,obj

    def _validate_ranges(self,ranges,eco):
        if not isinstance(ranges,list) or not (1<=len(ranges)<=10): raise err_validation()
        for r in ranges:
            check_obj(r,["introduced","fixed"])
            for k in ("introduced","fixed"):
                if r[k] is not None and not valid_version(r[k],eco): raise err_validation()
            if r["introduced"] is not None and r["fixed"] is not None and not (version_cmp(eco,r["introduced"],r["fixed"])<0): raise err_validation()

    def h_amendments(self,caller,body,adv):
        check_obj(body,["day"],["ranges","severity"]); check_day(body)
        if "ranges" not in body and "severity" not in body: raise err_validation()
        eco=adv.get("ecosystem","plain")
        if "ranges" in body: self._validate_ranges(body["ranges"],eco)
        if "severity" in body and (not is_int(body["severity"]) or not (0<=body["severity"]<=100)): raise err_validation()
        ck=self.begin_idem(caller); check_stale(body["day"])
        if adv.get("withdrawn_day") is not None: raise err_conflict("withdrawn")
        sq=next_seq(body["day"])
        if "ranges" in body: adv["ranges"]=copy.deepcopy(body["ranges"])
        if "severity" in body: adv["severity"]=body["severity"]
        adv["amended_day"]=body["day"]
        adv.setdefault("amendment_history",[]).append({"day":body["day"],"seq":sq,"ranges":copy.deepcopy(adv["ranges"]),"severity":adv["severity"]})
        recompute_exposures(body["day"])
        accept_day(body["day"]); self._dirty=True
        obj={"advisory":adv_view(adv)}; self.idem_store(ck,200,obj); return 200,obj

    def h_withdrawal(self,caller,body,adv):
        check_obj(body,["day"]); check_day(body)
        ck=self.begin_idem(caller); check_stale(body["day"])
        if adv.get("withdrawn_day") is not None: raise err_conflict("withdrawn")
        sq=next_seq(body["day"])
        adv["withdrawn_day"]=body["day"]; adv["withdraw_seq"]=sq
        recompute_exposures(body["day"])
        accept_day(body["day"]); self._dirty=True
        obj={"advisory":adv_view(adv)}; self.idem_store(ck,200,obj); return 200,obj

    def h_acceptances(self,caller,body):
        check_obj(body,["deployment_id","advisory_id","until","day"])
        if not isinstance(body["deployment_id"],str) or not ID_RE.match(body["deployment_id"]): raise err_validation()
        if not isinstance(body["advisory_id"],str) or not ID_RE.match(body["advisory_id"]): raise err_validation()
        for k in ("until","day"):
            if not is_int(body[k]) or body[k]<0: raise err_validation()
        if body["until"]<body["day"]: raise err_validation()
        ck=self.begin_idem(caller); check_stale(body["day"])
        dep=STATE["deployments"].get(body["deployment_id"])
        if dep is None: raise err_notfound()
        if caller["kind"]=="team" and dep["team_id"]!=caller["team_id"]: raise err_notfound()
        open_ids={e["advisory_id"] for e in exposures_at(STATE["highest_day"] if STATE["highest_day"]>=body["day"] else body["day"]) if e["deployment_id"]==body["deployment_id"]}
        # open now: use current highest (body day >= highest by stale check, so exposures_at(body day) == open now set pre-accept)
        if body["advisory_id"] not in open_ids: raise err_conflict("not_exposed")
        sq=next_seq(body["day"])
        acc={"deployment_id":body["deployment_id"],"advisory_id":body["advisory_id"],"from":body["day"],"until":body["until"],"seq":sq}
        STATE.setdefault("acceptances",[]).append(acc)
        accept_day(body["day"]); self._dirty=True
        obj={"acceptance":{"deployment_id":acc["deployment_id"],"advisory_id":acc["advisory_id"],"from":acc["from"],"until":acc["until"]}}
        self.idem_store(ck,201,obj); return 201,obj

    def h_scans(self,caller,body,dep):
        check_obj(body,["day","packages"]); check_day(body)
        pkgs=body["packages"]
        if not isinstance(pkgs,list): raise err_validation()
        seen=set()
        for p in pkgs:
            check_obj(p,["package","version"],["ecosystem"])
            eco=check_eco_value(p.get("ecosystem","plain")); p["_eco"]=eco
            if not isinstance(p["package"],str) or not PKG_RE.match(p["package"]): raise err_validation()
            if not valid_version(p["version"],eco): raise err_validation()
            if (eco,p["package"]) in seen: raise err_validation()
            seen.add((eco,p["package"]))
        ck=self.begin_idem(caller)
        # late scan rule
        if body["day"] < STATE["highest_day"]-14 or body["day"] < STATE.get("import_floor",0): raise err_stale()
        for p in pkgs:
            if find_release(p["_eco"],p["package"],p["version"]) is None: raise err_conflict("unknown_release")
        sq=next_seq(body["day"])
        newpkgs=[{"ecosystem":p["_eco"],"package":p["package"],"version":p["version"]} for p in pkgs]
        dep.setdefault("scan_history",[]).append({"day":body["day"],"seq":sq,"packages":copy.deepcopy(newpkgs)})
        # current packages = last scan by (day,seq)
        latest=sorted(dep["scan_history"], key=lambda h:(h["day"],h.get("seq",0)))[-1]
        dep["packages"]=copy.deepcopy(latest["packages"])
        dep["last_scan_day"]=max(x["day"] for x in dep["scan_history"])
        recompute_exposures(body["day"] if body["day"]>STATE["highest_day"] else STATE["highest_day"])
        accept_day(body["day"]); self._dirty=True
        obj={"deployment":dep_view(dep)}; self.idem_store(ck,200,obj); return 200,obj

    def h_changes(self,caller,body,dep):
        if not isinstance(body,dict): raise err_validation()
        if set(body)-{"day","criticality","windows"}: raise err_validation()
        if "day" not in body: raise err_validation()
        check_day(body)
        if "criticality" not in body and "windows" not in body: raise err_validation()
        if "criticality" in body: validate_crit(body["criticality"])
        if "windows" in body: validate_windows(body["windows"])
        ck=self.begin_idem(caller); check_stale(body["day"])
        if "criticality" in body: dep["criticality"]=body["criticality"]
        if "windows" in body: dep["windows"]=sorted(body["windows"])
        dep.setdefault("change_history",[]).append({"day":body["day"],"seq":next_seq(body["day"]),"criticality":dep["criticality"],"windows":sorted(dep["windows"])})
        accept_day(body["day"]); self._dirty=True
        obj={"deployment":dep_view(dep)}; self.idem_store(ck,200,obj); return 200,obj

    def h_exposures(self,caller,query):
        if set(query)-{"deployment_id","limit","after","ecosystem","as_of","known"}: raise err_validation()
        if "ecosystem" in query and query["ecosystem"] not in ECOSYSTEMS: raise err_validation()
        limit=100
        if "limit" in query:
            s=query["limit"]
            if not re.match(r'^-?[0-9]+$',s): raise err_validation()
            limit=int(s)
            if not (1<=limit<=500): raise err_validation()
        after=None
        if "after" in query:
            parts=query["after"].split("/")
            if len(parts)!=2 or not all(ID_RE.match(p) for p in parts): raise err_validation()
            after=tuple(parts)
        ao=parse_as_of(query)
        cutoff=parse_known(query, ao)
        if ao is not None:
            items=[]
            for e in exposures_at(ao, cutoff):
                if caller["kind"]=="team":
                    d=STATE["deployments"].get(e["deployment_id"])
                    if not d or d["team_id"]!=caller["team_id"]: continue
                if "deployment_id" in query and e["deployment_id"]!=query["deployment_id"]: continue
                if "ecosystem" in query and e.get("ecosystem","plain")!=query["ecosystem"]: continue
                items.append({k:v for k,v in e.items() if not k.startswith("_")})
            if after: items=[e for e in items if (e["deployment_id"],e["advisory_id"])>after]
            has_more=len(items)>limit
            return 200,{"exposures":items[:limit],"has_more":has_more}
        items=[]
        for e in exposures_at(STATE["highest_day"]):
            if caller["kind"]=="team":
                d=STATE["deployments"].get(e["deployment_id"])
                if not d or d["team_id"]!=caller["team_id"]: continue
            if "deployment_id" in query and e["deployment_id"]!=query["deployment_id"]: continue
            if "ecosystem" in query and e.get("ecosystem","plain")!=query["ecosystem"]: continue
            items.append(e)
        items.sort(key=lambda e:(e["deployment_id"],e["advisory_id"]))
        if after:
            items=[e for e in items if (e["deployment_id"],e["advisory_id"])>after]
        has_more=len(items)>limit
        page=items[:limit]
        return 200,{"exposures":[exposure_view(e) for e in page],"has_more":has_more}

    def h_plans(self,caller,body):
        check_obj(body,["day","slots"]); check_day(body)
        if not is_int(body["slots"]) or not (0<=body["slots"]<=1000): raise err_validation()
        ck=self.begin_idem(caller); check_stale(body["day"])
        day=body["day"]
        if str(day) in STATE["plans"]: raise err_conflict("already_planned")
        maxslots=body["slots"]
        _cur=exposures_at(day)
        open_exp=sorted([e for e in _cur if accepted_until(e["deployment_id"],e["advisory_id"],day) is None], key=lambda e: (-weight(e,day), e["deployment_id"], e["advisory_id"]))
        selected=[]; used_dep_pkg=set()
        def slots_of(items):
            slots=[]; plains=0
            for u in items:
                if u["ecosystem"]=="plain": plains+=1
                else:
                    if not any(s[0]==u["ecosystem"] and s[1]==u["package"] and version_eq(u["ecosystem"],s[2],u["version"]) for s in slots):
                        slots.append((u["ecosystem"],u["package"],u["version"]))
            return plains+len(slots)
        def used_slots_count(extra=None):
            return slots_of(list(selected)+([extra] if isinstance(extra,dict) else list(extra or [])))
        def run_map(dep, ups):
            m={(pp.get("ecosystem","plain"),pp["package"]):pp["version"] for pp in dep["packages"]}
            for u in ups: m[(u["ecosystem"],u["package"])]=u["version"]
            return m
        def rule3_ok(dep, ups_all):
            # ups_all: all upgrades for this dep in plan (existing + candidate set)
            m=run_map(dep, ups_all)
            upgraded={(u["ecosystem"],u["package"]) for u in ups_all}
            # every requirement of an upgraded package holds
            for u in ups_all:
                eco=u["ecosystem"]
                for rq in release_requires(eco,u["package"],u["version"]):
                    tk=(eco,rq["package"])
                    if tk not in m: return False
                    if not in_range(m[tk], rq["range"], eco): return False
            # every requirement on an upgraded package holds
            for (eco,pkg),ver in m.items():
                for rq in release_requires(eco,pkg,ver):
                    if (eco,rq["package"]) in upgraded:
                        tk=(eco,rq["package"])
                        if tk not in m: return False
                        if not in_range(m[tk], rq["range"], eco): return False
            return True
        def dep_ups(did): return [u for u in selected if u["deployment_id"]==did]
        def candidates(dep, eco, pkg, adv=None):
            pkgs={(pp.get("ecosystem","plain"),pp["package"]):pp["version"] for pp in dep["packages"]}
            if (eco,pkg) not in pkgs: return []
            cur=pkgs[(eco,pkg)]; out=[]
            for r in STATE["releases"].values():
                if r.get("ecosystem","plain")!=eco or r["package"]!=pkg: continue
                if version_cmp(eco,r["version"],cur)<=0: continue
                if is_yanked(eco,pkg,r["version"]): continue
                if adv is not None and any(in_range(r["version"],rr,eco) for rr in adv["ranges"]): continue
                out.append(r["version"])
            return sort_versions(eco,out)
        def eligible_exp(e):
            dep=STATE["deployments"].get(e["deployment_id"])
            if dep is None: return None
            if day%7 not in dep["windows"]: return None
            if is_frozen(dep["deployment_id"],day): return None
            return dep
        # single-upgrade walk, rewalk when added
        import itertools
        while True:
            added=False
            for e in open_exp:
                dep=eligible_exp(e)
                if dep is None: continue
                adv=STATE["advisories"][e["advisory_id"]]; eco=adv.get("ecosystem","plain"); pkg=adv["package"]
                if (dep["deployment_id"],eco,pkg) in used_dep_pkg: continue
                # already closed by existing upgrade for another package? pkg not upgraded, so no
                cands=candidates(dep,eco,pkg,adv)
                for cand in cands:
                    up={"deployment_id":dep["deployment_id"],"ecosystem":eco,"package":pkg,"version":cand}
                    if used_slots_count(up)>maxslots: continue
                    if not rule3_ok(dep, dep_ups(dep["deployment_id"])+[up]): continue
                    selected.append(up); used_dep_pkg.add((dep["deployment_id"],eco,pkg)); added=True; break
                if added: break
            if not added: break
        # fewest-upgrade closing set phase
        def exposure_closed_by(e, extra_ups):
            dep=STATE["deployments"][e["deployment_id"]]
            eco=e.get("ecosystem","plain"); adv=STATE["advisories"][e["advisory_id"]]
            m=run_map(dep, dep_ups(dep["deployment_id"])+list(extra_ups))
            if (eco,adv["package"]) not in m: return False
            return not any(in_range(m[(eco,adv["package"])],rr,eco) for rr in adv["ranges"])
        def find_set(e):
            dep=eligible_exp(e)
            if dep is None: return None
            adv=STATE["advisories"][e["advisory_id"]]; eco_t=adv.get("ecosystem","plain"); pkg_t=adv["package"]
            if exposure_closed_by(e,[]): return None
            # relevant packages: exposure pkg first, then packages currently requiring it, then others
            avail=[]
            for pp in dep["packages"]:
                k=(pp.get("ecosystem","plain"),pp["package"])
                if k in used_dep_pkg and False: pass
                if (dep["deployment_id"],k[0],k[1]) in used_dep_pkg: continue
                avail.append(k)
            def relevance(k):
                eco,pkg=k
                if k==(eco_t,pkg_t): return 0
                reqs=release_requires(eco,pkg, {(p.get("ecosystem","plain"),p["package"]):p["version"] for p in dep["packages"]}[(eco,pkg)])
                if any(rq["package"]==pkg_t and rqEco(eco,rq,pkg)==eco_t for rq in reqs): return 1
                # required by target candidates or by requirers handled generically later
                return 2
            def rqEco(eco,rq,pkg): return eco
            avail.sort(key=lambda k:(relevance(k),k[0],k[1]))
            # limit versions per pkg to keep search bounded, sorted ascending
            candmap={}
            for k in avail:
                adv_arg=adv if k==(eco_t,pkg_t) else None
                cs=candidates(dep,k[0],k[1],adv_arg)
                if cs: candmap[k]=cs
            avail=[k for k in avail if k in candmap]
            attempts=[0]
            maxsize=min(len(avail), maxslots if maxslots>0 else 0, 6)
            # also need at most remaining upgrade count; size search 1.. 
            for size in range(1, maxsize+1):
                for combo in itertools.combinations(avail,size):
                    for vers in itertools.product(*[candmap[k] for k in combo]):
                        attempts[0]+=1
                        if attempts[0]>30000: return None
                        ups=[{"deployment_id":dep["deployment_id"],"ecosystem":k[0],"package":k[1],"version":v} for k,v in zip(combo,vers)]
                        if used_slots_count(ups)>maxslots: continue
                        if not rule3_ok(dep, dep_ups(dep["deployment_id"])+ups): continue
                        if exposure_closed_by(e,ups): return ups
                # if size combos exhausted continue
            return None
        while True:
            found=None
            for e in open_exp:
                if eligible_exp(e) is None: continue
                adv=STATE["advisories"][e["advisory_id"]]
                # skip if pkg already upgraded and not closed (cannot change) handled in find_set
                ups=find_set(e)
                if ups:
                    found=ups; break
            if not found: break
            for up in found:
                selected.append(up); used_dep_pkg.add((up["deployment_id"],up["ecosystem"],up["package"]))
            # after adding a set, re-run single walk
            while True:
                added=False
                for e in open_exp:
                    dep=eligible_exp(e)
                    if dep is None: continue
                    adv=STATE["advisories"][e["advisory_id"]]; eco=adv.get("ecosystem","plain"); pkg=adv["package"]
                    if (dep["deployment_id"],eco,pkg) in used_dep_pkg: continue
                    if exposure_closed_by(e,[]): continue
                    for cand in candidates(dep,eco,pkg,adv):
                        up={"deployment_id":dep["deployment_id"],"ecosystem":eco,"package":pkg,"version":cand}
                        if used_slots_count(up)>maxslots: continue
                        if not rule3_ok(dep, dep_ups(dep["deployment_id"])+[up]): continue
                        selected.append(up); used_dep_pkg.add((dep["deployment_id"],eco,pkg)); added=True; break
                    if added: break
                if not added: break
        selected_sorted=sorted(selected,key=lambda x:(x["deployment_id"],x["ecosystem"],x["package"]))
        plan={"day":day,"slots":body["slots"],"upgrades":selected_sorted}
        STATE["plans"][str(day)]=copy.deepcopy(plan)
        next_seq(day)
        accept_day(day); self._dirty=True
        obj={"plan":plan}; self.idem_store(ck,201,obj); return 201,obj

    def h_summary(self,query=None):
        query=query or {}
        if set(query)-{"as_of","known"}: raise err_validation()
        ao=parse_as_of(query)
        cutoff=parse_known(query, ao)
        if ao is not None:
            exps=exposures_at(ao, cutoff)
            risk=0
            for e in exps:
                crit,_w,_p,_l=dep_at(STATE["deployments"][e["deployment_id"]],ao,cutoff)
                risk+=weight_at(e,ao,crit)
            return 200,{"day":ao,"open_exposures":len(exps),"overdue":sum(1 for e in exps if e["overdue"]),
                        "exploited_open":sum(1 for e in exps if e["exploited"]),"risk":risk}
        exps=exposures_at(STATE["highest_day"])
        day=STATE["highest_day"]
        return 200,{"day":day,"open_exposures":len(exps),"overdue":sum(1 for e in exps if e["overdue"]),
                    "exploited_open":sum(1 for e in exps if e["exploited"]),
                    "risk":sum(weight(e,day) for e in exps)}

    def do_reset(self,body):
        global STATE
        # validate fully before replacing
        if not isinstance(body,dict): raise err_validation()
        if set(body)-{"teams","deployments","feed_token","scanner_token","ops_token"}: raise err_validation()
        for k in ("teams","deployments","feed_token","scanner_token","ops_token"):
            if k not in body: raise err_validation()
        teams=body["teams"]; deps=body["deployments"]
        if not isinstance(teams,list) or not isinstance(deps,list): raise err_validation()
        all_tokens=[]
        team_map={}
        for t in teams:
            check_obj(t,["team_id","token"])
            if not isinstance(t["team_id"],str) or not ID_RE.match(t["team_id"]): raise err_validation()
            if not isinstance(t["token"],str) or t["token"]=="": raise err_validation()
            if t["team_id"] in team_map: raise err_validation()
            team_map[t["team_id"]]={"team_id":t["team_id"],"token":t["token"]}
            all_tokens.append(t["token"])
        for k in ("feed_token","scanner_token","ops_token"):
            if not isinstance(body[k],str) or body[k]=="": raise err_validation()
            all_tokens.append(body[k])
        if len(all_tokens)!=len(set(all_tokens)): raise err_validation()
        dep_map={}
        for d in deps:
            check_obj(d,["deployment_id","team_id","criticality","windows"])
            if not isinstance(d["deployment_id"],str) or not ID_RE.match(d["deployment_id"]): raise err_validation()
            if d["deployment_id"] in dep_map: raise err_validation()
            if not isinstance(d["team_id"],str) or d["team_id"] not in team_map: raise err_validation()
            validate_crit(d["criticality"]); validate_windows(d["windows"])
            dep_map[d["deployment_id"]]={"deployment_id":d["deployment_id"],"team_id":d["team_id"],"criticality":d["criticality"],"windows":sorted(d["windows"]),"packages":[],"last_scan_day":None,"initial_criticality":d["criticality"],"initial_windows":sorted(d["windows"]),"scan_history":[],"change_history":[]}
        ns=default_state(); ns["initialized"]=True; ns["teams"]=team_map; ns["deployments"]=dep_map
        ns["roles"]={"feed":body["feed_token"],"scanner":body["scanner_token"],"ops":body["ops_token"]}
        tokens={}
        tokens[body["feed_token"]]={"kind":"feed","team_id":None}
        tokens[body["scanner_token"]]={"kind":"scanner","team_id":None}
        tokens[body["ops_token"]]={"kind":"ops","team_id":None}
        for tid,t in team_map.items(): tokens[t["token"]]={"kind":"team","team_id":tid}
        ns["tokens"]=tokens; ns["token_history"]=list(all_tokens)
        STATE=ns; save()
        self.send_json(204,None)

    def do_import(self,body):
        global STATE
        if not isinstance(body,dict) or body.get("format") not in ("exposure-stage1-v1","exposure-stage2-v1","exposure-stage3-v1","exposure-stage4-v1") or not isinstance(body.get("state"),dict): raise err_validation()
        st=copy.deepcopy(body["state"])
        required={"initialized","highest_day","teams","deployments","releases","advisories","tokens","token_history","roles","exposures_open","plans","idempotency"}
        if body["format"]=="exposure-stage1-v1":
            if set(st.keys())!=required: raise err_validation()
        elif body["format"]=="exposure-stage2-v1":
            if not required.issubset(set(st.keys())): raise err_validation()
            if set(st.keys())-required-{"yanks","freezes"}: raise err_validation()
        else:
            if not required.issubset(set(st.keys())): raise err_validation()
            if set(st.keys())-required-{"yanks","freezes","as_of_floor","acceptances","request_log","seq","import_floor"}: raise err_validation()
        if not is_int(st["highest_day"]) or st["highest_day"]<0: raise err_validation()
        for k in ("teams","deployments","releases","advisories","tokens","roles","exposures_open","plans","idempotency"):
            if not isinstance(st[k],dict): raise err_validation()
        if not isinstance(st["token_history"],list): raise err_validation()
        base=default_state()
        for k,v in base.items(): st.setdefault(k,v)
        st=normalize_state(st)
        if body["format"] in ("exposure-stage1-v1","exposure-stage2-v1"):
            # synthetic history + as_of floor = highest day recorded in doc
            days=[st["highest_day"]]
            for r in st["releases"].values():
                if isinstance(r,dict) and is_int(r.get("day")): days.append(r["day"])
                if isinstance(r,dict): r["requires"]=[]
            for a in st["advisories"].values():
                if isinstance(a,dict):
                    for kk in ("published_day","exploited_day"):
                        if is_int(a.get(kk)): days.append(a[kk])
            for d in st["deployments"].values():
                if isinstance(d,dict) and is_int(d.get("last_scan_day")): days.append(d["last_scan_day"])
            for pl in st["plans"].values():
                if isinstance(pl,dict) and is_int(pl.get("day")): days.append(pl["day"])
            for y in (st.get("yanks") or {}).values():
                if isinstance(y,dict) and is_int(y.get("day")): days.append(y["day"])
            for f in (st.get("freezes") or []):
                if isinstance(f,dict) and is_int(f.get("day")): days.append(f["day"])
            floor=max(days) if days else 0
            st["as_of_floor"]=floor
            for d in st["deployments"].values():
                if not isinstance(d,dict): continue
                d.setdefault("initial_criticality",d.get("criticality")); d.setdefault("initial_windows",d.get("windows"))
                if "scan_history" not in d:
                    d["scan_history"]=([{"day":d["last_scan_day"],"packages":copy.deepcopy(d.get("packages") or [])}] if is_int(d.get("last_scan_day")) else [])
                if "change_history" not in d:
                    d["change_history"]=[{"day":floor,"criticality":d.get("criticality"),"windows":d.get("windows")}]
        else:
            for d in st["deployments"].values():
                if not isinstance(d,dict): continue
                d.setdefault("initial_criticality",d.get("criticality")); d.setdefault("initial_windows",d.get("windows"))
                d.setdefault("scan_history",[{"day":d["last_scan_day"],"packages":copy.deepcopy(d.get("packages") or [])}] if is_int(d.get("last_scan_day")) else [])
                d.setdefault("change_history",[])
        if body["format"] in ("exposure-stage1-v1","exposure-stage2-v1","exposure-stage3-v1","exposure-stage4-v1"):
            days=[st["highest_day"]]
            for r in st["releases"].values():
                if isinstance(r,dict) and is_int(r.get("day")): days.append(r["day"])
            for a in st["advisories"].values():
                if isinstance(a,dict):
                    for kk in ("published_day","exploited_day","amended_day","withdrawn_day"):
                        if is_int(a.get(kk)): days.append(a[kk])
                    for h in a.get("amendment_history") or []:
                        if is_int(h.get("day")): days.append(h["day"])
            for d in st["deployments"].values():
                if isinstance(d,dict):
                    if is_int(d.get("last_scan_day")): days.append(d["last_scan_day"])
                    for h in d.get("scan_history") or []:
                        if is_int(h.get("day")): days.append(h["day"])
                    for h in d.get("change_history") or []:
                        if is_int(h.get("day")): days.append(h["day"])
            for pl in st["plans"].values():
                if isinstance(pl,dict) and is_int(pl.get("day")): days.append(pl["day"])
            for y in (st.get("yanks") or {}).values():
                if isinstance(y,dict) and is_int(y.get("day")): days.append(y["day"])
            for f in (st.get("freezes") or []):
                if isinstance(f,dict) and is_int(f.get("day")): days.append(f["day"])
            for ac in (st.get("acceptances") or []):
                if isinstance(ac,dict) and is_int(ac.get("from")): days.append(ac["from"])
            st["import_floor"]=max([st.get("import_floor",0)]+(days if days else [0]))
            if body["format"]=="exposure-stage3-v1":
                st.setdefault("acceptances",[])
        STATE=st; save()
        self.send_json(204,None)

DASHBOARD_HTML = r'''<!doctype html><html><head><meta charset=utf-8><title>Fleet dashboard</title></head><body>
<h1>Fleet dashboard</h1>
<label>Token <input data-testid="dashboard-token" type="text"></label>
<button data-testid="dashboard-open" id="open">Open fleet</button>
<button data-testid="dashboard-refresh" id="refresh">Refresh</button>
<div data-testid="dashboard-error" id="err" style="display:none"></div>
<div id="fleet" style="display:none">
<div>Day: <span data-testid="summary-day"></span></div>
<div>Open exposures: <span data-testid="summary-open-exposures"></span></div>
<div>Overdue: <span data-testid="summary-overdue"></span></div>
<div>Exploited open: <span data-testid="summary-exploited-open"></span></div>
<div>Risk: <span data-testid="summary-risk"></span></div>
<label>Ecosystem <select data-testid="exposures-ecosystem" id="eco"><option value=""></option><option value="plain">plain</option><option value="wren">wren</option><option value="heron">heron</option><option value="crane">crane</option></select></label>
<div data-testid="exposures" id="exposures"></div>
</div>
<script>
async function load(){
  const tok=document.querySelector('[data-testid="dashboard-token"]').value;
  const eco=document.getElementById('eco').value;
  const err=document.querySelector('[data-testid="dashboard-error"]');
  const fleet=document.getElementById('fleet');
  function fail(msg){ err.textContent=msg; err.style.display='block'; fleet.style.display='none'; document.getElementById('exposures').innerHTML=''; }
  let sres;
  try{ sres=await fetch('/summary',{headers:{'Authorization':'Bearer '+tok}}); }catch(e){ fail('failed to load fleet'); return; }
  if(!sres.ok){ let m='unauthorized'; try{const j=await sres.json(); if(j.error&&j.error.message)m=j.error.message; if(j.error&&j.error.code)m=j.error.code;}catch(e){} fail(m); return; }
  const sum=await sres.json();
  err.style.display='none'; err.textContent='';
  let url='/exposures?limit=50'+(eco?('&ecosystem='+encodeURIComponent(eco)):'');
  let eres=await fetch(url,{headers:{'Authorization':'Bearer '+tok}});
  if(!eres.ok){ fail('failed to load exposures'); return; }
  const edata=await eres.json();
  document.querySelector('[data-testid="summary-day"]').textContent=sum.day;
  document.querySelector('[data-testid="summary-open-exposures"]').textContent=sum.open_exposures;
  document.querySelector('[data-testid="summary-overdue"]').textContent=sum.overdue;
  document.querySelector('[data-testid="summary-exploited-open"]').textContent=sum.exploited_open;
  document.querySelector('[data-testid="summary-risk"]').textContent=sum.risk;
  const box=document.getElementById('exposures'); box.innerHTML='';
  for(const e of edata.exposures){
    const id='exposure-'+e.deployment_id+'/'+e.advisory_id;
    const div=document.createElement('div'); div.setAttribute('data-testid',id);
    const parts={}; 
    function mk(suffix,text){ const s=document.createElement('span'); s.setAttribute('data-testid',id+suffix); s.textContent=text; div.appendChild(s); }
    mk('-package', e.ecosystem+' '+e.package);
    mk('-version', e.version);
    mk('-due', e.fix_by);
    mk('-state', e.exploited?'exploited':(e.overdue?'overdue':'open'));
    box.appendChild(div);
  }
  fleet.style.display='block';
}
document.getElementById('open').addEventListener('click',load);
document.getElementById('refresh').addEventListener('click',load);
document.getElementById('eco').addEventListener('change',load);
</script></body></html>'''


class _Stored(Exception):
    def __init__(self,status,response): self.status=status; self.response=response

IDEM_ROUTES={"tokens","releases","advisories_post","exploited","scans","changes","plans","yanks","freezes","amendments","withdrawal","acceptances"}

if __name__=="__main__":
    port=int(os.environ.get("PORT","8080"))
    ThreadingHTTPServer(("0.0.0.0",port),Handler).serve_forever()
