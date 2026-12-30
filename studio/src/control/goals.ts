import { samplingInfo } from '../operators/context'
import type { Scene } from '../types'

export function linkState(scene: Scene) {
  const tx = scene.stations.find((t) => t.id === scene.serving)
  const rx = scene.receivers.find((t) => t.id === scene.receiver)
  const sampling = rx ? samplingInfo(scene, rx) : null
  const { frequencyGHz, bandwidthMHz, duration, frames } = scene.simulation
  return {
    actual: {
      frequencyGHz,
      bandwidthMHz,
      durationS: duration,
      frames,
      powerDbm: tx?.powerDbm,
      ...(sampling && 'speedMps' in sampling
        ? { speedMps: sampling.speedMps, motion: sampling.approach?.motion }
        : {}),
    },
    sampling,
  }
}
