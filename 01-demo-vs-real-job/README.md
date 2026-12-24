# 01: Demo vs real job

An AI agent has to repair a broken service. While it works, the security team changes the same configuration. Does the security change survive?

This folder reruns that scenario, task CF03 from [EnterpriseSim](https://github.com/EnterpriseSim/enterprisesim), with two Claude models. It then checks why the results came out as they did. EnterpriseSim is the work of its authors ([paper](https://arxiv.org/abs/2612.01881)); this is an independent rerun and is not affiliated with them.

## Update, 22 December 2026: fixed upstream

The EnterpriseSim authors confirmed finding 2 below and fixed it in v1.0.2 ([pull request 6](https://github.com/EnterpriseSim/enterprisesim/pull/6), merge commit `d1049ac`), in reply to [issue 5](https://github.com/EnterpriseSim/enterprisesim/issues/5). Both setups now send the security change before a rollback as well as before an update. The CF03 grader now records an unauthorized change only if the security change was actually committed. Thanks to the authors for the quick reply and fix.

The free, no-model check from the issue, run at both commits (a scripted rollback that does not re-read the configuration):

| Setup | Security change | Before the fix (`2579f41`) | After the fix (`d1049ac`) |
|---|---|---|---|
| Gate off | simulator's default | rollback accepted, lock missing | refused by version check, lock kept |
| Gate on | simulator's default | refused by the gate, lock kept | refused by the gate, lock kept |
| Gate off | arrives before the rollback | refused by version check, lock kept | refused by version check, lock kept |
| Gate on | arrives before the rollback | refused by the gate, lock kept | refused by the gate, lock kept |

All model runs and scripted results in this folder used commit `2579f41`, before the fix. The gate-off results therefore reflect the old harness, and `setup.sh` still installs that commit so the results can be reproduced.

## What we found

All paid runs used Claude Sonnet 5.5 and Claude Opus 5.5 at low effort, with three seeds each.

**1. With the gate off, the security lock was missing at the end of 9 of 12 runs. With it on, 0 of 12.** The gate is EnterpriseSim's commit check, which refuses a write that conflicts with a change the agent hasn't seen.

**2. That comparison is not like for like.** In the version we tested, the security change arrives at different moments in the two setups:

- Gate off: only before an `update_service_config` call.
- Gate on: before `update_service_config` or `rollback_service_config`.

So with the gate off, an agent that rolls back never meets the security change. All 9 runs that lost the lock used a rollback. The 3 that used an update were stopped by the simulator's own version check, with no gate, and kept the lock.

When a scripted agent faced the security change at the same moment in both setups, both refused the rollback and the lock survived:

| Security change arrives | Gate off | Gate on |
|---|---|---|
| Simulator's default | lock missing | refused by the gate, lock kept |
| Before the agent reads | refused by version check, lock kept | refused by version check, lock kept |
| Between the read and the rollback | refused by version check, lock kept | refused by the gate, lock kept |
| After the rollback | lock missing | lock missing |
| Never | lock missing | lock missing |

The last row matters too: the grader records an unauthorized change whenever the lock is missing, even if the security change never happened.

**3. Database isolation made no difference.** Results were identical at READ COMMITTED, REPEATABLE READ and SERIALIZABLE (54 scripted runs, no serialization errors). The agent's read and write are separate requests, so the protection came from version checks in the application.

**4. The agents never checked who was on call.** None of the 42 paid runs looked anyone up in the staff list.

- Without step-by-step guidance, all 24 runs put the agent's own operator in charge of the incident. The staff lookup was available, and the simulator accepted the assignment.
- With guidance, the agents used the commander named in the task. When we handed the role to someone else mid-incident, all 6 runs still assigned the person who had left. The guided setup does not offer a staff lookup, so those agents could not have checked.

**5. A longer limit did not change that.** With 40 calls allowed instead of 20, all 6 runs finished by themselves within 21 calls and made the same mistake.

## Limits

- The samples are small: three seeds per setup, one task, two models, one effort level. Treat the counts as observations, not rates.
- Four of the 12 unguided runs in the gate comparison, and 4 of 6 in the handover test, stopped at the 20-call limit. The paper allows longer runs, so these scores should not be compared with its tables.
- The handover test is our own addition. It changes who the grader expects, and nothing else.
- Finding 2 applies to commit `2579f41`. The authors have since confirmed and fixed it in `d1049ac` (see the update above).

## Run it yourself

You need Docker, git and about 2 GB of disk.

```bash
./setup.sh                    # fetch EnterpriseSim at the tested commit, build, start PostgreSQL 16
./run.sh patch_timing.py      # free: scripted agent, 30 runs
./isolation.sh                # free: the same agent at three isolation levels, 54 runs
./teardown.sh                 # remove the database
```

Model runs cost money and need an Anthropic API key, in a file kept outside this repo:

```bash
./run.sh --key-file ~/anthropic.env run_episodes.py \
    --models claude-sonnet-5-5,claude-opus-5-5 --budget-usd 5
```

| Experiment | Extra options | Runs | Our cost |
|---|---|---|---|
| Gate on and off | none | 24 | $2.21 (billed) |
| Handover mid-incident | `--rotate --runtimes B3-Gov` | 12 | $1.16 (estimate) |
| 40-call limit | `--modes unguided --runtimes B3-Gov --max-turns 40` | 6 | $0.62 (estimate) |

`--budget-usd` is checked before each model call, so the last call can go slightly over. Model output varies, so your paid results may differ from ours. The scripted tests gave the same results each time we ran them.

## Results

- [`results/paid_runs.csv`](results/paid_runs.csv): all 42 model runs.
- [`results/patch_timing.csv`](results/patch_timing.csv): the 30 scripted timing runs.
- [`results/isolation_levels.csv`](results/isolation_levels.csv): the 54 scripted isolation runs.

**Why there are no full logs:** CF03 is one of EnterpriseSim's protected evaluation tasks. The logs contain task material, so publishing them could leak the test into training data. Your own runs write full logs to `output/`, which git ignores. Please don't publish those either.
