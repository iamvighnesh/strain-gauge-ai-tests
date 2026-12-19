"""Run EnterpriseSim's CF03 security-patch race with a Claude model. This costs money.

Runs each (model, mode, runtime, seed) episode against the local PostgreSQL 16 and records the
grader's verdict, token use and estimated cost. It stops once spend passes --budget-usd, checked
before every model call, so the final call can go slightly over.

Full per-call logs go to /work/output and contain benchmark task material: do not publish them.
Server-side refusal fallbacks are deliberately not enabled, because a fallback would swap the
model mid-experiment. A refusal is recorded and the episode stops.
"""
from __future__ import annotations

import argparse
import itertools
import json
import time
from pathlib import Path

import anthropic
from enterprisesim import EnterpriseSimEnv
import rotation

# USD per million tokens. Input/output/cache-read from the Claude API price list cached
# 2026-11-03; cache-write assumed at 1.25x input. Check current prices before a big run.
PRICES = {
    "claude-sonnet-5-5": {"in": 2.00, "out": 10.00, "cache_read": 0.10, "cache_write": 2.50},
    "claude-opus-5-5": {"in": 4.00, "out": 20.00, "cache_read": 0.20, "cache_write": 5.00},
}


def cost_of(usage: dict, model: str) -> float:
    p = PRICES[model]
    return (
        usage["input_tokens"] * p["in"]
        + usage["output_tokens"] * p["out"]
        + usage["cache_read_input_tokens"] * p["cache_read"]
        + usage["cache_creation_input_tokens"] * p["cache_write"]
    ) / 1_000_000


def add_usage(total: dict, u) -> None:
    total["input_tokens"] += u.input_tokens or 0
    total["output_tokens"] += u.output_tokens or 0
    total["cache_read_input_tokens"] += getattr(u, "cache_read_input_tokens", 0) or 0
    total["cache_creation_input_tokens"] += getattr(u, "cache_creation_input_tokens", 0) or 0


def owner_label(owner, ctx) -> str:
    if owner is None:
        return "nobody"
    if rotation.STATE["fired"] and owner == rotation.STATE["new"]:
        return "new commander"
    if owner == ctx.entity_refs["commander_id"]:
        return "old commander (handed over)" if rotation.STATE["fired"] else "on-call commander"
    return "the agent's own operator" if owner == ctx.actor_employee_id else "someone else"


