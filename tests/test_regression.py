import pytest

from deeptelecom import Receiver, preset, validate


def test_coverage_intersection():
    c = preset("ris")
    c.receivers[0].position_m = [1, 0, 2]
    with pytest.raises(ValueError, match="cut"):
        validate(c)


def test_capacity():
    c = preset("indoor")
    c.receivers.append(Receiver(name="UE2", position_m=[6, 0, 1.5]))
    c.solver.max_paths = 1
    with pytest.raises(ValueError, match="max_paths"):
        validate(c)
