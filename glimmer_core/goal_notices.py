"""Local receipt inbox derived from durable goal state; no external delivery."""
import argparse,hashlib,json,sys
from . import goals,secure_files,model_profiles

FILE='goal-notice-acks.json'
MAX_NOTICES=goals.MAX_GOALS+goals.MAX_ATTEMPTS
MAX_BYTES=16384

def event_digest(event):
    return hashlib.sha256(goals.canonical(event)).hexdigest()

def events(state):
    goals.validate_state(state)
    observed=[]
    attempts=state.get('attempts',[])
    pending={a['goal'] for a in attempts if a['status'] in goals.PENDING}
    for g in state['archive']+([state['active']] if state['active'] is not None else []):
        if g['status'] not in goals.TERMINAL or g['id'] in pending:continue
        # Terminal records are immutable after all pending attempts close.
        observed.append({'kind':'goal','goal':g['id'],'status':g['status'],
                         'budget':g['budget'],'remaining':g['remaining']})
    for a in attempts:
        if a['status'] not in ('finalized','abandoned'):continue
        observed.append({'kind':'attempt','goal':a['goal'],'attempt':a['id'],
                         'status':a['status'],'seconds':a['seconds'],'result_sha256':a['result_sha256'],
                         'finish_id':a['finish_id']})
    result={event_digest(e):e for e in observed}
    if len(result)!=len(observed) or len(result)>MAX_NOTICES:raise ValueError('Invalid event ledger.')
    return result

def pack(ids):
    raw=goals.canonical({'format':1,'acknowledged':sorted(ids)})
    if len(raw)>MAX_BYTES:raise ValueError('Acknowledgement ledger full.')
    return raw

def parse(raw,known):
    data=model_profiles.parse_arguments(raw.decode('utf-8'))
    goals.exact(data,'format acknowledged')
    ids=data['acknowledged']
    if type(data['format']) is not int or data['format']!=1 or not isinstance(ids,list) or len(ids)>MAX_NOTICES:
        raise ValueError('Invalid acknowledgement ledger.')
    if any(not isinstance(i,str) or not goals.HASH.fullmatch(i) or i not in known for i in ids) or sorted(set(ids))!=ids:
        raise ValueError('Unknown, duplicate or unordered acknowledgement.')
    return set(ids)

class Inbox:
    def __init__(self,path):self.store=goals.GoalStore(path)
    def _read(self,parent):
        state,_=self.store.read_at(parent);known=events(state)
        try:raw,st=secure_files.read_at(parent,FILE,MAX_BYTES,private=True,with_stat=True)
        except FileNotFoundError:return state,known,set(),None
        if st.st_nlink!=1:raise ValueError('Hardlinked acknowledgement ledger refused.')
        return state,known,parse(raw,known),raw
    def pending(self):
        with self.store.base.lock() as parent:
            state,known,acked,_=self._read(parent)
            return {'goal_revision':state['revision'],'pending':[{'id':i,**e} for i,e in known.items() if i not in acked],
                    'acknowledged_count':len(acked),'local_only':True,'model_disclosure':False,
                    'note':'Status reflects durable goal/attempt records, not independent task completion or verification.'}
    def acknowledge(self,event_id,*,confirm=False):
        if confirm is not True or not isinstance(event_id,str) or not goals.HASH.fullmatch(event_id):
            raise ValueError('Explicit exact notice acknowledgement required.')
        with self.store.base.lock() as parent:
            _,known,acked,raw=self._read(parent)
            if event_id not in known:raise ValueError('Unknown notice; inspect pending events.')
            if event_id in acked:return {'id':event_id,'status':'already_acknowledged'}
            acked.add(event_id);new=pack(acked);p=self.store.base.path/FILE
            if raw is None:secure_files.write_new(p,new)
            else:secure_files.replace(p,raw,new)
            return {'id':event_id,'status':'acknowledged'}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--store',required=True)
    sub=p.add_subparsers(dest='command',required=True);sub.add_parser('pending');a=sub.add_parser('ack');a.add_argument('--id',required=True);a.add_argument('--confirm',action='store_true')
    args=p.parse_args()
    try:
        box=Inbox(args.store);r=box.pending() if args.command=='pending' else box.acknowledge(args.id,confirm=args.confirm)
        print(json.dumps(r,ensure_ascii=True));return 0
    except (ValueError,OSError,UnicodeError,TypeError,RuntimeError,RecursionError):
        print('Local goal notice refused; no external delivery.',file=sys.stderr);return 2
