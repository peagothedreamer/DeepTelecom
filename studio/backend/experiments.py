"""The editor and authenticated stdio endpoint share one project store per profile."""

import hmac
import os
from functools import lru_cache

from deeptelecom.experiments.workspace import Workspace

from . import desktop_session, environment
from .job import PROFILE


@lru_cache(maxsize=1)
def workspace():
    return Workspace(PROFILE / "experiments")


def request(message, *, mode="agent"):
    return workspace().dispatch(message, mode=mode)


def trusted_window(key):
    token = environment.token()
    return bool(
        os.name == "nt"
        and os.getenv("DT_STUDIO_DESKTOP_PORT")
        and token
        and isinstance(key, str)
        and key.isascii()
        and hmac.compare_digest(key, desktop_session.review_key(token))
    )


def review(message, *, trusted):
    from deeptelecom.experiments import algorithms

    action = message.get("action")
    pid = message.get("projectId")
    if action == "list" and set(message) == {"action", "projectId"}:
        workspace().load(pid)
        return dict(proposals=algorithms.proposals(workspace(), pid), canApprove=trusted)
    if (
        trusted
        and action in ("approve", "reject")
        and set(message) == {"action", "projectId", "revision", "sha256"}
    ):
        return algorithms.review(
            workspace(), pid, message["revision"], message["sha256"], approve=action == "approve"
        )
    raise ValueError("invalid local review request")
