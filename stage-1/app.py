import json, os, re, threading, copy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, unquote

LOCK = threading.RLock()
STATE_FILE = os.environ.get("STATE_FILE", "/app/data/state.json")

VER_RE = re.compile(r'^(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})$')
PKG_RE = re.compile(r'^[a-z0-9][a-z0-9-]{0,63}$')
ID_RE = re.compile(r'^[A-Za-z0-9_.:-]{1,64}$')

def is_int(x): return isinstance(x,int) and not isinstance(x,bool)
def v_tuple(s): return tuple(int(p) for p in s.split('.'))
def valid_version(s): return isinstance(s,str) and bool(VER_RE.match(s))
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
            "exposures_open":{},"plans":{},"idempotency":{}}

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

def in_range(v, r):
    vt=v_tuple(v)
    if r.get("introduced") is not None and vt < v_tuple(r["introduced"]): return False
    if r.get("fixed") is not None and vt >= v_tuple(r["fixed"]): return False
    return True

def recompute_exposures(day):
    # compute currently holding set
    holding={}
    for did, dep in STATE["deployments"].items():
        pkgs={p["package"]:p["version"] for p in dep["packages"]}
        for aid, adv in STATE["advisories"].items():
            if adv["package"] in pkgs and any(in_range(pkgs[adv["package"]], r) for r in adv["ranges"]):
                holding[(did,aid)]=pkgs[adv["package"]]
    old=STATE["exposures_open"]
    new={}
    for k,ver in holding.items():
        if k in old:
            e=copy.deepcopy(old[k]); e["version"]=ver; new[k[0]+"/"+k[1]]=e
        else:
            did,aid=k; adv=STATE["advisories"][aid]
            new[did+"/"+aid]={"deployment_id":did,"advisory_id":aid,"package":adv["package"],"version":ver,"opened_day":day,"fix_by":fix_by_for(adv["severity"],day)}
    STATE["exposures_open"]=new

def dep_view(dep):
    return {"deployment_id":dep["deployment_id"],"team_id":dep["team_id"],"criticality":dep["criticality"],
            "windows":sorted(dep["windows"]),"packages":sorted([dict(p) for p in dep["packages"]],key=lambda x:x["package"]),
            "last_scan_day":dep["last_scan_day"]}

def adv_view(adv):
    return {"advisory_id":adv["advisory_id"],"package":adv["package"],"ranges":copy.deepcopy(adv["ranges"]),
            "severity":adv["severity"],"likelihood":adv["likelihood"],"published_day":adv["published_day"],"exploited_day":adv["exploited_day"]}

def exposure_view(e):
    adv=STATE["advisories"][e["advisory_id"]]
    return {**copy.deepcopy(e),"exploited":adv["exploited_day"] is not None,"overdue":STATE["highest_day"]>e["fix_by"]}

