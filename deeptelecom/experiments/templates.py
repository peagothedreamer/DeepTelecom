"""Small editable scene projects shared by the catalog and exported examples."""

from .project import Clocks, Experiment, Node, Project, Scene


def _body(name, position, visual, **components):
    return dict(id=name, transform=dict(position=position), visual=visual, **components)


def traffic():
    name = "Traffic crossing · synchronized links and range"
    scene = Scene(
        id="crossing",
        name="Crossing",
        format="components-v1",
        data=dict(
            duration=3.2,
            frequencyGHz=3.5,
            bandwidthMHz=20.0,
            objects=[
                _body(
                    "base",
                    [-20, 0, 1.8],
                    "bs",
                    transmitter={"powerDbm": 20},
                    sensor={"range_m": 30},
                ),
                _body("other", [25, 20, 5], "bs", transmitter={"powerDbm": 14}),
                _body("fixed", [20, 0, 1.8], "ue", receiver=True),
                _body(
                    "vehicle",
                    [0, -16, 1.8],
                    "vehicle",
                    motion={"waypoints": [[0, 16, 1.8]]},
                    geometry=dict(size=[2.0, 4.0, 2.4], offset=[0, 0, -1.8], rf=True),
                    receiver=True,
                    radar={"rcs_m2": 5.0},
                ),
            ],
        ),
    )
    e = Experiment(
        name="Multi-link crossing",
        scene=scene.id,
        seed=19,
        clocks=Clocks(geometry=0.02, channel=0.01, sensor=0.05),
        nodes=[
            Node(
                id="link",
                kind="scene.channel",
                position=[20, 30],
                params=dict(frames=321, tones=129, path_slots=1),
            ),
            Node(id="radar", kind="scene.sensors", position=[20, 290], params={"frames": 321}),
            Node(
                id="snapshot",
                kind="scene.taps",
                position=[330, 30],
                params=dict(frame=160, station=0, receiver=0, fs=1920000),
            ),
        ],
    )
    e.connect("link.paths", "snapshot.paths")
    return Project(id="traffic", name=name, scenes=[scene], experiments=[e])


def uav_ris():
    scene = Scene(
        id="flight",
        name="UAV route",
        format="components-v1",
        data=dict(
            duration=4.0,
            frequencyGHz=3.5,
            bandwidthMHz=20.0,
            objects=[
                _body("station", [14, -22, 6], "bs", transmitter={"powerDbm": 24}),
                _body(
                    "drone",
                    [20, 12, 12],
                    "uav",
                    receiver=True,
                    motion={"waypoints": [[10, 24, 18], [24, 32, 14]]},
                ),
                _body(
                    "panel",
                    [0, 0, 7],
                    "generic",
                    ris=dict(yaw=0.0, rows=8, columns=8, bits=2, enabled=True),
                ),
            ],
        ),
    )
    e = Experiment(
        name="Quantized panel and moving UAV",
        scene=scene.id,
        seed=7,
        clocks=Clocks(channel=0.05),
        nodes=[
            Node(
                id="link",
                kind="scene.channel",
                position=[28, 64],
                params=dict(frames=81, tones=97, path_slots=2),
            ),
            Node(
                id="cir", kind="scene.taps", position=[332, 64], params=dict(frame=40, fs=1920000)
            ),
        ],
    )
    e.connect("link.paths", "cir.paths")
    return Project(id="uavris", name="UAV and RIS", scenes=[scene], experiments=[e])
