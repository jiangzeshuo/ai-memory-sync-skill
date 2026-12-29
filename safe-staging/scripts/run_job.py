"""Run explicit staging job; no configuration discovery, no credentials, no shell."""
import argparse,json,subprocess,sys
from pathlib import Path
from sync_core import root_path,host_id,relative_md
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--job',required=True); p.add_argument('--apply',action='store_true')
    a=p.parse_args()
    try:
        job=json.loads(Path(a.job).read_text(encoding='utf-8'))
        if set(job)-{'hub','local','host','files','snapshot_source'}: raise ValueError('unknown job field')
        if not isinstance(job['files'],list) or not job['files']: raise ValueError('explicit file list required')
        hub=root_path(job['hub']); local=root_path(job['local']); host=host_id(job['host'])
        for f in job['files']: relative_md(f)
        base=[sys.executable,'-X','utf8',str(Path(__file__).with_name('sync_core.py'))]
        apply=['--apply'] if a.apply else []
        cmd=['sync','--hub',str(hub),'--local',str(local),'--host',host]
        for path in job['files']: cmd+=['--file',path]
        subprocess.run(base+cmd+apply,check=True)
        if job.get('snapshot_source'):
            subprocess.run(base+['snapshot','--hub',str(hub),'--host',host,'--source',job['snapshot_source']]+apply,check=True)
    except (ValueError,KeyError,OSError,subprocess.CalledProcessError):
        print('Job refused or failed; inspect staging locally',file=sys.stderr); return 1
    return 0
if __name__=='__main__': sys.exit(main())
