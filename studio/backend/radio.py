from .job import Job


def run_link(job: Job, config, folder: str, *, local=None, rays=None, acceleration=None):
    import deeptelecom as dt

    config.solver.device = "cpu"
    stable = type(config).model_validate(config.model_dump())
    job.write(folder + "-config.json", stable.model_dump(mode="json"))
    status = dt.preflight(stable, device="cpu", local_scene=local, execution=True)
    job.write(folder + "-preflight.json", status)
    job.log(f"deeptelecom.run · {folder} · {status['backend']} on CPU")
    out = job.path / folder
    kwargs = {} if acceleration is None else {"local_acceleration": acceleration}
    dt.run(stable, out, device="cpu", local_scene=local, ray_source=rays, **kwargs)
    info = dt.verify_run(out)
    job.write(folder + "-verification.json", info)
    job.check(
        f"{folder} · SDK verification",
        info["integrity"] == "PASS" and info["internal_consistency"] == "PASS",
        info["run_id"],
    )
    return dt.load_data(out)
