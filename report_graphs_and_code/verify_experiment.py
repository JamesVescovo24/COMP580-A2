#!/usr/bin/env python3
"""Offline integrity/reproducibility check for a completed Assignment 2 run.
Run from the assignment repository root; uses no API credentials or requests.
"""
import argparse
import csv
import hashlib
import importlib
import json
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def read_csv(path):
    with path.open(encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def archive_fingerprint(root, paths, newline):
    """Recreate the original WSL checkout's text bytes and path ordering."""
    digest = hashlib.sha256()
    for name, path in sorted((path.relative_to(root).as_posix(), path) for path in paths):
        data = path.read_bytes()
        if b'\0' not in data[:8000]:  # Preserve binary fixtures as-is.
            data = data.replace(b'\r\n', b'\n').replace(b'\n', newline)
        digest.update(name.encode('utf-8') + b'\0' + hashlib.sha256(data).digest())
    return digest.hexdigest()


def verify_manifest(recorded, current, root, inputs):
    def verify_hash(record, local, field, folder, paths, newline):
        if record[field] != local[field]:
            require(record[field] == archive_fingerprint(folder, paths, newline),
                    f'Manifest fingerprint mismatch: {field} in {folder}')
            record[field] = local[field]

    source = root / 'assignment2'
    harness = root.parent / 'Spartacus' / 'spartacus'
    require(current['harness_sha256'] is not None, 'Sibling Spartacus checkout missing')
    # The archived run used LF for the implementation and CRLF for the harness
    # and dataset text files. Verify those hashes before using local hashes for replay.
    verify_hash(recorded, current, 'implementation_sha256', source, (source / name for name in (
        'minhash.py', 'policy.py', 'content.py', 'experiment.py',
    )), b'\n')
    verify_hash(recorded, current, 'harness_sha256', harness, harness.glob('*.py'), b'\r\n')
    for name, (dataset, _) in inputs.items():
        original = recorded['datasets'][name]
        local = current['datasets'][name]
        verify_hash(original, local, 'public_inputs_sha256', dataset, [dataset / 'verify.py', *(
            path for path in (dataset / 'env').rglob('*') if path.is_file()
        )], b'\r\n')
        original['path'] = local['path']
    require(recorded == current, 'Manifest mismatch: model, prompt, thresholds or task selection')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo-root',type=Path,default=Path.cwd())
    p.add_argument('--run-dir',type=Path,default=Path('runs/experiment_sample'))
    args=p.parse_args();root=args.repo_root.resolve();run=args.run_dir.resolve()
    sys.path.insert(0,str(root))
    from assignment2 import experiment as e
    manifest=read_json(run/'manifest.json')
    rows=read_csv(run/'tasks.csv'); summaries=read_csv(run/'summary.csv')
    datasets=list(manifest['datasets']); configs=list(manifest['configurations'])
    expected={(d,c,t) for d in datasets for c in configs for t in manifest['datasets'][d]['task_ids']}
    actual={(r['dataset'],r['configuration'],r['tid']) for r in rows}
    require(len(rows)==len(actual) and actual==expected,'Missing, extra or duplicate evaluations')
    require(len(datasets)==8 and len(configs)==4,'Unexpected dataset/configuration count')
    print(f'PASS: {len(rows)} unique task evaluations; {len(datasets)} datasets; {len(configs)} configurations')
    sizes={len(manifest['datasets'][d]['task_ids']) for d in datasets}
    require(len(sizes)==1,'This verifier expects the same sample limit in each dataset')
    limit=sizes.pop()
    settings=SimpleNamespace(model=manifest['model'],task_threshold=manifest['task_threshold'],content_threshold=manifest['content_threshold'])
    inputs=e._load_inputs(root/'assignment2'/'datasets',datasets,limit)
    relocated=e._manifest(settings,inputs)
    verify_manifest(manifest, relocated, root, inputs)
    print('PASS: manifest, implementation, harness and public dataset fingerprints match (accounting for checkout format)')
    for r in rows:
        d,c,t=(r[k] for k in ('dataset','configuration','tid'))
        folder=run/d/c/t; metric=read_json(folder/'metrics.json');answer=read_json(folder/'answer.json')
        verifier=importlib.import_module(f'assignment2.datasets.{d}.verify')
        verdict=all(check[0] for check in verifier.grade(t,answer).values())
        require(verdict==(r['passed']=='True'),f'Verifier mismatch: {d}/{c}/{t}')
        for k,v in metric.items():
            require(str(v if v is not None else '')==r[k],f'Checkpoint mismatch: {d}/{c}/{t}/{k}')
    print(f'PASS: {len(rows)} verifier verdicts and checkpoints match')
    summary_keys={(s['dataset'],s['configuration']) for s in summaries}
    require(len(summary_keys)==len(summaries) and summary_keys=={(d,c) for d in datasets+['ALL'] for c in configs},'Unexpected summary rows')
    for s in summaries:
        subset=[r for r in rows if r['configuration']==s['configuration'] and (s['dataset']=='ALL' or r['dataset']==s['dataset'])]
        require(len(subset)==int(s['tasks_completed'])==int(s['tasks_expected']),'Incomplete summary')
        require(sum(r['passed']=='True' for r in subset)==int(s['tasks_passed']),'Pass count mismatch')
        require(sum(r['agent_invoked']=='True' for r in subset)==int(s['agent_invocations']),'Agent invocation count mismatch')
        require(sum(r['agent_invoked']=='False' for r in subset)==int(s['task_reuses']),'Reuse count mismatch')
        require(math.isclose(100*int(s['tasks_passed'])/len(subset),float(s['accuracy_pct'])),'Accuracy mismatch')
        for k in (*e.AGENT_FIELDS,'task_lookup_seconds','task_index_update_seconds'):
            require(math.isclose(sum(float(r[k]) for r in subset),float(s[k]),abs_tol=1e-8),f'Summary mismatch: {s["dataset"]}/{s["configuration"]}/{k}')
        require(math.isclose(sum(float(r['elapsed_seconds']) for r in subset)+float(s['history_index_build_seconds']),float(s['completion_seconds']),abs_tol=1e-8),'Completion time mismatch')
    print(f'PASS: {len(summaries)} summary rows reconcile with checkpoints')
    with tempfile.TemporaryDirectory(prefix='assignment2-audit-') as tmp:
        dest=Path(tmp)/'results';shutil.copytree(run,dest)
        (dest/'manifest.json').write_text(json.dumps(relocated),encoding='utf-8')
        command=[sys.executable,'-m','assignment2.experiment','--output-dir',str(dest),'--dataset-root',str(root/'assignment2'/'datasets'),'--datasets',*datasets,'--task-limit',str(limit),'--model',settings.model,'--task-threshold',str(settings.task_threshold),'--content-threshold',str(settings.content_threshold),'--reports-only']
        subprocess.run(command,cwd=root,check=True,capture_output=True,text=True)
        for filename in ('tasks.csv','summary.csv','summary.md','interruptions.csv'):
            require((run/filename).read_bytes()==(dest/filename).read_bytes(),f'Report regeneration mismatch: {filename}')
            print(f'PASS: {filename} regenerated byte-for-byte')
    reuses=[r for r in rows if r['agent_invoked']=='False']
    print(f'Observed reuse: {sum(r["passed"]=="True" for r in reuses)}/{len(reuses)} passed verification')
    print(f'Missing provider input-token usage records: {sum(int(r["requests_missing_input_usage"]) for r in rows)}')
    print('Audit complete. Original files unchanged; no model calls made.')


if __name__=='__main__':
    main()
