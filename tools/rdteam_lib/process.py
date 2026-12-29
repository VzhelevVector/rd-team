"""Which processes are ours. A process is always {"pid", "created"}: a reused PID has another creation time."""
from .errors import Refused

KILL_WAIT_SECONDS = 5
KILL_POLL_SECONDS = 0.25


def is_alive(process, system):
    return process["created"] is not None and system.created(process["pid"]) == process["created"]


def own_tree(processes, table, without=()):
    """The given processes that still run and everything below them, parents first. Processes whose PID is in
    "without" are left out together with everything below them.
    A child is never older than its parent; an older one belonged to an earlier owner of the parent's PID."""
    ours = {(p["pid"], p["created"]) for p in processes}
    tree = [entry for entry in table if (entry.pid, entry.created) in ours]
    seen = {entry.pid for entry in tree} | set(without)
    for parent in tree:
        for entry in table:
            if (entry.parent == parent.pid and entry.pid not in seen
                    and entry.created is not None and entry.created >= parent.created):
                seen.add(entry.pid)
                tree.append(entry)
    return tree


def program(entry):
    """Program name without the Windows ending."""
    return entry.name.lower().removesuffix(".exe")


def ancestor(pid, names, table):
    """The nearest process above this one with one of these program names (without .exe), or None."""
    by_pid = {entry.pid: entry for entry in table}
    entry, seen = by_pid.get(pid), set()
    while entry and entry.pid not in seen:
        seen.add(entry.pid)
        parent = by_pid.get(entry.parent)
        if not parent or parent.created is None or entry.created is None or parent.created > entry.created:
            return None
        if program(parent) in names:
            return parent
        entry = parent
    return None


def kill(processes, system):
    """End these processes with their trees and nothing else. Returns the processes that still run afterwards."""
    for process in processes:
        if not process.get("created"):
            raise Refused(f"PID {process['pid']} has no recorded creation time, so it may belong to another program. "
                          "Close it by hand.")
    start = system.monotonic()
    known = list(processes)
    while True:
        # A new snapshot every time: a process may have started children since the last one.
        alive = own_tree(known, system.table())
        elapsed = system.monotonic() - start
        if not alive or elapsed >= KILL_WAIT_SECONDS:
            return alive
        known = [{"pid": p.pid, "created": p.created} for p in alive]
        for p in alive:
            system.terminate(p.pid, p.created, force=elapsed >= KILL_WAIT_SECONDS / 2)
        system.sleep(KILL_POLL_SECONDS)
