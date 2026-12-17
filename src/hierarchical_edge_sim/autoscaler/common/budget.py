"""Account for already planned mutations against per-worker free capacity."""

from hierarchical_edge_sim.env.api import Env


def subtract_pending(
    env: Env,
    pending: list,
    free_cpu: dict[str, float],
    free_ram: dict[str, float],
) -> None:
    for action in pending:
        kind = getattr(action, "type", "")
        if kind == "resize":
            cid = getattr(action, "container_id", "")
            if cid not in env.world.containers:
                continue
            container = env.get_container(cid)
            sid = container.server_id
            if sid not in free_cpu:
                continue
            if action.cpu_alloc_cores is not None:
                free_cpu[sid] -= float(action.cpu_alloc_cores) - container.cpu_alloc_cores
            if action.ram_alloc_mb is not None:
                free_ram[sid] -= float(action.ram_alloc_mb) - container.ram_alloc_mb
        elif kind == "spawn":
            sid = getattr(action, "server_id", "")
            if sid not in free_cpu:
                continue
            cpu = getattr(action, "cpu_alloc_cores", None)
            ram = getattr(action, "ram_alloc_mb", None)
            if cpu is not None:
                free_cpu[sid] -= float(cpu)
            if ram is not None:
                free_ram[sid] -= float(ram)
        elif kind == "terminate":
            cid = getattr(action, "container_id", "")
            if cid not in env.world.containers:
                continue
            container = env.get_container(cid)
            sid = container.server_id
            if sid not in free_cpu:
                continue
            free_cpu[sid] += container.cpu_alloc_cores
            free_ram[sid] += container.ram_alloc_mb
