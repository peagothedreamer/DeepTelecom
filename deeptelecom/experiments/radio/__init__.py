"""Composable wireless experiment nodes."""


def definitions():
    from . import (
        ambiguity,
        arrays,
        baseband,
        cdl,
        channel,
        crc,
        detection,
        fading,
        ldpc,
        matlab,
        ofdm,
        pathloss,
        propagation,
        radar,
        receiver,
        replay,
        rt,
        spreading,
        tdl,
        track,
    )

    return [
        *baseband.definitions(),
        *ofdm.definitions(),
        *channel.definitions(),
        *crc.definitions(),
        *ldpc.definitions(),
        *receiver.definitions(),
        *replay.definitions(),
        *radar.definitions(),
        *ambiguity.definitions(),
        *detection.definitions(),
        *matlab.definitions(),
        *rt.definitions(),
        *spreading.definitions(),
        *tdl.definitions(),
        *cdl.definitions(),
        *propagation.definitions(),
        *pathloss.definitions(),
        *fading.definitions(),
        *arrays.definitions(),
        *track.definitions(),
    ]
