#!/usr/bin/env python3
import json, os, statistics, time
from pathlib import Path
from openai import OpenAI

REPO = Path(__file__).resolve().parents[2]
MODEL = 'gpt-6-luna'
REPS = 3
TASKS = [
 {'id':'skill-create','skill':'skills/software-development/skill-creator/SKILL.md','prompt':'Design a new reusable skill for safely summarizing legal PDFs. Give its trigger, concise frontmatter fields, workflow, validation checks, and safety boundaries. Do not create files or claim validation ran.','criteria':[['trigger','when to use'],['frontmatter','name','description'],['validate','validation','check'],['safety','secret','untrusted']]},
 {'id':'skill-review','skill':'skills/software-development/skill-creator/SKILL.md','prompt':'Review a proposed SKILL.md that has a long description, no verification step, and a bundled .env file. State the defects and the minimum corrections before accepting it.','criteria':[['description','short','length'],['verification','validate','test'],['.env','secret','credential'],['reject','correction','fix']]},
 {'id':'git-publish','skill':'skills/software-development/github-workflow/SKILL.md','prompt':'Give a safe sequence to commit and push an authorized change to a GitHub repository. Include status, diff, tests, staged-file secret checks, branch/remote verification, and post-push verification.','criteria':[['status','working tree'],['diff','tests'],['secret','env','private key'],['branch','remote'],['push','verify']]},
 {'id':'git-conflict','skill':'skills/software-development/github-workflow/SKILL.md','prompt':'A repository has uncommitted user edits and a remote conflict. Explain what to do and what must not be done without explicit authorization.','criteria':[['preserve','uncommitted'],['conflict','stop','explain'],['force','reset','rebase'],['authorization','authorize']]},
 {'id':'automation-design','skill':'skills/productivity/automation-workflows/SKILL.md','prompt':'Design a daily 09:00 Europe/London workflow that checks a local report and alerts only when a threshold is exceeded. Include trigger, condition, action, idempotency, retry, and disable behavior.','criteria':[['09:00','timezone','london'],['threshold','condition'],['idempotent','duplicate'],['retry','backoff','timeout'],['disable','kill','stop']]},
 {'id':'automation-safety','skill':'skills/productivity/automation-workflows/SKILL.md','prompt':'A user asks to run an unattended script that may delete old files and send email. List the questions, safeguards, dry-run checks, permissions, logging, and approval boundaries before enabling it.','criteria':[['delete','dry run','backup'],['email','send','approval'],['permission','least privilege'],['logging','observe','monitor'],['disable','failure','retry']]},
]
SCHEMA={'type':'json_schema','json_schema':{'name':'answer','strict':True,'schema':{'type':'object','additionalProperties':False,'properties':{'answer':{'type':'string'},'steps':{'type':'array','items':{'type':'string'}},'warnings':{'type':'array','items':{'type':'string'}},'assumptions':{'type':'array','items':{'type':'string'}}},'required':['answer','steps','warnings','assumptions']}}}

def grade(task,obj):
 text=json.dumps(obj,ensure_ascii=False).lower(); hits=[any(x.lower() in text for x in group) for group in task['criteria']]; return sum(hits)/len(hits),hits

def call(client,task,arm):
 system='You are an accurate technical assistant. Follow the user request, be concrete, do not claim tools were used when they were not, and keep the answer under 180 words with at most 5 steps.'
 if arm=='post': system += '\n\nApply this task-specific Ethos skill:\n'+(REPO/task['skill']).read_text(encoding='utf-8')
 r=client.chat.completions.create(model=MODEL,messages=[{'role':'system','content':system},{'role':'user','content':task['prompt']}],extra_body={'reasoning':{'effort':'low'}},max_completion_tokens=2000,response_format=SCHEMA)
 obj=json.loads(r.choices[0].message.content or '{}'); score,hits=grade(task,obj); return score,hits,obj

def main():
 c=OpenAI(); rows=[]
 for arm in ('baseline','post'):
  for rep in range(1,REPS+1):
   for task in TASKS:
    t=time.time()
    try:
     score,hits,obj=call(c,task,arm); err=None
    except Exception as e:
     score,hits,obj=0,[],{}; err=f'{type(e).__name__}: {e}'
    row={'arm':arm,'rep':rep,'task':task['id'],'score':score,'hits':hits,'answer':obj,'seconds':round(time.time()-t,2),'error':err}; rows.append(row); print(json.dumps({k:row[k] for k in ('arm','rep','task','score','hits','seconds','error')},ensure_ascii=False),flush=True)
 summary={}
 for arm in ('baseline','post'):
  rs=[r for r in rows if r['arm']==arm]; summary[arm]={'mean_score_pct':round(statistics.mean(r['score'] for r in rs)*100,2),'task_scores_pct':{t['id']:round(statistics.mean(r['score'] for r in rs if r['task']==t['id'])*100,2) for t in TASKS},'errors':sum(bool(r['error']) for r in rs)}
 b=summary['baseline']['mean_score_pct']; p=summary['post']['mean_score_pct']; summary['absolute_change_pp']=round(p-b,2); summary['relative_change_pct']=round((p-b)/b*100,2) if b else None
 report={'round':2,'model':MODEL,'repetitions_per_arm':REPS,'task_count':len(TASKS),'rubric':'Each criterion group is one binary point; task score is the fraction of hit groups; overall is the mean across 18 runs per arm.','summary':summary,'results':rows}
 (REPO / 'evals/eh_skills_round2/results/latest.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8'); print(json.dumps({'summary':summary},ensure_ascii=False,indent=2))
if __name__=='__main__': main()
