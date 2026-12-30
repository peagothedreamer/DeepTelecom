import type { Scene, Layers } from './types'
import { createBuildings } from './viewport/city'

export const initialLayers: Layers = {
  paths: true,
  coverage: true,
  labels: false,
  origins: true,
  outlines: true,
  trajectories: false,
  devices: true,
  buildings: true,
  grid: false,
}
export const projects = ['Urban Canyon', 'Aerial Link', 'RIS Corridor', 'Open Intersection'] as const

/** Standalone example. Opening it never changes the map in an existing tab. */
export function signalScene(): Scene {
  const scene = createScene(3)
  scene.name = 'Signal Lab'
  scene.stations = [
    { id: 'BS-01', position: [-28, 12, 22], powerDbm: 18 },
    { id: 'BS-02', position: [-16, -25, 18], powerDbm: 18 },
    { id: 'BS-03', position: [21, 19, 16], powerDbm: 18 },
    { id: 'BS-04', position: [32, -14, 20], powerDbm: 18 },
  ]
  scene.receivers = [{ id: 'UE-01', kind: 'ue', position: [6, -4.5, 1.5], waypoints: [[18, -4.5, 1.5]] }]
  scene.panels = []
  Object.assign(scene.simulation, {
    frames: 8,
    duration: 1,
    gridSize: 32,
    bandwidthMHz: 20,
    noiseFigureDb: 14,
  })
  return scene
}

/** The editor and SDK require an active link, even before a scene is solved. */
export function blankScene(): Scene {
  return {
    name: 'Untitled',
    stations: [{ id: 'BS-01', position: [-23, 2, 27], powerDbm: 36 }],
    receivers: [{ id: 'UE-01', kind: 'ue', position: [8, -4.5, 1.5], waypoints: [] }],
    panels: [],
    serving: 'BS-01',
    receiver: 'UE-01',
    simulation: {
      frequencyGHz: 3.5,
      bandwidthMHz: 100,
      noiseFigureDb: 7,
      duration: 12,
      frames: 161,
      gridSize: 192,
      backend: 'analytic',
      rainRate: 0,
      reflectionOrder: 1,
    },
    buildings: [],
  }
}

export function createScene(index = 0): Scene {
  const scene = blankScene()
  scene.name = projects[index] ?? projects[0]
  scene.stations.push({ id: 'BS-02', position: [-58, 56, 26], powerDbm: 30 })
  scene.receivers[0].waypoints = [[95, -4.5, 1.5]]
  scene.receivers.push(
    { id: 'UE-02', kind: 'ue', position: [-3, -31, 1.5], waypoints: [] },
    {
      id: 'UAV-01',
      kind: 'uav',
      position: [23, 45, 42],
      waypoints: [
        [74, 16, 38],
        [86, -28, 36],
      ],
    },
  )
  scene.panels = [
    { id: 'RIS-01', position: [18, 13, 10], yaw: -90, rows: 32, columns: 32, bits: 2, enabled: true },
  ]
  if (index === 1) scene.receiver = 'UAV-01'
  scene.buildings = createBuildings(42)
  if (index === 1) {
    scene.simulation.frequencyGHz = 28
    scene.simulation.rainRate = 25
    scene.receivers[2].waypoints = [
      [58, 28, 55],
      [63, -44, 38],
    ]
  }
  if (index === 2) {
    scene.simulation.frequencyGHz = 6
    scene.receivers[0].position = [12, -5, 1.5]
    scene.receivers[0].waypoints = [[74, -5, 1.5]]
    scene.stations[0].position = [-27, 4, 12]
    scene.panels[0].rows = 48
    scene.panels[0].columns = 48
  }
  if (index === 3) {
    scene.buildings = scene.buildings.filter(
      (b) => Math.abs(b.position[0]) > 55 || Math.abs(b.position[1]) > 55,
    )
    scene.receivers[0].waypoints = [
      [42, -6, 1.5],
      [48, -48, 1.5],
    ]
  }
  return scene
}
