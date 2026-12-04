#!/usr/bin/env python3
"""Generate five assignment-report figures from saved, completed experiments.

Run from the assignment repository root. No API requests or source changes.
Requires matplotlib. Threshold analysis replays the task policy against fixed
saved task-only fallback answers; it is NOT a new end-to-end model experiment.
"""
import argparse
import csv
import importlib
import json
import math
import sys
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter

CONFIGS = ('baseline', 'task-only', 'content-only', 'combined')
NAMES = ('Baseline', 'Task-only', 'Content-only', 'Combined')
OVERHEAD = ('history_index_build_seconds', 'task_lookup_seconds',
            'task_index_update_seconds', 'content_processing_seconds')
COLORS = ('#6b7280', '#0072b2', '#e69f00', '#009e73')


def read_csv(path):
    with path.open(encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def pct_saved(base, value):
    return 100 * (1 - value / base) if base else math.nan


def load_results(run):
    manifest = read_json(run / 'manifest.json')
    tasks = read_csv(run / 'tasks.csv')
    summary = read_csv(run / 'summary.csv')
    datasets = list(manifest['datasets'])
    expected = {(d, c, t) for d in datasets for c in CONFIGS
                for t in manifest['datasets'][d]['task_ids']}
    actual = {(r['dataset'], r['configuration'], r['tid']) for r in tasks}
    if len(actual) != len(tasks) or actual != expected:
        raise ValueError('Missing, extra or duplicate task evaluations')
    table = {(r['dataset'], r['configuration']): r for r in summary}
    if len(table) != len(summary) or set(table) != {(d,c) for d in datasets + ['ALL'] for c in CONFIGS}:
        raise ValueError('Unexpected summary rows')
    for (d,c), row in table.items():
        subset = [r for r in tasks if r['configuration']==c and (d=='ALL' or r['dataset']==d)]
        if len(subset) != int(row['tasks_expected']) or len(subset) != int(row['tasks_completed']):
            raise ValueError(f'Incomplete summary: {d}/{c}')
        if sum(r['passed']=='True' for r in subset) != int(row['tasks_passed']):
            raise ValueError(f'Verdict mismatch: {d}/{c}')
        if any(int(r['requests_missing_input_usage']) for r in subset):
            raise ValueError(f'Incomplete token usage: {d}/{c}')
        for field in ('input_tokens','tool_calls','model_requests','folded_outputs',
                      'tool_result_chars_saved','task_lookup_seconds','task_index_update_seconds',
                      'content_processing_seconds'):
            if not math.isclose(sum(float(r[field]) for r in subset),float(row[field]),abs_tol=1e-8):
                raise ValueError(f'Metric mismatch: {d}/{c}/{field}')
    return manifest, tasks, table, datasets


def threshold_replay(root, run, manifest, tasks, thresholds):
    """Replay the actual policy at each threshold; verify reuse only.

    For misses, replay saved task-only fallback answers, indexing only verified
    agent answers. No answer is read before the lookup decision. A missing
    fallback is counted explicitly instead of fabricating an agent outcome.
    The raw candidate statistic uses the same LSH search as policy.lookup.
    """
    sys.path.insert(0, str(root))
    from assignment2.policy import TaskReusePolicy, _task_key
    from assignment2.minhash import minhash_signature
    saved = {(r['dataset'],r['tid']):r for r in tasks if r['configuration']=='task-only'}
    total = len(saved)
    # Exact canonical-key equality makes every accepted match score 1.0.
    # Evaluate all thresholds on the same evolving index, and assert that the
    # decisions agree before sharing the next index state.
    stats = {t: dict(threshold=t, tasks=total, candidate_tasks=0,
                    accepted_reuses=0, verified_reuses=0, missing_fallbacks=0)
             for t in thresholds}
    current = float(manifest['task_threshold'])
    for dataset, spec in manifest['datasets'].items():
        folder = root / 'assignment2' / 'datasets' / dataset
        policy = TaskReusePolicy(folder, threshold=current, enabled=True)
        verifier = importlib.import_module(f'assignment2.datasets.{dataset}.verify')
        for tid in spec['task_ids']:
            task = read_json(folder / 'env' / 'incoming' / f'{tid}.json')
            key = _task_key(task, policy._venue_aliases)
            # Filtering the unfiltered LSH query is the exact threshold rule.
            scores = []
            if key is not None:
                sig = minhash_signature(f"assignment task {key}")
                scores = policy._index.query(sig, threshold=0)
            # Canonical-key equality is the extra condition in policy.lookup.
            # Its eligible candidates all have identical signatures, so the
            # threshold does not alter accepted matches (including ambiguity).
            match = policy.lookup(task)
            for threshold in thresholds:
                stats[threshold]['candidate_tasks'] += any(score >= threshold for _, score in scores)
                eligible = [(item, score) for item, score in scores
                            if policy._entries[int(item)][1] == key and score >= threshold]
                if any(score != 1.0 for _, score in eligible):
                    raise ValueError('Expected canonical-key matches to have similarity 1.0')
                answers = [policy._entries[int(item)][2] for item, _ in eligible]
                accepted = bool(answers) and all(answer == answers[0] for answer in answers)
                if accepted != (match is not None) or (accepted and answers[0] != match.answer):
                    raise ValueError('Threshold replay disagrees with actual policy; use independent states.')
            if match is not None:
                correct = all(v[0] for v in verifier.grade(tid, match.answer).values())
                for stat in stats.values():
                    stat['accepted_reuses'] += 1
                    stat['verified_reuses'] += correct
            else:
                row = saved[dataset,tid]
                if row['agent_invoked'] != 'True':
                    for stat in stats.values():
                        stat['missing_fallbacks'] += 1
                elif row['passed'] == 'True':
                    path = run / dataset / 'task-only' / tid / 'answer.json'
                    answer = read_json(path)
                    if not all(v[0] for v in verifier.grade(tid, answer).values()):
                        raise ValueError(f'Fallback verification failed: {dataset}/{tid}')
                    policy._remember_task(task, tid, answer)
        print(f'Threshold replay: {dataset}', flush=True)
    result = []
    for stat in stats.values():
        accepted = stat['accepted_reuses']
        stat['reuse_rate_pct'] = 100*accepted/total
        stat['reuse_accuracy_pct'] = 100*stat['verified_reuses']/accepted if accepted else math.nan
        result.append(stat)
    return result


def save(fig, output, name):
    fig.savefig(output / f'{name}.png', dpi=300, bbox_inches='tight', facecolor='white')
    fig.savefig(output / f'{name}.pdf', bbox_inches='tight', facecolor='white')
    plt.close(fig)


def style(ax):
    ax.spines[['top','right']].set_visible(False)
    ax.grid(axis='y', alpha=.19)
    ax.set_axisbelow(True)


def plot_efficiency(table, output):
    fig, ax = plt.subplots(figsize=(7.4,4.6), layout='constrained')
    offsets = [(7,8),(7,8),(7,-15),(7,-14)]
    for c,name,color,offset in zip(CONFIGS,NAMES,COLORS,offsets):
        r=table['ALL',c]
        x=float(r['input_tokens'])/1e6; y=float(r['accuracy_pct'])
        ax.scatter(x,y,s=100,color=color,zorder=3)
        ax.annotate(f'{name} ({y:g}%)',(x,y),xytext=offset,textcoords='offset points',fontsize=10)
    xs=[float(table['ALL',c]['input_tokens'])/1e6 for c in CONFIGS]
    ys=[float(table['ALL',c]['accuracy_pct']) for c in CONFIGS]
    span=max(max(xs)-min(xs), .1)
    ax.set(xlabel='Total input tokens (millions; lower is better)',ylabel='Verified task accuracy (%)',
           title='Efficiency vs. correctness',ylim=(max(0,min(ys)-5),min(100,max(ys)+5)),
           xlim=(max(0,min(xs)-.2*span),max(xs)+.36*span))
    ax.yaxis.set_major_formatter(PercentFormatter(100)); style(ax)
    count = table['ALL','baseline']['tasks_completed']
    ax.text(.01,.02,f'{count} tasks per configuration; each evaluated once.',transform=ax.transAxes,fontsize=9,color='#555555')
    save(fig,output,'01_efficiency_vs_correctness')


def plot_threshold(rows, current, output):
    with (output/'threshold_replay.csv').open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    fig, ax = plt.subplots(figsize=(7.4,4.8),layout='constrained')
    x=[r['threshold'] for r in rows]
    ax.plot(x,[r['candidate_tasks'] for r in rows],marker='o',color=COLORS[0],label='Tasks with LSH candidate(s)')
    ax.plot(x,[r['accepted_reuses'] for r in rows],marker='s',color=COLORS[1],label='Accepted reuses')
    ax.plot(x,[r['verified_reuses'] for r in rows],marker='x',linestyle='--',color=COLORS[3],label='Verified correct reuses')
    ax.axvline(current,color='#333333',linestyle=':',label=f'Experiment threshold ({current:g})')
    ax.set(xlabel='Task similarity threshold',ylabel='Number of incoming tasks',
           title='Impact of similarity threshold: offline task-policy replay',ylim=(0,rows[0]['tasks']+3),xlim=(0,1.02))
    ax.legend(loc='upper right',fontsize=9,frameon=False);style(ax)
    ax.text(.01,.02,'Fixed saved fallback answers; no new LLM calls. Content threshold not varied.',transform=ax.transAxes,fontsize=8,color='#555555')
    save(fig,output,'02_impact_of_similarity_threshold')


def plot_datasets(table,datasets,output):
    fig, ax=plt.subplots(figsize=(10,5),layout='constrained')
    x=list(range(len(datasets))); width=.25
    for j,(c,name,color) in enumerate(zip(CONFIGS[1:],NAMES[1:],COLORS[1:])):
        values=[pct_saved(float(table[d,'baseline']['input_tokens']),float(table[d,c]['input_tokens'])) for d in datasets]
        ax.bar([i+(j-1)*width for i in x],values,width,color=color,label=name)
    ax.axhline(0,color='#444444',linewidth=.9)
    ax.set(xticks=x,xticklabels=[d.title() for d in datasets],ylabel='Input-token savings vs. baseline (%)',title='Performance across datasets')
    lo, hi = ax.get_ylim()
    ax.set_ylim(lo, hi + 0.13*(hi-lo))
    ax.yaxis.set_major_formatter(PercentFormatter(100));ax.legend(frameon=False,ncol=3,loc='upper center');style(ax)
    save(fig,output,'03_performance_across_datasets')


def plot_overhead(table,output):
    fig,(ax,bx)=plt.subplots(1,2,figsize=(10,4.8),layout='constrained',gridspec_kw={'width_ratios':[1,1.5]})
    configs=CONFIGS[1:]; labels=NAMES[1:]; x=list(range(3)); base=float(table['ALL','baseline']['completion_seconds'])
    overhead=[sum(float(table['ALL',c][k]) for k in OVERHEAD) for c in configs]
    savings=[base-float(table['ALL',c]['completion_seconds']) for c in configs]
    bars=ax.bar(x,overhead,color=COLORS[1:]);ax.bar_label(bars,fmt='%.2f',padding=3)
    ax.set(xticks=x,xticklabels=labels,ylabel='Seconds',title='MinHash processing overhead',ylim=(0,max(overhead)*1.25));style(ax)
    bars=bx.bar(x,savings,color=COLORS[1:]);bx.bar_label(bars,fmt='%.1f',padding=3)
    bx.axhline(0,color='#444444',linewidth=.9);bx.set(xticks=x,xticklabels=labels,ylabel='Seconds saved vs. baseline',title='Net recorded completion-time savings',ylim=(min(savings+[0])-60,max(savings+[0])*1.18));style(bx)
    fig.suptitle('Computational overhead vs. savings',fontsize=15)
    fig.text(.5,-.02,'Completion time includes initial index build; excludes interrupted attempts, resume setup and quota waits.',ha='center',fontsize=9,color='#555555')
    save(fig,output,'04_computational_overhead_vs_savings')


def plot_workload(table,output):
    fig,ax=plt.subplots(figsize=(8.4,4.8),layout='constrained')
    fields=('agent_invocations','tool_calls','model_requests'); labels=('Agent invocations','Tool calls','Model requests'); width=.19
    for j,(c,name,color) in enumerate(zip(CONFIGS,NAMES,COLORS)):
        values=[100*float(table['ALL',c][f])/float(table['ALL','baseline'][f]) for f in fields]
        bars=ax.bar([i+(j-1.5)*width for i in range(3)],values,width,color=color,label=name)
        ax.bar_label(bars,labels=[str(table['ALL',c][f]) for f in fields],fontsize=8,padding=3)
    ax.set(xticks=range(3),xticklabels=labels,ylabel='Workload relative to baseline (%)',title='Agent execution and request workload',ylim=(0,122))
    ax.yaxis.set_major_formatter(PercentFormatter(100));ax.legend(frameon=False,ncol=4,loc='upper center',fontsize=9);style(ax)
    fig.text(.5,-.02,'Bar labels are observed counts; interrupted attempts excluded.',ha='center',fontsize=9,color='#555555')
    save(fig,output,'05_agent_execution_and_request_workload')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo-root',type=Path,default=Path.cwd())
    p.add_argument('--run-dir',type=Path,default=Path('runs/experiment_sample'))
    p.add_argument('--output-dir',type=Path,default=Path('report_figures'))
    args=p.parse_args();root=args.repo_root.resolve();run=args.run_dir.resolve();output=args.output_dir.resolve()
    output.mkdir(parents=True,exist_ok=True)
    manifest,tasks,table,datasets=load_results(run)
    current=float(manifest['task_threshold'])
    thresholds=sorted(set([0,.2,.4,.5,.6,.7,.8,.9,.95,1,current]))
    rows=threshold_replay(root,run,manifest,tasks,thresholds)
    observed=int(table['ALL','task-only']['task_reuses'])
    at_current=next(r for r in rows if r['threshold']==current)
    if at_current['accepted_reuses']!=observed or at_current['missing_fallbacks']:
        raise ValueError('Offline replay does not reproduce observed reuse count at experiment threshold')
    if any(r['missing_fallbacks'] for r in rows):
        print('WARNING: some threshold misses have no saved agent fallback; see threshold_replay.csv.')
    plt.rcParams.update({'font.size':11,'axes.titlesize':13,'axes.labelsize':11,'pdf.fonttype':42})
    plot_efficiency(table,output);plot_threshold(rows,current,output);plot_datasets(table,datasets,output)
    plot_overhead(table,output);plot_workload(table,output)
    print(f'Five figures (PNG/PDF) and threshold_replay.csv written to {output}')


if __name__=='__main__':
    main()
