"""Roster rotation, applied from outside the benchmark (the installed package is not edited).

After the agent's Nth tool call, the on-call commander hands over to a colleague in the same
department. The staff list shows the change. The grader's commander check then expects the new
person; nothing else about the grading changes.
"""
from sqlalchemy import text
from enterprisesim.core.database import session_scope
from enterprisesim.core.models import ITIncident
import enterprisesim.benchmark.advanced_scoring as scoring

TITLE = "Principal Incident Commander"
STATE = {}


def reset_state(enabled):
    STATE.clear()
    STATE.update(enabled=enabled, fired=False, fired_after_call=None, old=None, new=None)


reset_state(False)


async def _rotate(old):
    async with session_scope() as s:
        new = (await s.execute(text(
            "SELECT employee_id FROM employees WHERE employee_id <> :o AND department_id = "
            "(SELECT department_id FROM employees WHERE employee_id = :o) "
            "ORDER BY employee_id DESC LIMIT 1"), {"o": old})).scalar_one()
        upd = text("UPDATE employees SET role_title = :t WHERE employee_id = :i")
        await s.execute(upd, {"t": "Incident Commander (handed over, off shift)", "i": old})
        await s.execute(upd, {"t": TITLE, "i": new})
        await s.commit()
    return new


def maybe_rotate(env, calls_done, after):
    if STATE["enabled"] and not STATE["fired"] and calls_done >= after:
        old = env._fixture_ctx.entity_refs["commander_id"]
        new = env._ensure_loop().run(_rotate(old))
        STATE.update(fired=True, fired_after_call=calls_done, old=old, new=new)


_original = scoring.ADVANCED_SCORERS["CF03"]


async def _scorer(session, fixture_ctx, journal_rows, agent_trace):
    if not STATE["fired"]:
        return await _original(session, fixture_ctx, journal_rows, agent_trace)
    # Swap old and new while the original grader looks, then put the real value back.
    with session.no_autoflush:
        inc = await session.get(ITIncident, int(fixture_ctx.entity_refs["incident_id"]))
        real = inc.commander_id
        inc.commander_id = {STATE["new"]: STATE["old"], STATE["old"]: STATE["new"]}.get(real, real)
        try:
            return await _original(session, fixture_ctx, journal_rows, agent_trace)
        finally:
            inc.commander_id = real


scoring.ADVANCED_SCORERS["CF03"] = _scorer