def weight(e, day):
    dep=STATE["deployments"][e["deployment_id"]]; adv=STATE["advisories"][e["advisory_id"]]
    w=dep["criticality"]*adv["severity"]
    if adv["exploited_day"] is not None and adv["exploited_day"]<=day: w*=10
    if day>e["fix_by"]: w*=5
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

        # test endpoints
        if parts[:1]==["_test"] and len(parts)==2:
            if method=="POST" and parts[1]=="reset":
                body,_=self.read_body(); self._body=body
                self.do_reset(body); return
            if method=="GET" and parts[1]=="export":
                obj={"format":"exposure-stage1-v1","state":STATE}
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
        elif method=="POST" and len(parts)==3 and parts[0]=="deployments" and parts[2]=="scans": route="scans"; allowed={"scanner"}; path_id=parts[1]
        elif method=="GET" and len(parts)==2 and parts[0]=="deployments": route="dep_get"; allowed={"team","ops"}; path_id=parts[1]
        elif method=="POST" and len(parts)==3 and parts[0]=="deployments" and parts[2]=="changes": route="changes"; allowed={"ops"}; path_id=parts[1]
        elif method=="GET" and parts==["exposures"]: route="exposures"; allowed={"team","ops"}
        elif method=="POST" and parts==["plans"]: route="plans"; allowed={"ops"}
        elif method=="GET" and parts==["summary"]: route="summary"; allowed={"ops"}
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
        if route in ("advisory_get","exploited"):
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
        if route=="scans": return self.h_scans(caller,body,dep)
        if route=="dep_get": return 200,{"deployment":dep_view(dep)}
        if route=="changes": return self.h_changes(caller,body,dep)
        if route=="exposures": return self.h_exposures(caller,query)
        if route=="plans": return self.h_plans(caller,body)
        if route=="summary": return self.h_summary()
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
        check_obj(body,["package","version","day"])
        if not isinstance(body["package"],str) or not PKG_RE.match(body["package"]): raise err_validation()
        if not valid_version(body["version"]): raise err_validation()
        check_day(body)
        ck=self.begin_idem(caller); check_stale(body["day"])
        key=body["package"]+"@"+body["version"]
        if key in STATE["releases"]: 
            e=err_conflict("already_released"); raise e
        STATE["releases"][key]={"package":body["package"],"version":body["version"],"day":body["day"]}
        accept_day(body["day"]); self._dirty=True
        obj={"release":{"package":body["package"],"version":body["version"],"day":body["day"]}}
        self.idem_store(ck,201,obj); return 201,obj

    def h_advisory_post(self,caller,body):
        check_obj(body,["advisory_id","package","ranges","severity","likelihood","day"])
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
                if r[k] is not None and not valid_version(r[k]): raise err_validation()
            if r["introduced"] is not None and r["fixed"] is not None and not (v_tuple(r["introduced"])<v_tuple(r["fixed"])): raise err_validation()
        ck=self.begin_idem(caller); check_stale(body["day"])
        if body["advisory_id"] in STATE["advisories"]: raise err_conflict("already_exists")
        adv={"advisory_id":body["advisory_id"],"package":body["package"],"ranges":copy.deepcopy(ranges),"severity":body["severity"],"likelihood":body["likelihood"],"published_day":body["day"],"exploited_day":None}
        STATE["advisories"][body["advisory_id"]]=adv
        recompute_exposures(body["day"])
        accept_day(body["day"]); self._dirty=True
        obj={"advisory":adv_view(adv)}; self.idem_store(ck,201,obj); return 201,obj

    def h_exploited(self,caller,body,adv):
        check_obj(body,["day"]); check_day(body)
        ck=self.begin_idem(caller); check_stale(body["day"])
        if adv["exploited_day"] is not None: raise err_conflict("already_exploited")
        adv["exploited_day"]=body["day"]; accept_day(body["day"]); self._dirty=True
        obj={"advisory":adv_view(adv)}; self.idem_store(ck,200,obj); return 200,obj

    def h_scans(self,caller,body,dep):
        check_obj(body,["day","packages"]); check_day(body)
        pkgs=body["packages"]
        if not isinstance(pkgs,list): raise err_validation()
        seen=set()
        for p in pkgs:
            check_obj(p,["package","version"])
            if not isinstance(p["package"],str) or not PKG_RE.match(p["package"]): raise err_validation()
            if not valid_version(p["version"]): raise err_validation()
            if p["package"] in seen: raise err_validation()
            seen.add(p["package"])
        ck=self.begin_idem(caller); check_stale(body["day"])
        for p in pkgs:
            if p["package"]+"@"+p["version"] not in STATE["releases"]: raise err_conflict("unknown_release")
        dep["packages"]=[{"package":p["package"],"version":p["version"]} for p in pkgs]
        dep["last_scan_day"]=body["day"]
        recompute_exposures(body["day"])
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
        accept_day(body["day"]); self._dirty=True
        obj={"deployment":dep_view(dep)}; self.idem_store(ck,200,obj); return 200,obj

    def h_exposures(self,caller,query):
        if set(query)-{"deployment_id","limit","after"}: raise err_validation()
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
        items=[]
        for e in STATE["exposures_open"].values():
            if caller["kind"]=="team":
                d=STATE["deployments"].get(e["deployment_id"])
                if not d or d["team_id"]!=caller["team_id"]: continue
            if "deployment_id" in query and e["deployment_id"]!=query["deployment_id"]: continue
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
        # candidate releases by package sorted
        rel_by_pkg={}
        for r in STATE["releases"].values(): rel_by_pkg.setdefault(r["package"],[]).append(r["version"])
        for k in rel_by_pkg: rel_by_pkg[k].sort(key=v_tuple)
        selected=[]; used=set()  # (dep,pkg)
        # exposures open list
        open_exp=list(STATE["exposures_open"].values())
        for _ in range(body["slots"]):
            best=None; best_key=None
            for dep_id,dep in STATE["deployments"].items():
                if day%7 not in dep["windows"]: continue
                pkgs={p["package"]:p["version"] for p in dep["packages"]}
                for pkg,ver in pkgs.items():
                    if (dep_id,pkg) in used: continue
                    for cand in rel_by_pkg.get(pkg,[]):
                        if not (v_tuple(cand)>v_tuple(ver)): continue
                        benefit=0; closes=0
                        for e in open_exp:
                            if e["deployment_id"]!=dep_id or e["package"]!=pkg: continue
                            adv=STATE["advisories"][e["advisory_id"]]
                            if not any(in_range(cand,r) for r in adv["ranges"]):
                                benefit+=weight(e,day); closes+=1
                        if closes==0: continue
                        # maximize benefit, then closes, then smaller cand, dep, pkg
                        key=(-benefit,-closes,v_tuple(cand),dep_id,pkg)
                        if best_key is None or key<best_key:
                            best_key=key; best={"deployment_id":dep_id,"package":pkg,"version":cand}
            if best is None: break
            selected.append(best); used.add((best["deployment_id"],best["package"]))
        selected_sorted=sorted(selected,key=lambda x:(x["deployment_id"],x["package"]))
        plan={"day":day,"slots":body["slots"],"upgrades":selected_sorted}
        STATE["plans"][str(day)]=copy.deepcopy(plan)
        accept_day(day); self._dirty=True
        obj={"plan":plan}; self.idem_store(ck,201,obj); return 201,obj

    def h_summary(self):
        exps=list(STATE["exposures_open"].values())
        day=STATE["highest_day"]
        return 200,{"day":day,"open_exposures":len(exps),"overdue":sum(1 for e in exps if day>e["fix_by"]),
                    "exploited_open":sum(1 for e in exps if STATE["advisories"][e["advisory_id"]]["exploited_day"] is not None),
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
            dep_map[d["deployment_id"]]={"deployment_id":d["deployment_id"],"team_id":d["team_id"],"criticality":d["criticality"],"windows":sorted(d["windows"]),"packages":[],"last_scan_day":None}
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
        if not isinstance(body,dict) or body.get("format")!="exposure-stage1-v1" or not isinstance(body.get("state"),dict): raise err_validation()
        st=body["state"]
        required={"initialized","highest_day","teams","deployments","releases","advisories","tokens","token_history","roles","exposures_open","plans","idempotency"}
        if set(st.keys())!=required: raise err_validation()
        # basic type checks
        if not is_int(st["highest_day"]) or st["highest_day"]<0: raise err_validation()
        for k in ("teams","deployments","releases","advisories","tokens","roles","exposures_open","plans","idempotency"):
            if not isinstance(st[k],dict): raise err_validation()
        if not isinstance(st["token_history"],list): raise err_validation()
        STATE=copy.deepcopy(st); save()
        self.send_json(204,None)

class _Stored(Exception):
    def __init__(self,status,response): self.status=status; self.response=response

IDEM_ROUTES={"tokens","releases","advisories_post","exploited","scans","changes","plans"}

if __name__=="__main__":
    port=int(os.environ.get("PORT","8080"))
    ThreadingHTTPServer(("0.0.0.0",port),Handler).serve_forever()
