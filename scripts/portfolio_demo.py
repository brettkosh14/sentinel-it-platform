#!/usr/bin/env python3
"""Read-only, temporary SENTINEL portfolio showcase. No live records or commands."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone


def seed(db, password_hash):
    """Populate only a new, empty demonstration database."""
    db.execute('PRAGMA foreign_keys=ON')
    if any(db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
           for table in ('users', 'assets', 'tickets', 'incidents', 'soc_events', 'remediation_jobs', 'audit_events', 'health_history')):
        raise ValueError('Refusing to seed a nonempty database.')
    base = datetime.now(timezone.utc).replace(microsecond=0)
    def ts(minutes):
        return (base - timedelta(minutes=minutes)).strftime('%Y-%m-%d %H:%M:%S')
    users = [('demo-admin','admin'),('demo-analyst','analyst'),('demo-tech','technician'),('demo-employee','employee')]
    with db:
        db.executemany('INSERT INTO users(username,role,password_hash) VALUES (?,?,?)',
                       [(name, role, password_hash if role == 'admin' else '!disabled-demo-account') for name,role in users])
        ids = dict(db.execute('SELECT username,id FROM users'))
        admin, analyst, employee = (ids[x] for x in ('demo-admin','demo-analyst','demo-employee'))
        devices = [
            ('DC-01','Windows Server 2022','Server','Infrastructure'),('WEB-01','Ubuntu Server','Server','Engineering'),
            ('WEB-02','Ubuntu Server','Server','Engineering'),('DB-01','Debian','Server','Data'),
            ('FW-01','pfSense','Network device','Networking'),('SW-01','Demo switch OS','Network device','Networking'),
            ('SEC-01','Lubuntu','Workstation','Security'),('WS-001','Windows 11','Workstation','Finance'),
            ('WS-002','Windows 11','Workstation','Finance'),('WS-003','Windows 11','Workstation','Support'),
            ('WS-004','Windows 11','Workstation','HR'),('WS-005','Ubuntu','Workstation','Engineering'),
            ('NAS-01','Demo NAS OS','Other','Infrastructure'),('PRINT-01','Demo print firmware','Other','Support'),
            ('LAB-01','Lubuntu','Workstation','Training')]
        asset_ids=[]
        for i,(name,os_name,kind,owner) in enumerate(devices):
            asset_ids.append(db.execute('INSERT INTO assets(hostname,operating_system,asset_type,owner,location,status,cpu,ram_gib,disk_gib) VALUES (?,?,?,?,?,?,?,?,?)',
                ('DEMO-'+name,os_name,kind,owner,'Fictional HQ','Maintenance' if i in (1,9,13) else 'Active',
                 'Sample x86-64' if kind in ('Server','Workstation') else '',16 if kind=='Server' else 8 if kind=='Workstation' else None,256 if kind in ('Server','Workstation') else None)).lastrowid)
        issues=['Web health endpoint unavailable','DNS lookup intermittently fails','New employee onboarding','Low disk capacity','Printer queue stalled','VPN configuration assistance','Application startup error','Account locked','Backup verification requested','High memory usage','Software inventory review','Workstation freezes','Shared folder access request','Password reset request','Routine patch review','Browser performance issue','Monitor not detected','Certificate renewal review','Network adapter troubleshooting','Disk cleanup request','File integrity review','Service recovery validation','Package inventory refresh','New device registration','Documentation update']
        for i,title in enumerate(issues):
            status='Open' if i<8 else 'In Progress' if i<13 else 'Resolved'
            db.execute('INSERT INTO tickets(title,priority,status,created_at,owner_id,asset_id) VALUES (?,?,?,?,?,?)',
                       ('[DEMO] '+title,('High','Medium','Low','Critical','Medium')[i%5],status,ts(15+i*41),employee,asset_ids[i%15]))
        for i,asset in enumerate(asset_ids[:8]):
            db.execute('INSERT INTO asset_maintenance(asset_id,author,note,created_at) VALUES (?,?,?,?)',
                       (asset,'demo-tech','[DEMO] Sample maintenance record: reviewed configuration and documented next steps.',ts(120+i*65)))
        for name,version in [('nginx','example-version'),('openssl','example-version'),('python3','example-version')]:
            db.execute('INSERT INTO asset_software(asset_id,name,version) VALUES (?,?,?)',(asset_ids[1],name,version))
        cases=[]
        for i,(title,severity,state) in enumerate([
            ('Configuration integrity alert','High','Investigating'),('Repeated application authentication failures','High','Open'),
            ('Unexpected local listener review','Medium','Contained'),('Missing lab configuration file','Medium','Recovered'),
            ('Authorized maintenance change','Low','Closed')]):
            case=db.execute('INSERT INTO incidents(title,severity,status,created_at,assignee_id) VALUES (?,?,?,?,?)',
                            ('[DEMO] '+title,severity,state,ts(210+i*70),analyst)).lastrowid
            cases.append(case)
            stages=['Open','Investigating','Contained','Recovered','Closed']
            db.execute('INSERT INTO incident_timeline(incident_id,actor,action,detail,created_at) VALUES (?,?,?,?,?)',
                       (case,'demo-analyst','Created','[DEMO] Fictional investigation; not a real security incident.',ts(210+i*70)))
            for j,stage in enumerate(stages[1:stages.index(state)+1]):
                db.execute('INSERT INTO incident_timeline(incident_id,actor,action,detail,created_at) VALUES (?,?,?,?,?)',
                           (case,'demo-analyst','Status: '+stage,'[DEMO] Illustrative evidence review and response activity.',ts(200+i*70-j*15)))
        h1=hashlib.sha256(b'fictional baseline').hexdigest(); h2=hashlib.sha256(b'fictional change').hexdigest()
        for i in range(12):
            rule,sev,subject,evidence=[('FILE_CHANGED','High','sample.conf','Previous SHA-256: '+h1+'\nObserved SHA-256: '+h2),
                ('APP_LOGIN_THRESHOLD','High','demo-user','Five failed fictional application logins.'),
                ('TCP_LISTENER_NEW','Medium','127.0.0.1:19000','Example local listening socket.'),
                ('FILE_REMOVED','Medium','sample-old.conf','Previous SHA-256: '+h1),
                ('FILE_CREATED','Medium','sample-new.conf','SHA-256: '+h2)][i%5]
            status='Escalated' if i<5 else 'Acknowledged' if i<8 else 'New'
            db.execute('INSERT INTO soc_events(rule,severity,subject,evidence,source,status,created_at,reviewed_by,reviewed_at,incident_id) VALUES (?,?,?,?,?,?,?,?,?,?)',
                       (rule,sev,subject,'[DEMO] '+evidence,'demo',status,ts(230+i*70),analyst if i<8 else None,ts(220+i*70) if i<8 else None,cases[i] if i<5 else None))
        for source,snapshot in [('files',{'sample.conf':h2}),('ports',{'127.0.0.1:19000':'LISTEN'}),('logins',{})]:
            db.execute('INSERT INTO soc_observations(source,snapshot,state,updated_at) VALUES (?,?,?,?)',(source,json.dumps(snapshot),'OK',ts(5)))
        for i in range(8):
            status=('Succeeded','Succeeded','Pending','Rejected','Failed','Succeeded','Pending','Succeeded')[i]
            db.execute('INSERT INTO remediation_jobs(action,reason,requested_by,decided_by,status,result,created_at,started_at,completed_at) VALUES (?,?,?,?,?,?,?,?,?)',
                       ('restart_lab' if i%2==0 else 'dns_check','[DEMO] Example maintenance request','demo-tech',None if status=='Pending' else 'demo-admin',status,
                        '' if status=='Pending' else '[DEMO] Simulated outcome: '+status,ts(30+i*55),ts(28+i*55) if status in ('Succeeded','Failed') else None,ts(25+i*55) if status!='Pending' else None))
        for i in range(48):
            checks=[{'rule':rule,'name':name,'value':value,'state':state,'priority':priority} for rule,name,value,state,priority in [
                ('cpu','CPU utilization',f'{23+i%31}%','Healthy','Medium'),('memory','Memory utilization',f'{48+i%13}%','Healthy','High'),
                ('disk','Disk utilization','61%','Healthy','High'),('dns','Hostname resolution','Healthy','Healthy','High'),
                ('adguard','AdGuard Home','Healthy','Healthy','High'),('networkmanager','NetworkManager','Healthy','Healthy','Critical')]]
            db.execute('INSERT INTO health_history(snapshot,created_at) VALUES (?,?)',(json.dumps(checks),ts((47-i)*5)))
        for i in range(24):
            actor,role,action,status,outcome=[('demo-admin','admin','auth.login',302,'Authenticated'),('demo-tech','technician','asset.edit',302,'Redirected'),
                ('demo-employee','employee','ticket.create',302,'Redirected'),('demo-analyst','analyst','soc.acknowledge',302,'Redirected'),
                ('demo-admin','admin','remediation.execute',302,'Redirected'),('demo-employee','employee','access.denied',403,'Denied')][i%6]
            db.execute('INSERT INTO audit_events(created_at,actor,role,action,target,http_status,outcome) VALUES (?,?,?,?,?,?,?)',
                       (ts(i*13),actor,role,action,'[DEMO] Example action',status,outcome))
        if db.execute('PRAGMA foreign_key_check').fetchall():
            raise RuntimeError('Demo seed failed foreign-key validation.')
    return {table:db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0] for table in ('assets','tickets','soc_events','incidents','remediation_jobs','audit_events','health_history')}


def prepare_templates(folder):
    layout=folder/'asset_layout.html'
    text=layout.read_text()
    anchor='<main id="main-content" class="main-content">'
    if anchor not in text: raise RuntimeError('Phase 11 shared layout is missing.')
    banner='<div style="border:1px solid #d6a653;padding:12px;border-radius:8px;margin-bottom:16px;color:inherit"><strong>DEMO MODE · FICTIONAL DATA</strong><br><small>Read-only portfolio showcase. All infrastructure readings and incidents are simulated; no real device actions run.</small></div>'
    text=text.replace(anchor,anchor+banner,1).replace('OPERATIONS / WORKSPACE','PORTFOLIO / DEMO')
    text=text.replace('</body>', '''<script>document.querySelectorAll('form').forEach(form=>{if(form.method.toLowerCase()==='post' && !form.action.endsWith('/logout')) {form.querySelectorAll('button,input,select,textarea').forEach(el=>el.disabled=true);}});</script></body>''',1)
    layout.write_text(text)
    login=folder/'login.html'; text=login.read_text(); login.write_text(text.replace('<h2>Sign in</h2>','<p><strong>DEMO MODE · FICTIONAL DATA</strong></p><h2>Sign in</h2>',1))
    monitor=folder/'monitoring.html'; monitor.write_text(monitor.read_text().replace('Live Infrastructure','Simulated Infrastructure').replace('Monitoring active','Demo readings active'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',type=int,default=5001)
    parser.add_argument('--check',action='store_true',help='Initialize and validate demo, then exit without serving.')
    args=parser.parse_args()
    if not 1024 <= args.port <= 65535 or args.port in (5000,18765): parser.error('Use an unused port other than 5000 or 18765.')
    root=Path(__file__).resolve().parent.parent
    source=root/'sentinel'
    if not all((source/name).is_file() for name in ('__init__.py','audit.py','backups.py','remediation.py','templates/asset_layout.html')):
        raise SystemExit('Install Phase 12 and place this script in the repository scripts/ folder.')
    if any(p.is_symlink() for p in source.rglob('*')):
        raise SystemExit('Refusing to copy symlinks in the application source.')
    # Copy only the source package, never the existing instance directory or database.
    with tempfile.TemporaryDirectory(prefix='sentinel-portfolio-') as temp:
        demo=Path(temp); shutil.copytree(source,demo/'sentinel',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
        prepare_templates(demo/'sentinel/templates')
        (demo/'instance').mkdir(mode=0o700)
        database=demo/'instance'/'sentinel.db'
        os.chdir(demo); sys.path.insert(0,str(demo))
        from flask import abort, jsonify, request
        from werkzeug.security import generate_password_hash
        from sentinel import create_app
        from sentinel.backup_core import BackupStore
        password=secrets.token_urlsafe(15)
        app=create_app({'TESTING':True,'DATABASE':str(database),'SECRET_KEY':secrets.token_hex(32),'SESSION_COOKIE_NAME':'sentinel_portfolio_demo'})
        if Path(app.instance_path).resolve()!=demo/'instance':
            raise RuntimeError('Unexpected demo instance directory; refusing to serve.')
        with sqlite3.connect(database) as db:
            counts=seed(db,generate_password_hash(password))
            assert db.execute('PRAGMA integrity_check').fetchall()==[('ok',)]
        store=BackupStore(database,demo/'instance'/'backups')
        for _ in range(2): store.create()
        app.config['TESTING']=False
        @app.before_request
        def restrict_demo_writes():
            if request.method not in ('GET','HEAD','OPTIONS') and request.endpoint not in ('auth.login','auth.logout'):
                abort(403,description='Read-only portfolio demo. Actions are disabled.')
        def simulated_metrics():
            tick=int(time.monotonic())
            return jsonify(timestamp=time.time(),system='Demo Linux',architecture='x86_64',uptime=90000+tick%1000,
                cpu={'percent':22+tick%23,'cores':4},memory={'percent':54+tick%5,'total_gb':8,'available_gb':3.5},
                disk={'percent':61,'total_gb':256,'free_gb':99.84},network={'bytes_sent':tick*4096,'bytes_received':tick*12288},temperature=49,process_count=124,
                processes=[{'pid':100+i,'name':name,'cpu':4.5-i,'memory':2.1-i*.2} for i,name in enumerate(('demo-web','demo-worker','demo-db','demo-monitor'))])
        app.view_functions['monitor.metrics']=simulated_metrics
        print('Demo records:', counts, flush=True)
        if args.check:
            client=app.test_client(); client.get('/login')
            with client.session_transaction() as session: csrf=session['csrf']
            assert client.post('/login',data={'username':'demo-admin','password':password,'csrf':csrf}).status_code==302
            for path in ('/','/monitoring','/api/metrics','/health-center','/assets','/assets/1','/soc','/incidents','/incidents/1','/remediation','/backups','/audit'):
                response=client.get(path); assert response.status_code==200,(path,response.status_code)
            assert client.post('/soc/scan').status_code==403
            assert client.post('/remediation/3/execute',data={'confirm':'yes'}).status_code==403
            print('Demo validation passed: pages, login and write protection.',flush=True)
            return
        print(f'\nOpen http://127.0.0.1:{args.port}\nUsername: demo-admin\nPassword: {password}\nCtrl+C closes and removes the temporary demo.\n',flush=True)
        app.run(host='127.0.0.1',port=args.port,debug=False,use_reloader=False)


if __name__=='__main__': main()
