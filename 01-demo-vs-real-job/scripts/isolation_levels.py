"""Isolation-level sweep. Same scripted agent as patch_timing.py. Run it with ../isolation.sh. The level is set per run with
ALTER ROLE postgres SET default_transaction_isolation (applies to every new session of the app,
including per-episode databases), and proven with SHOW transaction_isolation on the app's own session."""
import json, sys
from sqlalchemy import text
from enterprisesim.core.database import session_scope
import patch_timing as t1

async def show_level():
    async with session_scope() as s:
        return (await s.execute(text("SHOW transaction_isolation"))).scalar()

def run(level, timing, runtime, seed):
    def probe(env, rec):
        rec["isolation_observed"] = env._ensure_loop().run(show_level())
    try:
        rec = t1.run(timing, runtime, seed, after_reset=probe); rec["error"] = None
    except Exception as e:
        rec = {"timing": timing, "runtime": runtime, "seed": seed, "error": f"{type(e).__name__}: {str(e)[:160]}"}
    rec["isolation_requested"] = level
    return rec

if __name__ == "__main__":
    level = sys.argv[1]; out = []
    for timing in ("sim_default", "between_read_and_rollback", "after_rollback"):
        for rt in ("B0", "B3-Gov"):
            for sd in (42, 101, 202):
                r = run(level, timing, rt, sd); out.append(r); print(json.dumps(r), flush=True)
    json.dump(out, open(f"/work/output/isolation_{level.replace(' ','_')}.json", "w"), indent=1)