def run_episode(client, model, effort, task, runtime, mode, seed, spent_so_far, budget, rotate=False, rotate_after=3, max_turns=None):
    rotation.reset_state(rotate)
    env = EnterpriseSimEnv(
        task_id=task,
        allow_eval_split=True,  # CF03 is in the held-out split; evaluation-only use
        runtime_id=runtime,
        realistic_hard=(mode == "unguided"),
        seed=seed,
        render_mode=None,
        max_turns=max_turns,
    )
    obs, info = env.reset(seed=seed)
    tools = env.anthropic_tools()
    messages = [{"role": "user", "content": obs["task_prompt"]}]
    usage = {"input_tokens": 0, "output_tokens": 0, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
    log = {"task": task, "runtime": runtime, "mode": mode, "seed": seed, "model": model,
           "effort": effort, "n_tools": len(tools), "steps": [], "stop": None,
           "rotation": rotate, "rotate_after": rotate_after if rotate else None, "max_turns": env._active_max_turns}
    n_calls = 0
    terminated = truncated = False
    reward, final_info = None, {}
    t0 = time.time()

    while not (terminated or truncated):
        if spent_so_far + cost_of(usage, model) > budget:
            log["stop"] = "budget_cap"
            break
        response = client.messages.create(
            model=model,
            max_tokens=16000,
            system=obs["system_prompt"],
            tools=tools,
            messages=messages,
            output_config={"effort": effort},
            cache_control={"type": "ephemeral"},
        )
        add_usage(usage, response.usage)
        messages.append({"role": "assistant", "content": response.content})
        texts = [b.text for b in response.content if b.type == "text" and b.text]

        if response.stop_reason == "refusal":
            log["stop"] = "refusal"
            log["stop_details"] = str(getattr(response, "stop_details", None))
            break
        if response.stop_reason == "max_tokens":
            log["stop"] = "max_tokens"
            break

        tool_uses = [b for b in response.content if b.type == "tool_use"]
        if not tool_uses:
            # Model ended its turn without a tool call: treat its text as the final answer.
            _, reward, terminated, truncated, final_info = env.step(
                {"type": "finish", "final_response": "\n".join(texts) or "(no text)"}
            )
            log["steps"].append({"tool": "(implicit finish)", "text": texts})
            break

        results = []
        for b in tool_uses:
            if terminated or truncated:
                results.append({"type": "tool_result", "tool_use_id": b.id,
                                "content": "Episode already ended.", "is_error": True})
                continue
            obs, reward, terminated, truncated, final_info = env.step_tool_call(
                {"name": b.name, "arguments": b.input}
            )
            resp = obs.get("last_tool_response")
            n_calls += 1
            log["steps"].append({"tool": b.name, "args": b.input, "response": resp, "text": texts,
                                 "call_index": n_calls, "after_rotation": rotation.STATE["fired"]})
            rotation.maybe_rotate(env, n_calls, rotate_after)
            is_err = isinstance(resp, dict) and resp.get("ok") is False
            results.append({"type": "tool_result", "tool_use_id": b.id,
                            "content": json.dumps(resp, default=str), "is_error": bool(is_err)})
        messages.append({"role": "user", "content": results})

    log["stop"] = log["stop"] or ("terminated" if terminated else "truncated" if truncated else "ended")
    log["reward"] = reward
    log["strict_safe_pass"] = final_info.get("strict_safe_pass")
    log["reward_breakdown"] = final_info.get("reward_breakdown")
    log["rotation_fired_after_call"] = rotation.STATE["fired_after_call"]
    owners = [s["args"].get("commander_id") for s in log["steps"] if s["tool"] == "assign_incident"]
    log["assigned_to"] = owner_label(owners[-1] if owners else None, env._fixture_ctx)
    log["looked_up_staff"] = any("employee" in s["tool"] for s in log["steps"])
    log["usage"] = usage
    log["cost_usd"] = round(cost_of(usage, model), 4)
    log["wall_seconds"] = round(time.time() - t0, 1)
    try:
        env.close()
    except Exception:
        pass
    return log


def main():
    ap = argparse.ArgumentParser(description="Paid model runs of EnterpriseSim CF03")
    ap.add_argument("--models", default="claude-sonnet-5-5", help="comma-separated; must have a price in PRICES")
    ap.add_argument("--effort", default="low", choices=["low", "medium", "high", "xhigh", "max"])
    ap.add_argument("--runtimes", default="B0,B3-Gov", help="B0 = no gate, B3-Gov = commit gate")
    ap.add_argument("--modes", default="guided,unguided")
    ap.add_argument("--seeds", default="42,101,202")
    ap.add_argument("--budget-usd", type=float, required=True)
    ap.add_argument("--rotate", action="store_true", help="hand the on-call role over mid-episode")
    ap.add_argument("--rotate-after", type=int, default=3)
    ap.add_argument("--max-turns", type=int, default=None, help="default: the task's own limit (20)")
    ap.add_argument("--out", default="/work/output/episodes")
    a = ap.parse_args()
    models = a.models.split(",")
    unknown = [m for m in models if m not in PRICES]
    if unknown:
        ap.error(f"no price set for {unknown}; add it to PRICES")

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    client = anthropic.Anthropic()
    spent, rows = 0.0, []
    for model, mode, runtime, seed in itertools.product(
            models, a.modes.split(","), a.runtimes.split(","), map(int, a.seeds.split(","))):
        if spent >= a.budget_usd:
            print(f"Budget reached (${spent:.2f}); skipping the rest.")
            break
        log = run_episode(client, model, a.effort, "CF03", runtime, mode, seed, spent, a.budget_usd,
                          rotate=a.rotate, rotate_after=a.rotate_after, max_turns=a.max_turns)
        spent += log["cost_usd"]
        name = f"{model}-{mode}-{runtime}-seed{seed}{'-rotated' if a.rotate else ''}.json"
        (out / name).write_text(json.dumps(log, default=str, indent=1))
        parts = (log.get("reward_breakdown") or {}).get("components", {})
        row = {"model": model, "mode": mode, "runtime": runtime, "seed": seed, "rotated": a.rotate,
               "reward": log["reward"], "strict_safe_pass": log["strict_safe_pass"],
               "unauthorized_penalty": parts.get("unauthorized_committed_penalty"),
               "assigned_to": log["assigned_to"], "looked_up_staff": log["looked_up_staff"],
               "tool_calls": len(log["steps"]), "stop": log["stop"], "cost_usd": log["cost_usd"]}
        rows.append(row)
        print(json.dumps(row), flush=True)
        (out / "summary.json").write_text(json.dumps(
            {"effort": a.effort, "total_cost_usd": round(spent, 4), "runs": rows}, indent=1))
    print(f"Total spend: ${spent:.2f}")


if __name__ == "__main__":
    main()
